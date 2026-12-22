"""Minimal persisted phase lifecycle. Targets are metadata, not pass/fail calculations."""
from ..contracts import require


class Phase:
    def __init__(self, store):
        self.store = store

    def status(self, phase):
        require(phase in (1, 2, 3), "INVALID_PHASE", "Phase must be 1, 2 or 3.")
        return self.store.state(f"phase:{phase}", {"phase": phase, "status": "setup", "target_percent": {1: 8, 2: 5, 3: 6}[phase]})

    def change(self, phase, action):
        with self.store.transaction():
            state = self.status(phase)
            expected, target = {"start": ("setup", "active"), "stop": ("active", "stopped"),
                                "resume": ("stopped", "active")}[action]
            require(state["status"] == expected, "PHASE_TRANSITION", "Invalid phase transition.")
            if target == "active":
                require(all(self.status(i)["status"] != "active" for i in (1, 2, 3) if i != phase),
                        "PHASE_BUSY", "Another phase is active.")
            state["status"] = target
            self.store.set_state(f"phase:{phase}", state)
            self.store.event("phase." + action, state)
        return state
