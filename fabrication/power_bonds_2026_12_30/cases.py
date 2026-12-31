"""
cases.py  (fabrication/power_bonds_2026_12_30/)

The small networks the checks run, and the ones broken on purpose.

Every number here is MADE UP for the check: round values chosen so the
closed-form answers are easy to read. None is a measured property of a
real material, and none comes from a test record.

License: CC0. Stdlib only.
"""
from math import cos, exp, log, sin, sqrt

from .chemical import Mixture, Reaction, Species
from .damage import SofteningStore, double_beam, threshold_law
from .network import (
    CoilOnCore, Crack, DampedLoad, HeatLeak, HeatLink, HeatLump, Inertia,
    MassOnSpring, Network, Part, Reactor, ReactionPart, Spring, Term,
)
from .pairs import OLD_PAIRS

# ---- split beam with a crack (made-up numbers) ----
BEAM_EI = 70e9 * 0.020 * 0.005 ** 3 / 12.0     # N m^2, one arm
BEAM_WIDTH = 0.020                             # m
CRACK_START = 0.050                            # m
RESISTANCE = 300.0                             # J/m^2
MOBILITY = 1.3e-5                              # (m/s) per (J/m^2)
OPENING = 2.0e-3                               # m


def beam_arrest_length(opening=OPENING):
    """Closed form: G = 9 E I q^2 / (4 b a^4) = resistance."""
    return (9.0 * BEAM_EI * opening ** 2 / (4.0 * BEAM_WIDTH * RESISTANCE)) ** 0.25


def beam_threshold_opening(a=CRACK_START):
    """Opening below which the crack stands still."""
    return sqrt(4.0 * BEAM_WIDTH * a ** 4 * RESISTANCE / (9.0 * BEAM_EI))


# ---- e.2 mass on a spring ----
def mass_spring(mass=1.0, stiffness=100.0, damping=0.4, x0=0.01):
    net = Network()
    net.state("q", x0, "m")
    net.state("p", 0.0, "kg m/s", scale=mass * x0 * sqrt(stiffness / mass))
    inertia = net.add(Inertia("p", mass))
    spring = net.add(Spring("q", SofteningStore(lambda a: 1.0 / stiffness,
                                                lambda a: 0.0)))
    net.add(MassOnSpring(inertia, spring, damping))
    return net


def mass_spring_exact(t, mass=1.0, stiffness=100.0, damping=0.4, x0=0.01):
    w0 = sqrt(stiffness / mass)
    decay = damping / (2.0 * mass)
    wd = sqrt(w0 * w0 - decay * decay)
    return x0 * exp(-decay * t) * (cos(wd * t) + decay / wd * sin(wd * t))


# ---- e.3 coil on a core ----
COIL = {"turns": 100.0, "reluctance": 2.0e6, "resistance": 5.0, "volts": 10.0}


def coil():
    net = Network()
    net.state("flux", 0.0, "Wb", scale=1e-4)
    net.add(CoilOnCore("flux", COIL["turns"], COIL["reluctance"],
                       COIL["resistance"], lambda t: COIL["volts"]))
    return net


def coil_exact(t):
    n, rm, r, v = COIL["turns"], COIL["reluctance"], COIL["resistance"], COIL["volts"]
    return v * n / (r * rm) * (1.0 - exp(-t * r * rm / (n * n)))


# ---- e.4 crack with the opening held ----
def held_crack(opening=OPENING, law=None):
    net = Network()
    net.state("q", opening, "m")
    net.state("a", CRACK_START, "m", one_way=True)
    spring = net.add(Spring("q", double_beam(BEAM_EI), damage="a"))
    net.add(Crack(spring, BEAM_WIDTH, law or threshold_law(MOBILITY, RESISTANCE)))
    return net


# ---- e.5 force through a damper onto the cracked beam, with a heat store ----
def push(t):
    """Newtons: up over 1 s, held to 3 s, down over 1 s, then nothing."""
    if t < 1.0:
        return 250.0 * t
    if t < 3.0:
        return 250.0
    if t < 4.0:
        return 250.0 * (4.0 - t)
    return 0.0


