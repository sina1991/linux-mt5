"""Reproduce queued pasted shell lines consuming interactive VPS confirmations."""
import os
import select
import shutil
import sys
import time
import unittest

if os.name == "posix":
    import pty


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires Bash and a POSIX PTY")
class VpsTtyTests(unittest.TestCase):
    def exchange(self, continued):
        pid, fd = pty.fork()
        if pid == 0:
            os.environ["PS1"] = "VPS_TEST_PROMPT> "
            os.environ["PROMPT_COMMAND"] = ""
            os.execlp("bash", "bash", "--noprofile", "--norc", "-i")
        data = bytearray()

        def wait_for(needle):
            end = time.monotonic() + 10
            while needle not in data:
                remaining = end - time.monotonic()
                if remaining <= 0 or not select.select([fd], [], [], max(0, remaining))[0]:
                    self.fail("PTY output did not arrive")
                data.extend(os.read(fd, 4096))

        try:
            wait_for(b"VPS_TEST_PROMPT> ")
            command = (
                f"{sys.executable} -c 'print(\"WAITING\", flush=True); "
                "print(\"INPUT=\" + open(\"/dev/tty\").readline().strip(), flush=True)'"
            )
            separator = "; " + chr(92) + "\n" if continued else "\n"
            os.write(fd, (command + separator + "printf trailing\n").encode())
            wait_for(b"\r\nWAITING\r\n")
            if continued:
                os.write(fd, b"READY\n")
                wait_for(b"\r\nINPUT=READY\r\n")
            else:
                wait_for(b"\r\nINPUT=printf trailing\r\n")
        finally:
            os.close(fd)
            os.waitpid(pid, 0)

    def test_separate_pasted_line_consumed_as_attestation(self):
        self.exchange(False)

    def test_continued_shell_command_waits_for_owner(self):
        self.exchange(True)
