"""Injectable wall and monotonic observation; no network or clock service dependency."""
import time
from .startup import boot_identity


class ClockObservation:
    def __init__(self, wall=time.time, monotonic=time.monotonic, boot=boot_identity):
        self.wall, self.monotonic, self.boot = wall, monotonic, boot

    def observe(self):
        return dict(wall=self.wall(), mono=self.monotonic(), boot=self.boot())
