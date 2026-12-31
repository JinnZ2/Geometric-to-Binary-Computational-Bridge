"""
run_checks.py  (fabrication/power_bonds_2026_12_30/)

Runs the checks for parts a to e, in that order, and STOPS at the first
part that fails. Each part has cases with a known answer and cases
broken on purpose that its check has to catch.

    known    passes when the computed value matches the answer written
             beside it, within the stated tolerance
    broken   passes when the check REPORTS the fault. A broken case that
             slips through fails the part

Run from the repository root:

    python -m fabrication.power_bonds_2026_12_30.run_checks

Exit code 0 when every part passes, 1 otherwise. This file is not run
by the repository's CI.

2026-12-31 note by Research Engineer (Amazon Ergo 1.0, self-report): the
sentence above is the 2026-12-30 record. The new draft adds a CI step for
this file, so it is now run; the old sentence is kept beside this note.

License: CC0. Stdlib only.
"""
import sys
from math import cos, exp, log, pi, sin, sqrt

from . import cases
from .chemical import (
    FARADAY, GAS_CONSTANT, Mixture, Reaction, backwards_cases, cell_current,
    cell_voltage, coupler_units_ok,
)
from .damage import (
    SofteningStore, arrest_length, crack_power, double_beam, held_load_ledger,
    held_opening_ledger, stiffening_faults, threshold_law,
)
from .network import HeatLeak, HeatLump, Network, Part, Term
from .one_way import OneWay, grow_only, run_drive
from .pairs import (
    DAMAGE_VARIANTS, OLD_PAIRS, POWER_PAIRS, check_table, conduct,
    conduction_faults, field_amplitude, fluidic_to_power, lump_energy,
    lump_temperature, magnetic_to_power, optical_to_power, ratio_examples,
    thermal_to_power,
)


def close(got, want, rel=1e-9, floor=0.0):
    return abs(got - want) <= rel * max(abs(got), abs(want)) + floor


class Tally:
    def __init__(self, letter, title):
        self.letter = letter
        self.count = 0
        self.failed = []
        self.known_n = 0
        self.broken_n = 0
        print("PART %s  %s" % (letter, title))

    def _line(self, kind, text, ok, word, detail):
        self.count += 1
        tag = "%s.%d" % (self.letter, self.count)
        print("  %-6s %-5s %-58s %s%s" % (kind, tag, text, word,
                                           "   " + detail if detail else ""))
        if not ok:
            self.failed.append(tag)

    def known(self, text, ok, detail=""):
        self.known_n += 1
        self._line("known", text, ok, "ok" if ok else "WRONG", detail)

    def broken(self, text, caught, detail=""):
        self.broken_n += 1
        self._line("broken", text, caught, "caught" if caught else "MISSED", detail)

    def done(self):
        if self.failed:
            print("PART %s: FAIL at %s" % (self.letter, ", ".join(self.failed)))
        else:
            print("PART %s: PASS  (%d known, %d broken on purpose and caught)"
                  % (self.letter, self.known_n, self.broken_n))
        print()
        return not self.failed


