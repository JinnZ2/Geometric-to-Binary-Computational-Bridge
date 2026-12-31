"""
one_way.py  (fabrication/power_bonds_2026_12_30/)

Part b. A one-way state: crack length, worn depth, damage. It can stand
still or grow. It never shrinks.

Two pieces, kept apart on purpose:

  grow_only(drive)   the growth-law side. A drive below zero gives no
                     growth. This is where "stand still" comes from.
  OneWay             the guard. It does not trust the law. Any rate or
                     step that would lower the state is recorded as a
                     fault and not applied.

Healing (friction that recovers, a crack that re-bonds) is a different
part with a different state. It is not built here, and a healing rate
sent to a one-way state is reported as a fault, not quietly clipped.

License: CC0. Stdlib only.
"""


def grow_only(drive):
    """A drive at or below zero gives zero growth."""
    return drive if drive > 0.0 else 0.0


class OneWay:
    """Guard for one one-way state."""

    KEEP = 20       # faults kept in full; the rest are only counted

    def __init__(self, name, value=0.0):
        self.name = name
        self.value = float(value)
        self.faults = []
        self.fault_count = 0

    def _fault(self, text):
        self.fault_count += 1
        if len(self.faults) < self.KEEP:
            self.faults.append(text)

    def admit(self, rate, source="", t=None):
        """Check one contribution to d(state)/dt. A negative one is a
        fault; zero is returned in its place."""
        if rate < 0.0:
            when = "" if t is None else " at t = %.6g" % t
            self._fault("%s: %s asked for a rate of %.6g%s; a one-way state "
                        "does not shrink" % (self.name, source or "a part",
                                             rate, when))
            return 0.0
        return rate

    def advance(self, increment, source="", t=None):
        """Apply one step. A negative step is a fault and is not applied."""
        if increment < 0.0:
            when = "" if t is None else " at t = %.6g" % t
            self._fault("%s: %s asked for a step of %.6g%s; a one-way state "
                        "does not shrink" % (self.name, source or "a part",
                                             increment, when))
            return self.value
        self.value += increment
        return self.value

    def accept(self, new_value, t=None):
        """Take a value worked out elsewhere (a time stepper). A lower
        value is a fault and the old one is kept."""
        if new_value < self.value:
            when = "" if t is None else " at t = %.6g" % t
            self._fault("%s: fell from %.9g to %.9g%s"
                        % (self.name, self.value, new_value, when))
            return self.value
        self.value = new_value
        return self.value


def run_drive(drive, t_end, steps, start=0.0, law=grow_only):
    """Integrate d(state)/dt = law(drive(t)) by the midpoint rule.
    Returns (guard, list of values after each step)."""
    guard = OneWay("state", start)
    dt = t_end / steps
    seen = []
    for i in range(steps):
        t_mid = (i + 0.5) * dt
        seen.append(guard.advance(law(drive(t_mid)) * dt, "the law", t_mid))
    return guard, seen
