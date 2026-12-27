"""Windows process lifecycle payload, injected with the MT5 worker under Wine/Windows."""
import ctypes
from ctypes import wintypes
import ntpath
import os
import subprocess
import time


def process_path(path):
    return ntpath.normcase(ntpath.normpath(path.removeprefix('\\\\?\\')))


def settle_launch(path, inventory, is_launch_member, *, clock=time.monotonic, sleep=time.sleep,
                  stable_for=6, timeout=16):
    """Select a stable member of this launch before publishing a creation receipt."""
    deadline = clock() + timeout
    candidate = None
    stable_since = None
    ambiguous = False
    while clock() < deadline:
        processes = inventory(path)
        memberships = [is_launch_member(process) for process in processes]
        if False in memberships:
            raise ValueError('TERMINAL_START_UNCONFIRMED')
        now = clock()
        ambiguous = len(processes) > 1
        if memberships != [True]:
            # Never publish a receipt during a gap or an overlap. A disappeared
            # member is also re-observed instead of being assigned ownership.
            candidate = None
        else:
            current = processes[0]
            if candidate is None or not same_process(current, candidate):
                candidate, stable_since = current, now
            elif now - stable_since >= stable_for and now < deadline:
                return current
        sleep(max(0, min(.25, deadline - clock())))
    raise ValueError('DUPLICATE_TERMINAL' if ambiguous else 'TERMINAL_START_UNCONFIRMED')


class WindowsProcesses:
    def __init__(self):
        if os.name != 'nt':
            raise ValueError('WINDOWS_RUNTIME_REQUIRED')
        self.kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        self.user = ctypes.WinDLL('user32', use_last_error=True)
        specs = {
            'OpenProcess': ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
            'CloseHandle': ([wintypes.HANDLE], wintypes.BOOL),
            'QueryFullProcessImageNameW': ([wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)], wintypes.BOOL),
            'GetProcessTimes': ([wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4, wintypes.BOOL),
            'WaitForSingleObject': ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
            'TerminateProcess': ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
            'CreateJobObjectW': ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
            'AssignProcessToJobObject': ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
            'IsProcessInJob': ([wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)], wintypes.BOOL),
            'ResumeThread': ([wintypes.HANDLE], wintypes.DWORD),
            'CreateToolhelp32Snapshot': ([wintypes.DWORD, wintypes.DWORD], wintypes.HANDLE),
        }
        for name, (arguments, result) in specs.items():
            function = getattr(self.kernel, name)
            function.argtypes, function.restype = arguments, result

    def describe(self, handle, pid):
        path = ctypes.create_unicode_buffer(32768)
        length = wintypes.DWORD(len(path))
        if not self.kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length)):
            raise ValueError('PROCESS_PATH_UNVERIFIED')
        creation, exit_time, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
        if not self.kernel.GetProcessTimes(handle, ctypes.byref(creation), ctypes.byref(exit_time), ctypes.byref(kernel_time), ctypes.byref(user_time)):
            raise ValueError('PROCESS_TIME_UNVERIFIED')
        return {'pid': int(pid), 'created': str((creation.dwHighDateTime << 32) | creation.dwLowDateTime),
                'path': path.value}

    def read(self, pid):
        handle = self.kernel.OpenProcess(0x1000 | 0x100000, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return None
            raise ValueError('PROCESS_ACCESS_DENIED')
        try:
            state = self.kernel.WaitForSingleObject(handle, 0)
            if state == 0:
                return None
            if state != 258:
                raise ValueError('PROCESS_STATE_UNVERIFIED')
            return self.describe(handle, pid)
        finally:
            self.kernel.CloseHandle(handle)

    def find(self, path):
        class Entry(ctypes.Structure):
            _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                        ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD),
                        ('cntThreads', wintypes.DWORD), ('th32ParentProcessID', wintypes.DWORD),
                        ('pcPriClassBase', wintypes.LONG), ('dwFlags', wintypes.DWORD), ('szExeFile', wintypes.WCHAR * 260)]
        first, next_entry = self.kernel.Process32FirstW, self.kernel.Process32NextW
        for function in (first, next_entry):
            function.argtypes, function.restype = [wintypes.HANDLE, ctypes.POINTER(Entry)], wintypes.BOOL
        snapshot = self.kernel.CreateToolhelp32Snapshot(2, 0)
        if snapshot == ctypes.c_void_p(-1).value:
            raise ValueError('PROCESS_INVENTORY_UNVERIFIED')
        result = []
        try:
            entry = Entry()
            entry.dwSize = ctypes.sizeof(entry)
            valid = first(snapshot, ctypes.byref(entry))
            if not valid and ctypes.get_last_error() != 18:
                raise ValueError('PROCESS_INVENTORY_UNVERIFIED')
            while valid:
                if entry.szExeFile.lower() == 'terminal64.exe':
                    info = self.read(entry.th32ProcessID)
                    if info and process_path(info['path']) == process_path(path):
                        result.append(info)
                valid = next_entry(snapshot, ctypes.byref(entry))
            if ctypes.get_last_error() != 18:
                raise ValueError('PROCESS_INVENTORY_UNVERIFIED')
        finally:
            self.kernel.CloseHandle(snapshot)
        return result

    def _in_job(self, handle, job):
        member = wintypes.BOOL()
        if not self.kernel.IsProcessInJob(handle, job, ctypes.byref(member)):
            raise ValueError('PROCESS_JOB_UNVERIFIED')
        return bool(member.value)

    def _launch_member(self, job, expected):
        handle = self.kernel.OpenProcess(0x1000 | 0x100000, False, expected['pid'])
        if not handle:
            if ctypes.get_last_error() == 87:
                return None
            raise ValueError('PROCESS_ACCESS_DENIED')
        try:
            state = self.kernel.WaitForSingleObject(handle, 0)
            if state == 0:
                return None
            if state != 258:
                raise ValueError('PROCESS_STATE_UNVERIFIED')
            if not same_process(self.describe(handle, expected['pid']), expected):
                return None
            return self._in_job(handle, job)
        finally:
            self.kernel.CloseHandle(handle)

    def start(self, path):
        if not os.path.isfile(path):
            raise ValueError('TERMINAL_BINARY_NOT_FOUND')
        import _winapi
        job = self.kernel.CreateJobObjectW(None, None)
        if not job:
            raise ValueError('TERMINAL_START_JOB_UNAVAILABLE')
        try:
            # Attach before user code executes so descendants inherit the job.
            create_suspended = 0x4
            flags = create_suspended | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            process, thread, pid, _ = _winapi.CreateProcess(
                path, subprocess.list2cmdline([path, '/portable']), None, None,
                False, flags, None, None, subprocess.STARTUPINFO())
            try:
                assigned = bool(self.kernel.AssignProcessToJobObject(process, job))
                original = None
                if not assigned:
                    # Some native Windows supervisors disallow nested jobs.
                    # In this case only the original suspended process can qualify.
                    assign_error = ctypes.get_last_error()
                    try:
                        if assign_error != 5 or not self._in_job(process, None):
                            raise ValueError('TERMINAL_START_JOB_UNAVAILABLE')
                        original = self.describe(process, pid)
                    except BaseException:
                        self.kernel.TerminateProcess(process, 1)
                        raise
                self.launch_job_assigned = assigned
                if self.kernel.ResumeThread(thread) != 1:
                    # This is the original process from CreateProcess, not an inventory PID.
                    self.kernel.TerminateProcess(process, 1)
                    raise ValueError('TERMINAL_START_RESUME_FAILED')
                if original is not None:
                    return settle_launch(path, self.find, lambda expected: same_process(expected, original))
                return settle_launch(path, self.find, lambda expected: self._launch_member(job, expected))
            finally:
                self.kernel.CloseHandle(thread)
                self.kernel.CloseHandle(process)
        finally:
            # This job does not set KILL_ON_JOB_CLOSE. systemd owns host cleanup.
            self.kernel.CloseHandle(job)

    def stop(self, expected, force, timeout):
        pid = expected['pid']
        access = 0x1000 | 0x100000 | (1 if force else 0)
        handle = self.kernel.OpenProcess(access, False, pid)
        if not handle:
            if ctypes.get_last_error() == 87:
                return True
            raise ValueError('PROCESS_ACCESS_DENIED')
        try:
            state = self.kernel.WaitForSingleObject(handle, 0)
            if state == 0:
                return True
            if state != 258:
                raise ValueError('PROCESS_STATE_UNVERIFIED')
            actual = self.describe(handle, pid)
            if not same_process(actual, expected):
                raise ValueError('PROCESS_IDENTITY_MISMATCH')
            callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            self.user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
            self.user.EnumWindows.restype = wintypes.BOOL
            self.user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            self.user.GetWindowThreadProcessId.restype = wintypes.DWORD
            self.user.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            self.user.PostMessageW.restype = wintypes.BOOL
            def close_window(hwnd, _):
                owner = wintypes.DWORD()
                self.user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
                if owner.value == pid and self.kernel.WaitForSingleObject(handle, 0) == 258:
                    self.user.PostMessageW(hwnd, 0x0010, 0, 0)
                return True
            callback = callback_type(close_window)
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                self.user.EnumWindows(callback, 0)
                remaining = max(0, deadline - time.monotonic())
                state = self.kernel.WaitForSingleObject(handle, int(min(remaining, .2) * 1000))
                if state == 0:
                    return True
                if state != 258:
                    raise ValueError('PROCESS_STATE_UNVERIFIED')
            if not force:
                return False
            if not self.kernel.TerminateProcess(handle, 1):
                # WM_CLOSE may have completed during escalation. Only trust the original handle.
                if self.kernel.WaitForSingleObject(handle, 5000) == 0:
                    return True
                raise ValueError('PROCESS_STOP_UNCONFIRMED')
            return self.kernel.WaitForSingleObject(handle, 5000) == 0
        finally:
            self.kernel.CloseHandle(handle)


