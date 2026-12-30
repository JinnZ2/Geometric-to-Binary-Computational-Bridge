"""
units.py  (fabrication/power_bonds_2026_12_30/)

Units as whole-number exponents over six SI base units. Just enough to
ask one question of a pair of bond variables: is the product a watt?

Counts (photons, turns, cycles) carry no unit here, so this check cannot
tell a photon rate from any other "per second". That limit is stated in
README.md.

License: CC0. Stdlib only.
"""

BASE = ("kg", "m", "s", "A", "K", "mol")


class Unit:
    """A unit is a tuple of six exponents, in the order of BASE."""

    __slots__ = ("exp",)

    def __init__(self, exp=(0, 0, 0, 0, 0, 0)):
        exp = tuple(int(e) for e in exp)
        if len(exp) != len(BASE):
            raise ValueError("a unit needs %d exponents" % len(BASE))
        self.exp = exp

    def __mul__(self, other):
        return Unit(a + b for a, b in zip(self.exp, other.exp))

    def __truediv__(self, other):
        return Unit(a - b for a, b in zip(self.exp, other.exp))

    def __pow__(self, n):
        return Unit(a * int(n) for a in self.exp)

    def __eq__(self, other):
        return isinstance(other, Unit) and self.exp == other.exp

    def __hash__(self):
        return hash(self.exp)

    def __repr__(self):
        return "Unit(%s)" % show(self)


ONE = Unit()
KG = Unit((1, 0, 0, 0, 0, 0))
M = Unit((0, 1, 0, 0, 0, 0))
S = Unit((0, 0, 1, 0, 0, 0))
AMP = Unit((0, 0, 0, 1, 0, 0))
KELVIN = Unit((0, 0, 0, 0, 1, 0))
MOL = Unit((0, 0, 0, 0, 0, 1))

NEWTON = KG * M / S ** 2
JOULE = NEWTON * M
WATT = JOULE / S
PASCAL = NEWTON / M ** 2
VOLT = WATT / AMP
WEBER = VOLT * S

_NAMED = (
    (WATT, "W"),
    (JOULE, "J"),
    (WATT * KELVIN, "W K"),
    (WATT * KG / M ** 3, "W kg/m^3"),
    (VOLT / (M * S), "V/(m s)"),
)


def show(unit):
    """Readable form: a known name where there is one, base units otherwise."""
    for known, name in _NAMED:
        if unit == known:
            return name
    parts = []
    for name, e in zip(BASE, unit.exp):
        if e == 1:
            parts.append(name)
        elif e != 0:
            parts.append("%s^%d" % (name, e))
    return " ".join(parts) if parts else "1"


def is_watt(unit):
    return unit == WATT