# -----------------------------------------------------------------
def part_a():
    tl = Tally("a", "pairs whose product is watts in every medium")

    bad = dict(check_table(OLD_PAIRS))
    watts = sorted(set(OLD_PAIRS) - set(bad))
    tl.known("old table: three pairs are watts, four are not",
             watts == ["acoustic", "electrical", "mechanical"]
             and bad == {"fluidic": "W kg/m^3", "optical": "V/(m s)",
                         "magnetic": "J", "thermal": "W K"},
             "not watts: " + ", ".join("%s (%s)" % kv for kv in sorted(bad.items())))
    tl.known("new table: all nine pairs, and the two variants, are watts",
             len(POWER_PAIRS) == 9 and not check_table(POWER_PAIRS)
             and not check_table(DAMAGE_VARIANTS))

    got = fluidic_to_power(1.0e5, 2.0, 1000.0)["power_W"]
    tl.known("fluidic: 2 kg/s of water across 1e5 Pa is 200 W",
             close(got, 200.0), "%.6g W" % got)

    c = conduct(400.0, 300.0, 1.0 / 3.0)
    tl.known("thermal: 300 W from 400 K to 300 K makes 0.25 W/K of entropy",
             close(c["heat_W"], 300.0) and close(c["entropy_in_W_per_K"], 0.75)
             and close(c["entropy_out_W_per_K"], 1.0)
             and close(c["entropy_made_W_per_K"], 0.25)
             and not conduction_faults(c)
             and close(thermal_to_power(300.0, 400.0)["power_W"], 300.0),
             "in 0.75, out 1.00 W/K; power in = power out = 300 W")

    rm, flux_end, ramp, steps = 2.0e6, 1.0e-4, 0.5, 2000
    work = 0.0
    for i in range(steps):
        t = (i + 0.5) * ramp / steps
        flux = flux_end * 0.5 * (1.0 - cos(pi * t / ramp))
        rate = flux_end * 0.5 * pi / ramp * sin(pi * t / ramp)
        work += magnetic_to_power(rm * flux, rate)["power_W"] * ramp / steps
    tl.known("magnetic: MMF x flux rate, summed over time, is Rm flux^2 / 2",
             close(work, 0.5 * rm * flux_end ** 2, 1e-6)
             and close(rm * flux_end * flux_end, 2.0 * work, 1e-6),
             "%.6g J stored; flux x MMF = %.6g J, twice that, with no time in it"
             % (work, rm * flux_end * flux_end))

    energy = optical_to_power(1.0, 632.8e-9)["effort"]
    flux = 1.0e-3 / energy
    tl.known("optical: 1 mW at 632.8 nm is 3.1856e15 photons a second",
             close(flux, 3.1856e15, 1e-4)
             and close(optical_to_power(flux, 632.8e-9)["power_W"], 1.0e-3)
             and close(field_amplitude(1000.0, 1.0), 868.0, 1e-3),
             "%.5g per s; 1000 W/m^2 needs a field of %.4g V/m"
             % (flux, field_amplitude(1000.0, 1.0)))

    ratios = ratio_examples()
    tl.known("ratios: the old pairs and the power pairs agree",
             all(close(old, new, 1e-12) for _, old, new in ratios),
             "; ".join("%s %.6g" % (name, new) for name, _, new in ratios))

    cap = 12.0
    s_end = cap * log(350.0 / 300.0)
    tl.known("heat store on entropy: T = T_ref exp(S / C), U = C T",
             close(lump_temperature(s_end, cap, 300.0), 350.0)
             and close(lump_energy(s_end, cap, 300.0)
                       - lump_energy(0.0, cap, 300.0), cap * 50.0),
             "300 K to 350 K takes in %.6g J" % (cap * 50.0))

    table = dict(POWER_PAIRS, thermal=OLD_PAIRS["thermal"])
    found = check_table(table)
    tl.broken("thermal left as heat flow x temperature difference",
              found == [("thermal", "W K")], "units check: %s" % (found,))
    table = dict(POWER_PAIRS, fluidic=OLD_PAIRS["fluidic"])
    found = check_table(table)
    tl.broken("fluidic left as mass flow x pressure",
              found == [("fluidic", "W kg/m^3")], "units check: %s" % (found,))
    wrong = dict(c)
    wrong["entropy_out_W_per_K"] = c["entropy_in_W_per_K"]
    wrong["entropy_made_W_per_K"] = 0.0
    wrong["power_out_W"] = 300.0 * wrong["entropy_out_W_per_K"]
    found = conduction_faults(wrong)
    tl.broken("conduction that carries entropy through unchanged",
              bool(found), "; ".join(found))
    return tl.done()


