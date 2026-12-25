"""Stable management error codes, independent of presentation."""
import re


class ManagementError(Exception):
    def __init__(self, code):
        self.code = code if isinstance(code, str) and re.fullmatch(r'[A-Z0-9_]{1,80}', code) else 'OPERATION_FAILED'
        super().__init__(self.code)


def require(condition, code):
    if not condition:
        raise ManagementError(code)
