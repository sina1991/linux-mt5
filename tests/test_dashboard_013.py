"""013 account review: static route and boundary regression (no live orders)."""
import re
import unittest
from linux_mt5.dashboard.__main__ import ASSETS


class Review013(unittest.TestCase):
    def test_exact_route_and_external_assets(self):
        html = ASSETS['/013.html'][1]
        self.assertIn('id="theme-style"', html)
        self.assertIn('<option value="old" selected>', html)
        self.assertIn('<option value="light" selected>', html)
        self.assertIn("lastAppearance='light'", ASSETS['/013-theme.js'][1])
        self.assertIn('id="personal-terminal"', html)
        self.assertIn('id="prop-terminal"', html)
        self.assertNotIn('previewAPI', html)
        self.assertNotRegex(html, r'<script\s*>|<style\b|\sstyle="')
        for src in re.findall(r'(?:href|src)="(013-[^"]+)"', html):
            self.assertIn('/'+src, ASSETS)
        self.assertTrue(ASSETS['/013-app.js'][0].startswith('text/javascript'))

    def test_client_write_fence_and_freshness(self):
        js = ASSETS['/013-app.js'][1]
        self.assertIn("new Set(['add','edit','remove','terminal-start','terminal-release','terminal-connect','terminal-release-job'])", js)
        self.assertIn("!accountWrites.has(JSON.parse(options.body).action)", js)
        self.assertIn("fetch('/linux-mt5'+path", js)
        self.assertNotIn('previewAPI(', js)
        self.assertNotIn('previewSelectTerminal(', js)
        self.assertIn('submitAccountJob',js)
        self.assertIn('crypto.randomUUID()',js)
        self.assertIn('OWNER_ACCOUNT_PERMISSION_REQUIRED', js)
        self.assertIn("button('+ Add Broker',()=>{},true)", js)
        self.assertIn('fresh(bound.observed_unix)&&verifiedRole(role)', js)
        self.assertIn("r.account.connected===true", js)
        self.assertIn("r.terminal?.ownership_verified===true", js)
