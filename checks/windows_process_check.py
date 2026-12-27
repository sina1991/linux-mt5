"""Exercise actual Win32 handles against an executable compiled solely for CI."""
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'src/linux_mt5/bridge/windows_process.py'
spec = importlib.util.spec_from_file_location('native_process_checks', SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@unittest.skipUnless(os.name == 'nt', 'Windows native check')
class NativeWindowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.tmp.name)
        cls.binary = cls.directory / 'terminal64.exe'
        source = cls.directory / 'Fixture.cs'
        source.write_text('''using System; using System.Windows.Forms; using System.IO; using System.Diagnostics;
internal static class Program {
 [STAThread] static void Main() {
  var form = new Form { Text = "Linux MT5 isolated lifecycle fixture" };
  var request = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "restart.request");
  if (File.Exists(request)) {
   File.Delete(request);
   File.WriteAllText(request + ".pid", Process.GetCurrentProcess().Id.ToString());
   var timer = new Timer { Interval = 750 };
   timer.Tick += (s, e) => {
    timer.Stop();
    using (Process.Start(new ProcessStartInfo(Application.ExecutablePath) { UseShellExecute = false })) { }
    form.Close();
   };
   timer.Start();
  }
  Application.Run(form);
 }
}''')
        root = Path(os.environ['WINDIR']) / 'Microsoft.NET'
        compiler = next((p for p in (root/'Framework64/v4.0.30319/csc.exe', root/'Framework/v4.0.30319/csc.exe') if p.exists()), None)
        if compiler is None:
            raise RuntimeError('Expected .NET Framework C# compiler on Windows CI runner')
        subprocess.run([str(compiler), '/nologo', '/target:winexe', '/platform:x64',
                        '/reference:System.Windows.Forms.dll', '/reference:System.Drawing.dll',
                        '/out:' + str(cls.binary), str(source)], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.api = module.WindowsProcesses()

    def tearDown(self):
        for process in self.api.find(str(self.binary)):
            self.api.stop(process, True, .1)

    def test_native_image_creation_time_inventory_and_graceful_stop(self):
        result = module.terminal_lifecycle('terminal_start', str(self.binary), {}, self.api)
        self.assertTrue(result['created'])
        process = result['processes'][0]
        self.assertGreater(process['pid'], 0)
        self.assertGreater(int(process['created']), 0)
        self.assertTrue(module.same_process(process, self.api.find(str(self.binary))[0]))
        repeated = module.terminal_lifecycle('terminal_start', str(self.binary), {}, self.api)
        self.assertFalse(repeated['created'])
        self.assertTrue(module.same_process(repeated['processes'][0], process))
        stopped = module.terminal_lifecycle('terminal_stop', str(self.binary), {'expected': process, 'timeout': 10}, self.api)
        self.assertEqual('stopped', stopped['state'])
        self.assertEqual([], self.api.find(str(self.binary)))

    def test_native_same_launch_replacement_gets_the_receipt(self):
        request = self.directory / 'restart.request'
        request.touch()
        try:
            try:
                result = module.terminal_lifecycle('terminal_start', str(self.binary), {}, self.api)
            except ValueError as exc:
                if getattr(self.api, 'launch_job_assigned', None) is False:
                    self.assertEqual(str(exc), 'TERMINAL_START_UNCONFIRMED')
                    return  # The native supervisor disallowed nested jobs; reject its replacement.
                raise
            process = result['processes'][0]
            self.assertTrue(result['created'])
            self.assertTrue(self.api.launch_job_assigned)
            self.assertNotEqual(process['pid'], int(request.with_suffix('.request.pid').read_text()))
            self.assertTrue(module.same_process(process, self.api.find(str(self.binary))[0]))
        finally:
            request.unlink(missing_ok=True)
            request.with_suffix('.request.pid').unlink(missing_ok=True)

    def test_native_creation_time_mismatch_prevents_force_stop(self):
        result = module.terminal_lifecycle('terminal_start', str(self.binary), {}, self.api)
        process = result['processes'][0]
        wrong = dict(process, created=str(int(process['created']) + 1))
        with self.assertRaisesRegex(ValueError, 'PROCESS_IDENTITY_MISMATCH'):
            module.terminal_lifecycle('terminal_stop', str(self.binary), {'expected': wrong, 'force': True}, self.api)
        self.assertEqual(1, len(self.api.find(str(self.binary))))
        self.assertTrue(self.api.stop(process, True, .1))


if __name__ == '__main__':
    unittest.main(verbosity=2)