# -----------------------------------------------------------------
def part_b():
    tl = Tally("b", "a one-way state: stands still or grows, never shrinks")

    guard, seen = run_drive(sin, 2.0 * pi, 20000)
    tl.known("drive sin(t) over one turn: the state ends at 2",
             close(guard.value, 2.0, 0.0, 1e-6) and guard.fault_count == 0,
             "%.9f" % guard.value)
    tl.known("never lower than the step before; still while the drive is negative",
             all(b >= a for a, b in zip(seen, seen[1:]))
             and seen[-1] == seen[len(seen) // 2 + 10],
             "value at half way %.9f, at the end %.9f"
             % (seen[len(seen) // 2 + 10], seen[-1]))

    guard, seen = run_drive(sin, 2.0 * pi, 20000, law=lambda drive: drive)
    tl.broken("a healing law (no floor at zero) sent to the one-way state",
              guard.fault_count == 10000 and min(seen[10000:]) == max(seen)
              and close(guard.value, 2.0, 0.0, 1e-6),
              "%d faults; state held at %.6f" % (guard.fault_count, guard.value))
    guard = OneWay("depth", 3.0)
    kept = guard.accept(2.5)
    tl.broken("a stepper handing back a lower value",
              guard.fault_count == 1 and kept == 3.0, guard.faults[0])
    return tl.done()


# -----------------------------------------------------------------
def part_c():
    tl = Tally("c", "the damage part: driving force x new area a second, one way")
    ei, b, a0 = cases.BEAM_EI, cases.BEAM_WIDTH, cases.CRACK_START
    res, q = cases.RESISTANCE, cases.OPENING
    beam = double_beam(ei)
    law = threshold_law(cases.MOBILITY, res)

    tl.known("driving force x area rate is watts",
             POWER_PAIRS["damage"].is_power()
             and close(crack_power(1050.0, 0.020, 0.003), 0.063),
             "1050 J/m^2 x 0.020 m x 0.003 m/s = 0.063 W")

    force = 250.0
    want = force ** 2 * a0 ** 2 / (b * ei)
    numeric = SofteningStore(beam.compliance)
    tl.known("split beam at held force: G = F^2 a^2 / (b E I)",
             close(beam.driving_force_at_load(force, a0, b), want, 1e-12)
             and close(numeric.driving_force_at_load(force, a0, b), want, 1e-6),
             "%.6g J/m^2, from the store's own slope" % want)
    want = 9.0 * ei * q ** 2 / (4.0 * b * a0 ** 4)
    tl.known("split beam at held opening: G = 9 E I q^2 / (4 b a^4)",
             close(beam.driving_force(q, a0, b), want, 1e-12), "%.6g J/m^2" % want)

    stop = arrest_length(beam, q, b, res, a0, 1.0)
    tl.known("held opening: the crack stops where G falls to the resistance",
             close(stop, cases.beam_arrest_length(), 1e-9),
             "%.6f m, closed form %.6f m" % (stop, cases.beam_arrest_length()))
    edge = cases.beam_threshold_opening()
    below = law(beam.driving_force(0.999 * edge, a0, b))
    above = law(beam.driving_force(1.001 * edge, a0, b))
    tl.known("below the threshold opening the crack stands still",
             below == 0.0 and above > 0.0
             and arrest_length(beam, 0.999 * edge, b, res, a0, 1.0) is None,
             "threshold %.6g m; rate just below 0, just above %.3g m/s"
             % (edge, above))

    led = held_opening_ledger(beam, q, b, a0, stop)
    tl.known("held opening: energy out of the store = energy through the crack",
             close(led["store_drop_J"], led["crack_J"], 1e-9),
             "%.9f J and %.9f J" % (led["store_drop_J"], led["crack_J"]))
    led = held_load_ledger(beam, force, b, a0, 0.060)
    tl.known("held force: work in = stored + crack, half and half",
             abs(led["gap_J"]) < 1e-9 * led["work_in_J"]
             and close(led["stored_J"], led["crack_J"], 1e-9),
             "in %.6f J = stored %.6f + crack %.6f"
             % (led["work_in_J"], led["stored_J"], led["crack_J"]))
    k1, k2 = 1.0 / beam.compliance(a0), 1.0 / beam.compliance(2.0 * a0)
    tl.known("the store softens: stiffness falls as the crack grows",
             not stiffening_faults(beam, a0, 3.0 * a0) and close(k2, k1 / 8.0),
             "crack twice as long, stiffness one eighth")

    def g_half_missing(a):
        return force ** 2 * beam.slope(a) / b
    led = held_load_ledger(beam, force, b, a0, 0.060, g=g_half_missing)
    tl.broken("G written by hand with the one-half left out",
              abs(led["gap_J"]) > 1e-6 * led["work_in_J"],
              "work in %.4f J, stored + crack %.4f J"
              % (led["work_in_J"], led["stored_J"] + led["crack_J"]))
    stiff = cases.stiffening_store()
    found = stiffening_faults(stiff, a0, 3.0 * a0)
    tl.broken("a store that stiffens as the crack grows",
              len(found) > 0 and stiff.driving_force(q, a0, b) < 0.0,
              "G = %.4g J/m^2, below zero" % stiff.driving_force(q, a0, b))
    guard = OneWay("a", a0)
    raw = cases.MOBILITY * (beam.driving_force(0.5 * edge, a0, b) - res)
    admitted = guard.admit(raw, "a law with no floor")
    tl.broken("a growth law with no floor, below the threshold",
              raw < 0.0 and admitted == 0.0 and guard.fault_count == 1
              and grow_only(raw) == 0.0, guard.faults[0])
    return tl.done()


# -----------------------------------------------------------------
def part_d():
    tl = Tally("d", "the chemical medium")
    mix = Mixture(cases.species()[:2])
    rx = Reaction(mix, 0, 1, 1600.0, 20e3)
    T = 298.15

    pair = POWER_PAIRS["chemical"]
    tl.known("chemical potential x molar flow is watts; so is affinity x rate",
             pair.is_power() and coupler_units_ok(),
             "the electrode coupler turns J/mol into V and mol/s into A")

    want = exp(2018.5 / (GAS_CONSTANT * T))
    k = rx.equilibrium_constant(T)
    tl.known("K = exp(-(standard Gibbs change) / (R T)), and kf / kr = K",
             close(k, want, 1e-12) and close(rx.forward(T) / rx.reverse(T), k, 1e-12),
             "K = %.6f at 298.15 K" % k)
    n = [1.0 / (1.0 + k), k / (1.0 + k)]
    tl.known("at n_B / n_A = K the affinity and the rate are both zero",
             abs(rx.affinity_at(T, n)) < 1e-9 and abs(rx.rate(T, n)) < 1e-12,
             "affinity %.2e J/mol, rate %.2e mol/s"
             % (rx.affinity_at(T, n), rx.rate(T, n)))
    temps = [250.0 + 25.0 * i for i in range(9)]
    ratios = [10.0 ** (i / 4.0) for i in range(-12, 13)]
    tl.known("affinity x rate is never negative",
             not backwards_cases(rx, temps, ratios),
             "%d cases, 250 K to 450 K, n_B / n_A from 0.001 to 1000"
             % (len(temps) * len(ratios)))

    n = [0.4, 0.6]
    S = mix.entropy_at(310.0, n)
    h = 1e-6
    slopes = [(mix.enthalpy(S, [n[0] + h, n[1]]) - mix.enthalpy(S, [n[0] - h, n[1]]))
              / (2.0 * h),
              (mix.enthalpy(S, [n[0], n[1] + h]) - mix.enthalpy(S, [n[0], n[1] - h]))
              / (2.0 * h)]
    t_slope = (mix.enthalpy(S + 1e-4, n) - mix.enthalpy(S - 1e-4, n)) / 2e-4
    mu = mix.potentials(S, n)
    tl.known("T and each mu are the slopes of the one energy function H(S, n)",
             close(mu[0], slopes[0], 1e-7) and close(mu[1], slopes[1], 1e-7)
             and close(t_slope, 310.0, 1e-7)
             and close(rx.affinity(S, n), rx.affinity_at(310.0, n), 1e-9),
             "mu_A %.3f, mu_B %.3f J/mol at 310 K" % (mu[0], mu[1]))

    volts = cell_voltage(237.13e3, 2)
    amps = cell_current(1.0e-3, 2)
    tl.known("hydrogen and oxygen to liquid water: 237.13 kJ/mol over 2 electrons",
             close(volts, 1.229, 0.0, 1e-3) and close(volts * amps, 237.13, 1e-12)
             and close(amps, 2.0e-3 * FARADAY),
             "%.4f V; volts x amperes = affinity x rate = %.2f W"
             % (volts, volts * amps))

    loose = Reaction(mix, 0, 1, 1600.0, 20e3, reverse_rate=0.05)
    found = backwards_cases(loose, temps, ratios)
    tl.broken("reverse rate set by hand, not from K",
              len(found) > 0,
              "%d of %d cases run against their own driving force"
              % (len(found), len(temps) * len(ratios)))
    flat = cases.NoMixingTerm(cases.species()[:2])
    mu = flat.potentials(S, n)
    tl.broken("chemical potential with the mixing term left out",
              not close(mu[0], slopes[0], 1e-7) or not close(mu[1], slopes[1], 1e-7),
              "stated mu_A %.1f, slope of H %.1f J/mol" % (mu[0], slopes[0]))
    return tl.done()


# -----------------------------------------------------------------
class EndpointPulse(Part):
    """A claimed power input with no stored-energy rate.

    cancel: +1 J in the first step and -1 J in the second, so the final
    total cancels but the per-step ledger must not.
    internode: 1 J in truth, zero at every RK4 sample (start, middle,
    end), so the sampler is blind to it.
    """

    name = "endpoint test pulse"

    def __init__(self, mode, period=0.01):
        self.mode = mode
        self.period = period

    def evaluate(self, t, x, net):
        term = Term()
        h = self.period
        phase = (t % h) / h
        if self.mode == "cancel":
            index = int(t // h)
            sign = 1.0 if index == 0 else (-1.0 if index == 1 else 0.0)
            term.power_in = sign * (1.5 / h) * sin(pi * phase)
        else:
            at_node = min(abs(phase), abs(phase - 0.5), abs(phase - 1.0)) < 1e-12
            term.power_in = 0.0 if at_node else (
                (40.0 / (3.0 * h)) * phase ** 2
                * (phase - 0.5) ** 2 * (1.0 - phase) ** 2)
        return term


def part_e():
    tl = Tally("e", "a step in time, with the ledger at every step")

    net = cases.crack_and_heat()
    lines = net.equations()
    print("  the network run in e.5, written out:")
    for line in lines:
        print("      " + line)
    tl.known("dx/dt is written out: one line a state, the one-way state marked",
             sum(line.startswith("d(") for line in lines) == 3
             and sum("one way" in line for line in lines) == 1
             and not net.bond_faults())

    errors = []
    for dt in (0.01, 0.005):
        run = cases.mass_spring().run(1.0, dt)
        errors.append(abs(run.x[-1]["q"] - cases.mass_spring_exact(1.0)))
    tl.known("mass on a spring: closed form, and the error falls 16 times a halving",
             errors[0] < 1e-7 and 12.0 < errors[0] / errors[1] < 20.0 and run.clean(),
             "error %.2e m then %.2e m, ratio %.1f"
             % (errors[0], errors[1], errors[0] / errors[1]))

    run = cases.coil().run(0.010, 1.0e-5)
    flux = run.x[-1]["flux"]
    tl.known("coil on a core: flux follows the closed form; the core stores",
             close(flux, cases.coil_exact(0.010), 1e-8)
             and close(run.energy_stored, 0.5 * cases.COIL["reluctance"] * flux ** 2)
             and close(run.energy_in, run.energy_stored + run.energy_lost, 1e-9)
             and run.clean(),
             "in %.6f J = stored %.6f + lost %.6f"
             % (run.energy_in, run.energy_stored, run.energy_lost))

    run = cases.held_crack().run(60.0, 0.01)
    track = [x["a"] for x in run.x]
    beam = double_beam(cases.BEAM_EI)
    drop = (beam.energy(cases.OPENING, cases.CRACK_START)
            - beam.energy(cases.OPENING, track[-1]))
    tl.known("crack at held opening: grows, slows, stops at the closed-form length",
             close(track[-1], cases.beam_arrest_length(), 1e-6)
             and all(b >= a for a, b in zip(track, track[1:]))
             and close(run.energy_lost, drop, 1e-8) and run.clean(),
             "%.6f m; lost %.6f J = what the store let go"
             % (track[-1], run.energy_lost))
    run = cases.held_crack(0.9 * cases.beam_threshold_opening()).run(5.0, 0.01)
    tl.known("crack below its threshold: stands still",
             all(x["a"] == cases.CRACK_START for x in run.x)
             and run.energy_lost == 0.0 and run.clean())

    clean = cases.crack_and_heat().run(6.0, 5.0e-4, keep_every=1000)
    track = [x["a"] for x in clean.x]
    tl.known("push, hold, let go: in = stored + out + lost at every step",
             clean.clean() and clean.worst_power_gap < 1e-9
             and close(clean.energy_in, clean.energy_stored + clean.energy_out
                       + clean.energy_lost, 1e-9),
             clean.summary()[0])
    tl.known("same run: crack grows under load, stands still after, never falls",
             track[-1] > track[0] and track[-1] == track[-3]
             and all(b >= a for a, b in zip(track, track[1:]))
             and clean.least_entropy_made >= 0.0,
             "%.5f m to %.5f m; no part made negative entropy"
             % (track[0], track[-1]))

    net, tank, rx = cases.reactor(solvent_mol=1.0e4)
    run = net.run(20.0, 0.002, keep_every=50)
    T = tank.temperature(run.x[-1])
    k = rx.equilibrium_constant(T)
    rate = cases.decay_rate(run, "nA", 1.0 / (1.0 + k))
    tl.known("reaction in a large bath: relaxes at kf + kr, ends at n_B / n_A = K",
             close(rate, rx.forward(T) + rx.reverse(T), 1e-4)
             and close(run.x[-1]["nB"] / run.x[-1]["nA"], k, 1e-5) and run.clean(),
             "rate %.5f per s, kf + kr %.5f; ratio %.5f, K %.5f"
             % (rate, rx.forward(T) + rx.reverse(T),
                run.x[-1]["nB"] / run.x[-1]["nA"], k))
    net, tank, rx = cases.reactor()
    run = net.run(40.0, 0.002, keep_every=50)
    T = tank.temperature(run.x[-1])
    rise = 5000.0 * (run.x[-1]["nB"] - 0.05) / 80.0
    tl.known("reaction sealed and insulated: warms by (heat of reaction) / (heat capacity)",
             close(T - 298.15, rise, 1e-8)
             and close(run.x[-1]["nB"] / run.x[-1]["nA"],
                       rx.equilibrium_constant(T), 1e-9)
             and run.clean() and run.least_entropy_made >= 0.0,
             "%.4f K, not put in by hand" % (T - 298.15))

    run = cases.two_lumps().run(60.0, 0.01)
    net = cases.two_lumps()
    made = run.x[-1]["S1"] + run.x[-1]["S2"]
    t1 = lump_temperature(run.x[-1]["S1"], 10.0, 400.0)
    t2 = lump_temperature(run.x[-1]["S2"], 10.0, 300.0)
    tl.known("two heat stores, 400 K and 300 K: both end at 350 K, entropy made",
             close(t1, 350.0, 1e-6) and close(t2, 350.0, 1e-6)
             and close(made, 10.0 * log(350.0 ** 2 / (400.0 * 300.0)), 1e-6)
             and run.clean(),
             "%.3f K and %.3f K; %.5f J/K made" % (t1, t2, made))

    def count(run, kind):
        return run.fault_counts.get(kind, 0)

    run = cases.crack_and_heat(cases.CrackHalfMissing).run(6.0, 5.0e-4)
    tl.broken("crack part with the one-half left out of G",
              count(run, "ledger_faults") > 0,
              "ledger gap at %d steps; worst %.2f of the power moving"
              % (count(run, "ledger_faults"), run.worst_power_gap))
    net, tank, rx = cases.reactor(reaction_class=cases.ReactionHeatDropped)
    run = net.run(5.0, 0.002)
    tl.broken("reaction whose released power is not put back as heat",
              count(run, "ledger_faults") > 0,
              "ledger gap at %d steps; %.0f J unaccounted"
              % (count(run, "ledger_faults"), abs(run.energy_stored)))
    run = cases.two_lumps(cases.LinkKeepsEntropy).run(20.0, 0.01)
    tl.broken("heat link that carries entropy through unchanged",
              count(run, "ledger_faults") > 0,
              "ledger gap at %d steps; %.1f J vanished"
              % (count(run, "ledger_faults"), abs(run.energy_stored)))
    net, tank, rx = cases.reactor(reverse_rate=0.05)
    run = net.run(40.0, 0.002)
    tl.broken("reverse rate set by hand: energy balances, entropy does not",
              count(run, "second_law_faults") > 0 and count(run, "ledger_faults") == 0,
              "negative entropy at %d steps; the energy ledger alone saw nothing"
              % count(run, "second_law_faults"))
    run = cases.crack_and_heat(extra=cases.Healing).run(6.0, 5.0e-4)
    tl.broken("a healing part attached to the crack length",
              count(run, "one_way_faults") > 0 and run.x[-1]["a"] == clean.x[-1]["a"],
              "refused %d times; crack length unchanged by it"
              % count(run, "one_way_faults"))
    net = cases.crack_and_heat()
    net.add(cases.OldThermalBond())
    found = net.bond_faults()
    tl.broken("a part that still uses heat flow x temperature difference",
              len(found) == 1, found[0] if found else "")
    net = cases.mass_spring()
    net.parts[1].__class__ = cases.SpringWrongEffort
    run = net.run(0.1, 0.01)
    tl.broken("a spring whose stated force is not the slope of its energy",
              count(run, "store_faults") > 0,
              run.store_faults[0] if run.store_faults else "")
    net, tank, rx = cases.reactor(n_a=0.999, n_b=0.001)
    run = net.run(1.0, 0.01)
    tl.broken("a step too coarse for a fast start",
              count(run, "step_faults") > 0 and count(run, "ledger_faults") == 0,
              run.step_faults[0] if run.step_faults else "")

    # The requested endpoint is part of the answer. Both a short final
    # step and a request shorter than dt must reach t_end, not round it.
    for requested in (0.014, 0.004):
        net = Network(ambient_K=300.0)
        net.state("S", 0.0, "J/K")
        lump = net.add(HeatLump("S", 1.0, 400.0))
        net.add(HeatLeak(lump, 1.0))
        run = net.run(requested, 0.01)
        want_t = 300.0 + 100.0 * exp(-requested)
        got_t = lump.temperature(run.x[-1])
        tl.known("requested t_end %.3f with dt 0.01 reaches the endpoint"
                 % requested,
                 run.t[-1] == requested and run.requested_t_end == requested
                 and run.end_time == requested and run.end_time_ok
                 and close(got_t, want_t, 1e-12) and run.clean(),
                 "t %.3f s, T %.9f K" % (run.end_time, got_t))

    net = Network()
    net.add(EndpointPulse("cancel"))
    run = net.run(0.02, 0.01)
    tl.broken("+1 J then -1 J: final total cancels, each step caught",
              count(run, "step_faults") == 2
              and count(run, "ledger_faults") == 0
              and close(run.energy_in, 0.0, 0.0, 1e-12)
              and close(run.energy_stored, 0.0, 0.0, 1e-12)
              and run.end_time_ok,
              "step faults %d; final in %.3g J, stored %.3g J"
              % (count(run, "step_faults"), run.energy_in, run.energy_stored))

    net = Network()
    net.add(EndpointPulse("internode"))
    run = net.run(0.02, 0.01)
    tl.known("a 1 J pulse between RK nodes gets through the sampler",
             run.clean() and close(run.energy_in, 0.0, 0.0, 1e-12)
             and count(run, "step_faults") == 0 and run.end_time_ok,
             "true input 1 J; sampled input %.3g J: a known blind spot"
             % run.energy_in)

    net = cases.mass_spring()
    run = net.run(0.2, 0.005)
    tl.known("plain damping loses energy without adding a crack state",
             "a" not in net.start and run.energy_lost > 0.0 and run.clean(),
             "lost %.6g J; states %s" % (run.energy_lost, ", ".join(net.names)))

    net = cases.held_crack()
    crack = net.parts[1]
    x = net.start
    g = crack.driving_force(x)
    rate = crack.law(g)
    term = crack.evaluate(0.0, x, net)
    watts = crack_power(g, crack.width, rate)
    tl.known("crack power is G [J/m^2] x width [m] x da/dt [m/s]",
             close(watts, g * crack.width * rate)
             and close(term.lost, watts) and close(term.rates["a"], rate),
             "%.6g J/m^2 x %.3g m x %.6g m/s = %.6g W"
             % (g, crack.width, rate, watts))
    return tl.done()


PARTS = (part_a, part_b, part_c, part_d, part_e)


def main():
    for i, part in enumerate(PARTS):
        if not part():
            rest = len(PARTS) - i - 1
            print("STOPPED. %d later part(s) not run." % rest)
            return 1
    print("ALL FIVE PARTS PASS.")
    print("What this does not show: that any part describes a real material. "
          "Every number in the cases is made up.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