def crack_and_heat(crack_class=Crack, extra=None):
    net = Network(ambient_K=293.15)
    net.state("q", 0.0, "m", scale=1e-3)
    net.state("a", CRACK_START, "m", one_way=True)
    net.state("S", 0.0, "J/K")
    lump = net.add(HeatLump("S", 5.0, 293.15, name="beam heat"))
    spring = net.add(Spring("q", double_beam(BEAM_EI), damage="a"))
    net.add(DampedLoad(spring, 2000.0, push, heat_to=lump))
    net.add(crack_class(spring, BEAM_WIDTH, threshold_law(MOBILITY, RESISTANCE),
                        heat_to=lump))
    net.add(HeatLeak(lump, 2.0))
    if extra:
        net.add(extra(spring))
    return net


# ---- e.6, e.7 reactor (made-up species) ----
def species():
    return [Species("A", 0.0, 200.0, 80.0),
            Species("B", -5000.0, 190.0, 80.0),
            Species("solvent", 0.0, 70.0, 75.0)]


def reactor(T_start=298.15, solvent_mol=0.0, reverse_rate=None,
            reaction_class=ReactionPart, n_a=0.95, n_b=0.05):
    mix = Mixture(species())
    net = Network(ambient_K=T_start)
    n0 = [n_a, n_b, solvent_mol]
    net.state("S", mix.entropy_at(T_start, n0), "J/K")
    net.state("nA", n_a, "mol", scale=1.0)
    net.state("nB", n_b, "mol", scale=1.0)
    tank = net.add(Reactor(mix, "S", {0: "nA", 1: "nB"}, fixed={2: solvent_mol}))
    reaction = Reaction(mix, 0, 1, 1600.0, 20e3, reverse_rate=reverse_rate)
    net.add(reaction_class(tank, reaction))
    return net, tank, reaction


def decay_rate(run, state, final):
    """Rate constant of an exponential approach to `final`, from two
    points of the run a third and two thirds of the way through."""
    i, j = len(run.t) // 3, 2 * len(run.t) // 3
    return (log(abs(run.x[i][state] - final) / abs(run.x[j][state] - final))
            / (run.t[j] - run.t[i]))


# ---- two heat stores joined by a link ----
def two_lumps(link_class=HeatLink):
    net = Network(ambient_K=300.0)
    net.state("S1", 0.0, "J/K")
    net.state("S2", 0.0, "J/K")
    hot = net.add(HeatLump("S1", 10.0, 400.0, name="hot lump"))
    cold = net.add(HeatLump("S2", 10.0, 300.0, name="cold lump"))
    net.add(link_class(hot, cold, 0.5))
    return net


# =================================================================
# Broken on purpose. Each is one mistake a real build could make.
# =================================================================
class CrackHalfMissing(Crack):
    """G written by hand as F^2 C'(a) / b: the one-half left out."""

    def driving_force(self, x):
        force = self.spring.force(x)
        return force * force * self.spring.store.slope(x[self.state]) / self.width


class ReactionHeatDropped(ReactionPart):
    """Moves the amounts and forgets to put the released power back as heat."""

    def evaluate(self, t, x, net):
        term = ReactionPart.evaluate(self, t, x, net)
        term.rates[self.reactor.state] = 0.0
        return term


class LinkKeepsEntropy(HeatLink):
    """Conduction written as if entropy were carried through unchanged."""

    def evaluate(self, t, x, net):
        term = Term()
        t1, t2 = self.hot.temperature(x), self.cold.temperature(x)
        q = (t1 - t2) / self.resistance
        term.add(self.hot.state, -q / t1)
        term.add(self.cold.state, q / t1)
        return term


class Healing(Part):
    """A part that tries to close the crack. Not allowed on a one-way state."""

    name = "healing"

    def __init__(self, spring, rate=1e-3):
        self.state = spring.damage
        self.rate = rate

    def evaluate(self, t, x, net):
        term = Term()
        term.add(self.state, -self.rate)
        return term


class OldThermalBond(Part):
    """A part that still declares heat flow x temperature difference."""

    name = "old thermal part"
    bonds = (OLD_PAIRS["thermal"],)


class SpringWrongEffort(Spring):
    """States a force twice the slope of its own energy."""

    def force(self, x):
        return 2.0 * Spring.force(self, x)


def stiffening_store():
    """Compliance that FALLS as the crack grows."""
    return SofteningStore(lambda a: 1e-5 / (1.0 + 20.0 * a),
                          lambda a: -20.0 * 1e-5 / (1.0 + 20.0 * a) ** 2,
                          name="stiffening store")


class NoMixingTerm(Mixture):
    """Chemical potentials with the mixing term left out."""

    def potentials(self, S, n):
        T = self.temperature(S, n)
        return [self.standard_potential(i, T) for i in range(len(n))]
