"""
network.py  (fabrication/power_bonds_2026_12_30/)

Part e. A step in time.

A network is a list of named states and a list of parts. Each part adds
its own terms to dx/dt, and says, in watts, what it takes in from
outside, what it hands out, and what it turns to heat. The network can
print the equations it is about to run, and it runs them with a fixed
fourth-order Runge-Kutta step.

THE LEDGER, checked at every step:

    power in = stored + out + lost

    in      power crossing into the network from a source
    out     power handed to a load outside the network
    lost    heat leaving the network to its surroundings
    stored  rate of change of the energy held in the stores
            = sum over stores of (effort x rate of its state)

A part that dissipates sends its heat either to a heat store inside the
network (then it is stored, as entropy at that store's temperature) or
straight out (then it is lost). Nothing vanishes. Thermal bonds use
temperature and entropy flow, so a heat store's effort is its
temperature and its state is its entropy.

Three more checks run with it:

    second law   no part makes negative entropy, at any step
    one way      no part pushes a one-way state down, at any step
    stores       each store's stated efforts are the slopes of its own
                 energy function (checked by finite difference at the
                 start state)

and one on the stepper itself: over each step, the change in stored
energy matches the integral of in - out - lost.

What the ledger cannot see: a wrong number that is wrong the same way
in a part's rate and in its power claim; a store with the wrong energy
function AND matching wrong efforts; anything about whether the parts
describe a real material.

License: CC0. Stdlib only.
"""
from math import isfinite

from .damage import crack_power
from .one_way import OneWay, grow_only
from .pairs import POWER_PAIRS, lump_temperature