def same_process(actual, expected):
    return (actual.get('pid') == expected.get('pid') and actual.get('created') == expected.get('created')
            and process_path(actual.get('path', '')) == process_path(expected.get('path', '')))


def terminal_lifecycle(operation, path, payload, api=None):
    api = WindowsProcesses() if api is None else api
    if operation == 'terminal_status':
        result = {'state': 'observed', 'processes': api.find(path)}
        if isinstance(api, WindowsProcesses):
            result['binary_exists'] = os.path.isfile(path)
        return result
    if operation == 'terminal_start':
        existing = api.find(path)
        if existing:
            return {'state': 'running', 'processes': existing, 'created': False}
        return {'state': 'running', 'processes': [api.start(path)], 'created': True}
    if operation == 'terminal_stop':
        expected = payload.get('expected', {})
        if (type(expected.get('pid')) is not int or expected['pid'] <= 0 or not isinstance(expected.get('created'), str)
                or process_path(expected.get('path', '')) != process_path(path)):
            raise ValueError('PROCESS_IDENTITY_MISMATCH')
        timeout = payload.get('timeout', 5)
        if type(timeout) not in (int, float) or not 0 < timeout <= 20 or type(payload.get('force', False)) is not bool:
            raise ValueError('PROCESS_TIMEOUT_INVALID')
        stopped = api.stop(expected, payload.get('force', False), timeout)
        return {'state': 'stopped' if stopped else 'stop_pending'}
    raise ValueError('TERMINAL_OPERATION')
