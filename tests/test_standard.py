"""Check project documentation and shell entry points in Git checkouts."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless((ROOT/'.git').exists(), 'Requires tracked-file inventory')
class Standard(unittest.TestCase):
    def test_inventory(self):
        for script in ('file_index', 'update_handbook'):
            subprocess.run([sys.executable, f'scripts/{script}.py', '--check'], cwd=ROOT, check=True)

    def test_shell_syntax(self):
        subprocess.run(['bash','-n','update.sh'], cwd=ROOT, check=True)