def _step_sizes(t_end, dt):
    """Whole steps of dt followed by a short final step, ending at t_end."""
    if not isfinite(t_end) or not isfinite(dt) or dt <= 0.0 or t_end < 0.0:
        raise ValueError("need finite t_end >= 0 and dt > 0")
    if t_end == 0.0:
        return []
    whole = int(t_end // dt)
    remainder = t_end - whole * dt
    sizes = [dt] * whole
    if remainder > 1e-14 * max(1.0, abs(t_end)):
        sizes.append(remainder)
    elif whole:
        sizes[-1] = t_end - dt * (whole - 1)
    else:
        sizes.append(t_end)
    return sizes


class Term:
    """What one part contributes at one instant."""

    __slots__ = ("rates", "power_in", "power_out", "lost", "entropy_made", "faults")

    def __init__(self):
        self.rates = {}
        self.power_in = 0.0
        self.power_out = 0.0
        self.lost = 0.0
        self.entropy_made = 0.0
        self.faults = []

    def add(self, state, value):
        self.rates[state] = self.rates.get(state, 0.0) + value


class Part:
    """Base class. A store overrides energy() and efforts(); a coupling
    overrides evaluate() and lines()."""

    name = "part"
    bonds = ()          # names in pairs.POWER_PAIRS, or Pair objects

    def energy(self, x):
        return 0.0

    def efforts(self, x):
        """dE/dx for each state this store's energy depends on."""
        return {}

    def evaluate(self, t, x, net):
        return Term()

    def lines(self):
        """Text of this part's term in each state's equation."""
        return {}

    def where(self):
        """Text of any definitions the lines use."""
        return []


def send_heat(term, power, x, net, lump):
    """Turn `power` watts into heat: into a heat store when one is named,
    out to the surroundings otherwise."""
    if lump is None:
        term.lost += power
        term.entropy_made += power / net.ambient_K
    else:
        T = lump.temperature(x)
        term.add(lump.state, power / T)
        term.entropy_made += power / T


def _heat_text(lump):
    return "lost to the surroundings" if lump is None else "to " + lump.name


# -----------------------------------------------------------------
# Thermal parts
# -----------------------------------------------------------------
class HeatLump(Part):
    """Heat store. State: entropy S [J/K], counted from T = T_ref.
    T = T_ref exp(S / C),  U = C T."""

    bonds = ("thermal",)

    def __init__(self, state, capacity, T_ref, name="heat lump"):
        self.state = state
        self.capacity = float(capacity)
        self.T_ref = float(T_ref)
        self.name = name

    def temperature(self, x):
        return lump_temperature(x[self.state], self.capacity, self.T_ref)

    def energy(self, x):
        return self.capacity * self.temperature(x)

    def efforts(self, x):
        return {self.state: self.temperature(x)}

    def where(self):
        return ["T(%s) = T_ref exp(%s / C)   [%s]" % (self.state, self.state, self.name)]


class HeatLeak(Part):
    """Conduction from a heat store to the surroundings."""

    bonds = ("thermal",)

    def __init__(self, lump, resistance, name="heat leak"):
        self.lump = lump
        self.resistance = float(resistance)
        self.name = name

    def evaluate(self, t, x, net):
        term = Term()
        T = self.lump.temperature(x)
        q = (T - net.ambient_K) / self.resistance
        term.add(self.lump.state, -q / T)
        term.lost += q
        term.entropy_made += q * (1.0 / net.ambient_K - 1.0 / T)
        return term

    def lines(self):
        return {self.lump.state: "- (T - T_amb) / (R_th T)"}


class HeatLink(Part):
    """Conduction between two heat stores. Entropy leaves the hot one as
    q / T_hot and arrives at the cold one as q / T_cold, which is more."""

    bonds = ("thermal",)

    def __init__(self, hot, cold, resistance, name="heat link"):
        self.hot = hot
        self.cold = cold
        self.resistance = float(resistance)
        self.name = name

    def evaluate(self, t, x, net):
        term = Term()
        t1, t2 = self.hot.temperature(x), self.cold.temperature(x)
        q = (t1 - t2) / self.resistance
        term.add(self.hot.state, -q / t1)
        term.add(self.cold.state, q / t2)
        term.entropy_made += q * (1.0 / t2 - 1.0 / t1)
        return term

    def lines(self):
        return {self.hot.state: "- q / T1", self.cold.state: "+ q / T2"}

    def where(self):
        return ["q = (T1 - T2) / R_link   [%s]" % self.name]


# -----------------------------------------------------------------
# Mechanical parts
# -----------------------------------------------------------------
class Inertia(Part):
    """Moving mass. State: momentum p [kg m/s]. E = p^2 / (2 m)."""

    bonds = ("mechanical",)

    def __init__(self, state, mass, name="mass"):
        self.state = state
        self.mass = float(mass)
        self.name = name

    def velocity(self, x):
        return x[self.state] / self.mass

    def energy(self, x):
        return x[self.state] ** 2 / (2.0 * self.mass)

    def efforts(self, x):
        return {self.state: self.velocity(x)}


class Spring(Part):
    """Elastic store. State: opening q [m]. With `damage` set to the name
    of a one-way state, the compliance depends on it (a softening store)."""

    bonds = ("mechanical",)

    def __init__(self, state, store, damage=None, fixed_length=0.0, name="spring"):
        self.state = state
        self.store = store
        self.damage = damage
        self.fixed_length = fixed_length
        self.name = name

    def length(self, x):
        return x[self.damage] if self.damage else self.fixed_length

    def force(self, x):
        return self.store.force(x[self.state], self.length(x))

    def energy(self, x):
        return self.store.energy(x[self.state], self.length(x))

    def efforts(self, x):
        out = {self.state: self.force(x)}
        if self.damage:
            out[self.damage] = self.store.energy_slope_a(x[self.state], self.length(x))
        return out

    def where(self):
        tail = "(%s)" % self.damage if self.damage else ""
        return ["F_spring = %s / C%s   [%s]" % (self.state, tail, self.name)]


class MassOnSpring(Part):
    """Mass, spring and damper in line, pushed by an outside force F(t)."""

    bonds = ("mechanical",)

    def __init__(self, inertia, spring, damping, force=None, heat_to=None,
                 name="mass on spring"):
        self.inertia = inertia
        self.spring = spring
        self.damping = float(damping)
        self.force = force
        self.heat_to = heat_to
        self.name = name

    def evaluate(self, t, x, net):
        term = Term()
        v = self.inertia.velocity(x)
        push = self.force(t) if self.force else 0.0
        term.add(self.spring.state, v)
        term.add(self.inertia.state, push - self.spring.force(x) - self.damping * v)
        term.power_in += push * v
        send_heat(term, self.damping * v * v, x, net, self.heat_to)
        return term

    def lines(self):
        out = {self.spring.state: "%s / m" % self.inertia.state,
               self.inertia.state: "F(t) - F_spring - c %s / m" % self.inertia.state}
        if self.heat_to is not None:
            out[self.heat_to.state] = "+ c v^2 / T"
        return out


class DampedLoad(Part):
    """An outside force F(t) pushing a spring through a damper, no mass:
    c dq/dt = F(t) - F_spring."""

    bonds = ("mechanical",)

    def __init__(self, spring, damping, force, heat_to=None, name="damped load"):
        self.spring = spring
        self.damping = float(damping)
        self.force = force
        self.heat_to = heat_to
        self.name = name

    def evaluate(self, t, x, net):
        term = Term()
        push = self.force(t)
        v = (push - self.spring.force(x)) / self.damping
        term.add(self.spring.state, v)
        term.power_in += push * v
        send_heat(term, self.damping * v * v, x, net, self.heat_to)
        return term

    def lines(self):
        out = {self.spring.state: "(F(t) - F_spring) / c"}
        if self.heat_to is not None:
            out[self.heat_to.state] = "+ c (d%s/dt)^2 / T" % self.spring.state
        return out


# -----------------------------------------------------------------
# Damage part
# -----------------------------------------------------------------
class Crack(Part):
    """One crack in a softening spring. State: crack length a [m], one way.

    G comes from the spring's own energy slope. Growth follows `law(G)`.
    All of G x width x da/dt is sent to heat (see damage.py for what that
    leaves out).
    """

    bonds = ("damage", "thermal")

    def __init__(self, spring, width, law, heat_to=None, name="crack"):
        if not spring.damage:
            raise ValueError("the spring has no damage state for a crack to grow in")
        self.spring = spring
        self.state = spring.damage
        self.width = float(width)
        self.law = law
        self.heat_to = heat_to
        self.name = name

    def driving_force(self, x):
        return self.spring.store.driving_force(x[self.spring.state],
                                               x[self.state], self.width)

    def evaluate(self, t, x, net):
        term = Term()
        g = self.driving_force(x)
        if g < 0.0:
            term.faults.append("%s: driving force is negative (%.6g J/m^2): the "
                               "store stiffens as the crack grows" % (self.name, g))
        rate = grow_only(self.law(g))
        term.add(self.state, rate)
        send_heat(term, crack_power(g, self.width, rate), x, net, self.heat_to)
        return term

    def lines(self):
        out = {self.state: "grow_only( law(G) )"}
        if self.heat_to is not None:
            out[self.heat_to.state] = "+ G b (d%s/dt) / T" % self.state
        return out

    def where(self):
        return ["G = -(1/b) dE_spring/d%s at fixed %s  =  %s^2 C'(%s) / (2 b C(%s)^2)"
                "   [%s; heat %s]"
                % (self.state, self.spring.state, self.spring.state, self.state,
                   self.state, self.name, _heat_text(self.heat_to))]


# -----------------------------------------------------------------
# Electrical and magnetic part
# -----------------------------------------------------------------
class CoilOnCore(Part):
    """A coil of N turns on a core of reluctance Rm, fed by a voltage V(t)
    through a resistance. State: flux [Wb].

        N d(flux)/dt = V(t) - R i,    i = Rm flux / N

    The core STORES: E = Rm flux^2 / 2. Its bond is MMF x flux rate."""

    bonds = ("electrical", "magnetic")

    def __init__(self, state, turns, reluctance, resistance, voltage,
                 heat_to=None, name="coil on core"):
        self.state = state
        self.turns = float(turns)
        self.reluctance = float(reluctance)
        self.resistance = float(resistance)
        self.voltage = voltage
        self.heat_to = heat_to
        self.name = name

    def current(self, x):
        return self.reluctance * x[self.state] / self.turns

    def energy(self, x):
        return 0.5 * self.reluctance * x[self.state] ** 2

    def efforts(self, x):
        return {self.state: self.reluctance * x[self.state]}      # the MMF

    def evaluate(self, t, x, net):
        term = Term()
        v = self.voltage(t)
        i = self.current(x)
        term.add(self.state, (v - self.resistance * i) / self.turns)
        term.power_in += v * i
        send_heat(term, self.resistance * i * i, x, net, self.heat_to)
        return term

    def lines(self):
        return {self.state: "(V(t) - R i) / N"}

    def where(self):
        return ["i = Rm %s / N   [%s]" % (self.state, self.name)]


# -----------------------------------------------------------------
# Chemical parts
# -----------------------------------------------------------------
class Reactor(Part):
    """An ideal mixture as a store. States: its entropy and the amounts
    of the species that change. `fixed` holds amounts that do not change
    (a solvent). Acts as a heat store for HeatLeak and send_heat."""

    bonds = ("chemical", "thermal")

    def __init__(self, mixture, entropy_state, amount_states, fixed=None,
                 name="reactor"):
        self.mixture = mixture
        self.state = entropy_state
        self.amount_states = dict(amount_states)      # species index -> state name
        self.fixed = dict(fixed or {})                # species index -> mol
        self.name = name

    def amounts(self, x):
        n = [0.0] * len(self.mixture.species)
        for i, state in self.amount_states.items():
            n[i] = x[state]
        for i, value in self.fixed.items():
            n[i] = value
        return n

    def temperature(self, x):
        return self.mixture.temperature(x[self.state], self.amounts(x))

    def energy(self, x):
        return self.mixture.enthalpy(x[self.state], self.amounts(x))

    def efforts(self, x):
        n = self.amounts(x)
        mu = self.mixture.potentials(x[self.state], n)
        out = {self.state: self.mixture.temperature(x[self.state], n)}
        for i, state in self.amount_states.items():
            out[state] = mu[i]
        return out


class ReactionPart(Part):
    """A <-> B inside a Reactor. The power affinity x rate comes back as
    entropy made in the same reactor."""

    bonds = ("chemical", "thermal")

    def __init__(self, reactor, reaction, name="reaction"):
        self.reactor = reactor
        self.reaction = reaction
        self.name = name
        self.state_a = reactor.amount_states[reaction.a]
        self.state_b = reactor.amount_states[reaction.b]

    def evaluate(self, t, x, net):
        term = Term()
        n = self.reactor.amounts(x)
        S = x[self.reactor.state]
        T = self.reactor.mixture.temperature(S, n)
        r = self.reaction.rate(T, n)
        affinity = self.reaction.affinity(S, n)
        term.add(self.state_a, -r)
        term.add(self.state_b, r)
        term.add(self.reactor.state, affinity * r / T)
        term.entropy_made += affinity * r / T
        return term

    def lines(self):
        return {self.state_a: "- r", self.state_b: "+ r",
                self.reactor.state: "+ (mu_A - mu_B) r / T"}

    def where(self):
        return ["r = kf(T) %s - kr(T) %s,  kr = kf / K(T)   [%s]"
                % (self.state_a, self.state_b, self.name)]


# -----------------------------------------------------------------
# The network and its run
# -----------------------------------------------------------------
class Run:
    """Result of Network.run()."""

    def __init__(self):
        self.t = []
        self.x = []                    # list of {state: value}
        self.rows = []                 # per step: (t, in, stored, out, lost, gap)
        self.energy_in = 0.0
        self.energy_out = 0.0
        self.energy_lost = 0.0
        self.energy_stored = 0.0
        self.requested_t_end = 0.0
        self.end_time = 0.0
        self.end_time_ok = True
        self.worst_power_gap = 0.0     # as a share of the power moving
        self.worst_energy_gap = 0.0    # as a share of the energy moved in the step
        self.least_entropy_made = 0.0  # W/K, the most negative seen for one part
        self.ledger_faults = []
        self.step_faults = []
        self.second_law_faults = []
        self.one_way_faults = []
        self.part_faults = []
        self.store_faults = []
        self.bond_faults = []
        self.fault_counts = {}

    KEEP = 5

    def note(self, kind, text):
        self.fault_counts[kind] = self.fault_counts.get(kind, 0) + 1
        bucket = getattr(self, kind)
        if len(bucket) < self.KEEP:
            bucket.append(text)

    def clean(self):
        return not self.fault_counts

    def summary(self):
        lines = ["energy in %.6g J = stored %.6g + out %.6g + lost %.6g  (gap %.3g J)"
                 % (self.energy_in, self.energy_stored, self.energy_out,
                    self.energy_lost,
                    self.energy_in - self.energy_stored - self.energy_out
                    - self.energy_lost),
                 "worst power gap %.2e of the power moving; worst step energy gap "
                 "%.2e of the energy moved"
                 % (self.worst_power_gap, self.worst_energy_gap)]
        for kind, count in sorted(self.fault_counts.items()):
            lines.append("%s: %d, first: %s" % (kind, count, getattr(self, kind)[0]))
        return lines


class Network:
    def __init__(self, ambient_K=293.15):
        self.ambient_K = float(ambient_K)
        self.names = []
        self.start = {}
        self.units = {}
        self.scale = {}
        self.one_way = set()
        self.parts = []

    def state(self, name, start, unit="", one_way=False, scale=None):
        if name in self.start:
            raise ValueError("state %s is already there" % name)
        self.names.append(name)
        self.start[name] = float(start)
        self.units[name] = unit
        self.scale[name] = scale if scale else (abs(start) if start else 1.0)
        if one_way:
            self.one_way.add(name)
        return name

    def add(self, part):
        self.parts.append(part)
        return part

    # ---- checks that need no time step ----
    def bond_faults(self):
        """Every bond a part declares must multiply to watts."""
        faults = []
        for part in self.parts:
            for bond in part.bonds:
                pair = POWER_PAIRS.get(bond) if isinstance(bond, str) else bond
                if pair is None:
                    faults.append("%s: bond '%s' is not in the power pairs"
                                  % (part.name, bond))
                elif not pair.is_power():
                    faults.append("%s: %s x %s (%s) is not watts"
                                  % (part.name, pair.flow, pair.effort, pair.medium))
        return faults

    def store_faults(self, x=None, rel=1e-5):
        """Each store's efforts against the slope of its own energy."""
        x = dict(self.start if x is None else x)
        faults = []
        for part in self.parts:
            for state, stated in part.efforts(x).items():
                h = 1e-6 * self.scale[state]
                up, down = dict(x), dict(x)
                up[state] += h
                down[state] -= h
                slope = (part.energy(up) - part.energy(down)) / (2.0 * h)
                rounding = 2e-15 * (abs(part.energy(up)) + abs(part.energy(down))) / h
                if abs(slope - stated) > rel * max(abs(slope), abs(stated)) + rounding:
                    faults.append("%s: effort for %s stated %.9g, energy slope %.9g"
                                  % (part.name, state, stated, slope))
        return faults

    # ---- the equations, as text ----
    def equations(self):
        terms = {name: [] for name in self.names}
        notes = []
        for part in self.parts:
            for state, text in part.lines().items():
                terms[state].append(text)
            notes.extend(part.where())
        out = []
        for name in self.names:
            body = " ".join(terms[name]) if terms[name] else "0"
            if body.startswith("+ "):
                body = body[2:]
            tag = "   one way" if name in self.one_way else ""
            unit = "   [%s per s]" % self.units[name] if self.units[name] else ""
            out.append("d(%s)/dt = %s%s%s" % (name, body, unit, tag))
        return out + ["  " + line for line in notes]

    def energy(self, x):
        return sum(part.energy(x) for part in self.parts)

    # ---- one evaluation of every part ----
    def evaluate(self, t, x, run=None):
        rates = {name: 0.0 for name in self.names}
        p_in = p_out = lost = 0.0
        made = []
        for part in self.parts:
            term = part.evaluate(t, x, self)
            for state, value in term.rates.items():
                if state in self.one_way and value < 0.0:
                    if run is not None:
                        run.note("one_way_faults",
                                 "%s: %s asked for a rate of %.6g at t = %.6g; a "
                                 "one-way state does not shrink"
                                 % (state, part.name, value, t))
                    value = 0.0
                rates[state] += value
            p_in += term.power_in
            p_out += term.power_out
            lost += term.lost
            made.append((part.name, term.entropy_made))
            if run is not None:
                for text in term.faults:
                    run.note("part_faults", text)
        return rates, p_in, p_out, lost, made

    def stored_rate(self, x, rates):
        """Sum over stores of effort x rate, and the sum of the sizes of
        the terms (for scaling a gap)."""
        total = size = 0.0
        for part in self.parts:
            for state, effort in part.efforts(x).items():
                total += effort * rates[state]
                size += abs(effort * rates[state])
        return total, size

    # ---- the run ----
    def run(self, t_end, dt, tol=1e-6, step_tol=1e-3, keep_every=1):
        """tol: allowed gap in the power ledger, as a share of the power
        moving. step_tol: allowed gap between the change in stored energy
        over one step and the integral of in - out - lost; this one tests
        the step size, not the parts."""
        run = Run()
        for text in self.bond_faults():
            run.note("bond_faults", text)
        for text in self.store_faults():
            run.note("store_faults", text)

        names = self.names
        n = len(names)
        guards = {name: OneWay(name, self.start[name]) for name in self.one_way}

        def slope(t, y, watch=None):
            x = dict(zip(names, y[:n]))
            rates, p_in, p_out, lost, _ = self.evaluate(t, x, watch)
            return [rates[name] for name in names] + [p_in, p_out, lost]

        y = [self.start[name] for name in names] + [0.0, 0.0, 0.0]
        sizes = _step_sizes(t_end, dt)
        steps = len(sizes)
        run.requested_t_end = t_end
        t = 0.0
        x = dict(zip(names, y[:n]))
        held = [part.energy(x) for part in self.parts]
        e_start = sum(held)
        peak_power = peak_step = 0.0
        run.t.append(t)
        run.x.append(x)

        for step, h in enumerate(sizes):
            # the ledger, as powers, at the start of the step
            rates, p_in, p_out, lost, made = self.evaluate(t, x, run)
            stored, size = self.stored_rate(x, rates)
            gap = p_in - stored - p_out - lost
            moving = abs(p_in) + abs(p_out) + abs(lost) + size
            peak_power = max(peak_power, moving)
            floor = max(moving, 1e-9 * peak_power)
            share = abs(gap) / floor if floor > 0.0 else 0.0
            run.worst_power_gap = max(run.worst_power_gap, share)
            if share > tol:
                run.note("ledger_faults",
                         "t = %.6g: in %.6g W, stored %.6g, out %.6g, lost %.6g, "
                         "gap %.3g W" % (t, p_in, stored, p_out, lost, gap))
            for part_name, value in made:
                run.least_entropy_made = min(run.least_entropy_made, value)
                if value < 0.0 and abs(value) * self.ambient_K > tol * moving:
                    run.note("second_law_faults",
                             "t = %.6g: %s makes %.6g W/K of entropy"
                             % (t, part_name, value))
            if step % keep_every == 0:
                run.rows.append((t, p_in, stored, p_out, lost, gap))

            # one Runge-Kutta step, states and the three energy counters together
            k1 = [rates[name] for name in names] + [p_in, p_out, lost]
            k2 = slope(t + 0.5 * h, [a + 0.5 * h * b for a, b in zip(y, k1)], run)
            k3 = slope(t + 0.5 * h, [a + 0.5 * h * b for a, b in zip(y, k2)], run)
            k4 = slope(t + h, [a + h * b for a, b in zip(y, k3)], run)
            y_new = [a + h * (b + 2.0 * c + 2.0 * d + e) / 6.0
                     for a, b, c, d, e in zip(y, k1, k2, k3, k4)]
            if not all(isfinite(v) for v in y_new):
                run.note("ledger_faults", "t = %.6g: the step gave a value that "
                         "is not a finite number; run stopped" % t)
                break
            for name, guard in guards.items():
                i = names.index(name)
                before = len(guard.faults)
                y_new[i] = guard.accept(y_new[i], t + h)
                for text in guard.faults[before:]:
                    run.note("one_way_faults", text)

            x_new = dict(zip(names, y_new[:n]))
            held_new = [part.energy(x_new) for part in self.parts]
            d_stored = sum(b - a for a, b in zip(held, held_new))
            d_in, d_out, d_lost = (y_new[n] - y[n], y_new[n + 1] - y[n + 1],
                                   y_new[n + 2] - y[n + 2])
            gap_e = d_in - d_stored - d_out - d_lost
            # size of what moved in this step: flows across the edge, change
            # in each store, and heat made inside
            moved = (abs(d_in) + abs(d_out) + abs(d_lost)
                     + sum(abs(b - a) for a, b in zip(held, held_new))
                     + self.ambient_K * h * sum(abs(v) for _, v in made))
            peak_step = max(peak_step, moved)
            floor = max(moved, 1e-3 * peak_step)
            share_e = abs(gap_e) / floor if floor > 0.0 else 0.0
            run.worst_energy_gap = max(run.worst_energy_gap, share_e)
            if share_e > step_tol and share <= tol:
                run.note("step_faults",
                         "t = %.6g: over the step, energy in %.6g J, stored %.6g, "
                         "out %.6g, lost %.6g, gap %.3g J: the step is too coarse"
                         % (t, d_in, d_stored, d_out, d_lost, gap_e))

            y, x, held = y_new, x_new, held_new
            t = t_end if step == steps - 1 else t + h
            if (step + 1) % keep_every == 0 or step == steps - 1:
                run.t.append(t)
                run.x.append(x)

        run.end_time = t
        run.end_time_ok = t == t_end
        for text in self.store_faults(x):
            run.note("store_faults", text)
        run.energy_in, run.energy_out, run.energy_lost = y[n], y[n + 1], y[n + 2]
        run.energy_stored = sum(held) - e_start
        return run
