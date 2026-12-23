"""Run observer tests in isolation from the trading package."""
import os
from pathlib import Path
import subprocess
import sys
import unittest


class AccountIntegration(unittest.TestCase):
    def test_adapter_suite(self):
        root = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-v'],
                       cwd=root/'deploy/accounts', check=True,
                       env=dict(os.environ, PYTHONPATH=str(root/'src')))
