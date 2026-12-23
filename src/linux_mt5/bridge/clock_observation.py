"""Injectable wall and monotonic observation; no network or clock service dependency."""
import time
from .startup import boot_identity


class ClockObservation:
    def __init__(self, wall=None, monotonic=None, boot=None):
        self.wall, self.monotonic, self.boot = wall or time.time, monotonic or time.monotonic, boot or boot_identity

    def observe(self):
        return dict(wall=self.wall(), mono=self.monotonic(), boot=self.boot())
