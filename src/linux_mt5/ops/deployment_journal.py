"""Durable, fsynced multi-step deployment journal; never describes upgrades as atomic."""
import fcntl
import json
import os
import re
from pathlib import Path
import tempfile
from contextlib import contextmanager

STEPS = ("staged", "quiesced", "backed_up", "cli_installed",
         "adapter_installed", "units_installed", "migrated", "verified", "complete")


def write(path, document):
    path = Path(path)
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".journal-", dir=path.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(document, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class Journal:
    def __init__(self, path, sha):
        self.path, self.sha = Path(path), sha

    def read(self):
        if not self.path.exists():
            return {"schema": 1, "source_sha": self.sha, "steps": [], "inflight": None}
        if (self.path.is_symlink() or self.path.parent.is_symlink()
                or self.path.parent.parent.is_symlink() or not self.path.is_file()):
            raise ValueError("JOURNAL_UNTRUSTED")
        value = json.loads(self.path.read_text())
        if (value.get("schema") != 1 or value.get("source_sha") != self.sha
                or not isinstance(value.get("steps"), list)
                or value["steps"] != list(STEPS[:len(value["steps"])])):
            raise ValueError("JOURNAL_MISMATCH")
        if "abandoned_staged" in value:
            successor = value["abandoned_staged"]
            if (value["steps"] != ["staged"] or value["inflight"] is not None
                    or value.get("rolled_back") or not isinstance(successor, str)
                    or re.fullmatch(r"[a-f0-9]{40}", successor) is None or successor == self.sha):
                raise ValueError("JOURNAL_ABANDONMENT_INVALID")
        return value

    @contextmanager
    def lock(self):
        if self.path.parent.is_symlink() or self.path.parent.parent.is_symlink():
            raise ValueError("JOURNAL_DIRECTORY_SYMLINK")
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if self.path.parent.is_symlink() or self.path.parent.parent.is_symlink():
            raise ValueError("JOURNAL_DIRECTORY_SYMLINK")
        fd = os.open(self.path.parent/"lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def next(self):
        value = self.read()
        if "abandoned_staged" in value:
            raise ValueError("DEPLOYMENT_STAGED_ABANDONED")
        if value["inflight"]:
            raise ValueError("INTERRUPTED_DEPLOYMENT_REVIEW_REQUIRED")
        if value.get("rolled_back"):
            return None
        return STEPS[len(value["steps"])] if len(value["steps"]) < len(STEPS) else None

    def begin(self, step):
        value = self.read()
        if value["inflight"] or self.next() != step:
            raise ValueError("DEPLOYMENT_ORDER_INVALID")
        value["inflight"] = step
        write(self.path, value)

    def complete(self, step):
        value = self.read()
        if value["inflight"] != step or self.next_unchecked(value) != step:
            raise ValueError("DEPLOYMENT_COMPLETION_INVALID")
        value["steps"].append(step)
        value["inflight"] = None
        write(self.path, value)

    @staticmethod
    def next_unchecked(value):
        return STEPS[len(value["steps"])] if len(value["steps"]) < len(STEPS) else None

    def abandon_staged(self, successor_sha):
        """Mark a verified staging-only run retired; caller holds deployment locks."""
        value = self.read()
        if (value["steps"] != ["staged"] or value["inflight"] is not None
                or value.get("rolled_back") or "abandoned_staged" in value
                or not isinstance(successor_sha, str)
                or re.fullmatch(r"[a-f0-9]{40}", successor_sha) is None
                or successor_sha == self.sha):
            raise ValueError("STAGED_ABANDONMENT_NOT_ALLOWED")
        value["abandoned_staged"] = successor_sha
        write(self.path, value)

    def recovery(self):
        state = self.read()
        report = {"source_sha": self.sha, "completed": state["steps"],
                "inflight": state["inflight"],
                "next": None if state["inflight"] else self.next_unchecked(state),
                "automatic_replay_allowed": False,
                "rolled_back": bool(state.get("rolled_back"))}
        if "abandoned_staged" in state:
            report.update(abandoned_staged=state["abandoned_staged"], next=None)
        return report
