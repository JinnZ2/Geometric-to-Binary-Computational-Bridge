"""
damage.py  (fabrication/power_bonds_2026_12_30/)

Part c. The damage part.

    crack driving force G [J/m^2]  x  new crack area per second [m^2/s]  =  watts

and it runs one way: the area rate is never negative.

G is not a free input. It is the slope of an elastic store's energy
against crack area, taken at fixed opening:

    store energy   E(q, a) = q^2 / (2 C(a))        q opening [m], a crack length [m]
    force          F = dE/dq = q / C(a)
    driving force  G = -(1/b) dE/da = q^2 C'(a) / (2 b C(a)^2)      b width [m]

A store "softens as damage grows" when its compliance C(a) rises with a.
Then G is positive and every bit of growth lets energy out of the store.

What happens to the released energy is NOT settled here. This part sends
all of G x area rate to heat. In a real solid some stays in the new
surfaces and in worked metal. And in fatigue of metals the heat made per
new area is set mostly by repeated plastic work near the tip, which G
does not count. A network for that case needs its heat-per-area as an
input. That is PROPOSED, not shown.

License: CC0. Stdlib only.
"""
from .one_way import grow_only


class SofteningStore:
    """Elastic store whose compliance depends on a one-way damage state.

    compliance(a) in m/N. `slope(a)` is dC/da; when it is not given it
    is taken by central difference.
    """

    def __init__(self, compliance, slope=None, name="spring"):
        self.compliance = compliance
        self._slope = slope
        self.name = name

    def slope(self, a):
        if self._slope is not None:
            return self._slope(a)
        h = 1e-6 * max(abs(a), 1e-9)
        return (self.compliance(a + h) - self.compliance(a - h)) / (2.0 * h)

    def energy(self, q, a):
        return q * q / (2.0 * self.compliance(a))

    def force(self, q, a):
        return q / self.compliance(a)

    def energy_slope_a(self, q, a):
        """dE/da at fixed opening. Negative for a softening store."""
        c = self.compliance(a)
        return -q * q * self.slope(a) / (2.0 * c * c)

    def driving_force(self, q, a, width):
        """G in J/m^2 at opening q and crack length a."""
        return -self.energy_slope_a(q, a) / width

    def driving_force_at_load(self, force, a, width):
        """G in J/m^2 at a given force: F^2 C'(a) / (2 b)."""
        return force * force * self.slope(a) / (2.0 * width)


def double_beam(bending_stiffness):
    """Two-arm split beam (double cantilever), simple beam theory.
    bending_stiffness = E I of ONE arm, in N m^2.
    Opening = 2 F a^3 / (3 E I), so C(a) = 2 a^3 / (3 E I)."""
    ei = float(bending_stiffness)
    return SofteningStore(lambda a: 2.0 * a ** 3 / (3.0 * ei),
                          lambda a: 2.0 * a ** 2 / ei,
                          name="double beam")


def stiffening_faults(store, a_low, a_high, points=50):
    """Crack lengths in the range where the store gets STIFFER as the
    crack grows. Empty for a store that softens (or stays the same)."""
    bad = []
    for i in range(points + 1):
        a = a_low + (a_high - a_low) * i / points
        if store.slope(a) < 0.0:
            bad.append(a)
    return bad


# -----------------------------------------------------------------
# Growth laws. Each returns d(a)/dt in m/s and never a negative number.
# -----------------------------------------------------------------
def threshold_law(mobility, resistance):
    """da/dt = mobility * (G - resistance) above the resistance, else 0.
    mobility in (m/s) per (J/m^2); resistance in J/m^2."""
    def law(g):
        return mobility * grow_only(g - resistance)
    return law


def power_law(coefficient, exponent):
    """da/dt = coefficient * G^exponent for G above zero, else 0."""
    def law(g):
        return coefficient * g ** exponent if g > 0.0 else 0.0
    return law


def crack_power(g, width, length_rate):
    """Watts leaving the store through the crack: G x b x da/dt."""
    return g * width * length_rate


# -----------------------------------------------------------------
# Closed forms and ledgers without a time step.
# -----------------------------------------------------------------
def arrest_length(store, opening, width, resistance, a_start, a_far, tol=1e-12):
    """Crack length at which G falls to the resistance, opening held.
    Bisection on the store itself; None when G is already below the
    resistance at a_start (the crack stands still)."""
    def excess(a):
        return store.driving_force(opening, a, width) - resistance
    if excess(a_start) <= 0.0:
        return None
    lo, hi = a_start, a_far
    if excess(hi) > 0.0:
        raise ValueError("G is still above the resistance at a_far")
    while hi - lo > tol * max(abs(hi), 1.0):
        mid = 0.5 * (lo + hi)
        if excess(mid) > 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _simpson(f, lo, hi, n=2000):
    if n % 2:
        n += 1
    h = (hi - lo) / n
    total = f(lo) + f(hi)
    for i in range(1, n):
        total += f(lo + i * h) * (4.0 if i % 2 else 2.0)
    return total * h / 3.0


def held_opening_ledger(store, opening, width, a0, a1, g=None):
    """Opening held, crack grows a0 -> a1. No work comes in.
    Returns energy dropped by the store, energy through the crack port,
    and the gap between them. `g(a)` replaces the store's own G when
    given (used to test a hand-written G)."""
    if g is None:
        def g(a):
            return store.driving_force(opening, a, width)
    dropped = store.energy(opening, a0) - store.energy(opening, a1)
    through = width * _simpson(g, a0, a1)
    return {"store_drop_J": dropped, "crack_J": through, "gap_J": dropped - through}


def held_load_ledger(store, force, width, a0, a1, g=None):
    """Force held, crack grows a0 -> a1. The load does work as the
    opening grows. Work in = rise in stored energy + energy through the
    crack port."""
    if g is None:
        def g(a):
            return store.driving_force_at_load(force, a, width)
    c0, c1 = store.compliance(a0), store.compliance(a1)
    work_in = force * force * (c1 - c0)
    stored = 0.5 * force * force * (c1 - c0)
    through = width * _simpson(g, a0, a1)
    return {"work_in_J": work_in, "stored_J": stored, "crack_J": through,
            "gap_J": work_in - stored - through}
