"""
Tests for bond-graph extensions addressing the 2026-12-30 fabrication gaps:
  1. Chemical medium (power-conjugate mu * n_dot = W)
  2. True thermal-entropy bond (power-conjugate T * S_dot = W, S_gen_dot >= 0)
  3. One-way irreversible damage bond (G * A_dot >= 0, non-healing)
  4. Degrading store (stiffness weakens as damage omega grows)
  5. State-equation extraction and RK4 time-stepping pass with energy/entropy checks
  6. Opt-in temperature.py helpers addressing TMP-1, TMP-2, TMP-3, TMP-4

Authoring agent: Perplexity (Repository Manager Teammate)
Model: Gemini 4 Neon (self-report)
License: CC0 (co-authored). Stdlib only.
"""
import math
import unittest

from fabrication.substrate_ir import (
    BondPort,
    DOMAIN_PAIRS,
    Element,
    GEOMETRY_TO_PARAMETER,
    SubstrateIR,
)
from fabrication.passes.causality import assign_causality
from fabrication.passes.state_equations import (
    StateSystem,
    StateVariable,
    build_coupled_damage_loop,
    extract_state_equations,
    step_time,
)
from fabrication import temperature as T


def _power_pulse_system(internode=False):
    """No stored energy, with a claimed power pulse at chosen times.

    resolved: +1 J in step one and -1 J in step two. The final total
    cancels, but each step's ledger must not.
    internode: 1 J in truth, but zero at every RK4 sample (start, middle,
    end), so the sampler is blind to it.
    """
    h = 0.01
    variable = StateVariable("x", 0, "test", "dummy", "1")

    def rhs(t, state, inputs):
        phase = (t % h) / h
        if internode:
            at_node = min(abs(phase), abs(phase - 0.5), abs(phase - 1.0)) < 1e-12
            power = 0.0 if at_node else ((40.0 / (3.0 * h)) * phase ** 2
                                         * (phase - 0.5) ** 2 * (1.0 - phase) ** 2)
        else:
            index = int(t // h)
            sign = 1.0 if index == 0 else (-1.0 if index == 1 else 0.0)
            power = sign * (1.5 / h) * math.sin(math.pi * phase)
        return ({"x": 0.0},
                {"power_in": power, "power_dissipated": 0.0,
                 "entropy_gen_rate": 0.0})

    return StateSystem(
        state_vars=[variable],
        equations_text=["dx/dt = 0; power pulse is test input"],
        power_balance_text="test pulse only",
        rhs=rhs,
        energy_fn=lambda state: 0.0,
    )


class TestNewDomainsAndCatalog(unittest.TestCase):

    def test_power_conjugate_metadata(self):
        self.assertFalse(DOMAIN_PAIRS["thermal"]["is_power_conjugate"])
        self.assertTrue(DOMAIN_PAIRS["thermal_entropy"]["is_power_conjugate"])
        self.assertTrue(DOMAIN_PAIRS["chemical"]["is_power_conjugate"])
        self.assertTrue(DOMAIN_PAIRS["damage"]["is_power_conjugate"])
        self.assertTrue(DOMAIN_PAIRS["damage"]["is_one_way"])

    def test_geometry_to_parameter_new_media(self):
        # Chemical molar capacitance C_chem = n_ref / (R * T)
        c_chem = GEOMETRY_TO_PARAMETER[("chemical", "store_effort")](
            {"moles_ref": 1.0, "temp_K": 300.0}
        )
        self.assertAlmostEqual(c_chem, 1.0 / (8.314462618 * 300.0), places=10)

        # Thermal entropy capacitance C_S = rho * cp * V / T_ref
        c_s = GEOMETRY_TO_PARAMETER[("thermal_entropy", "store_effort")](
            {"density": 1000.0, "cp": 4184.0, "volume": 0.001, "temp_K": 300.0}
        )
        self.assertAlmostEqual(c_s, 4184.0 / 300.0, places=8)

        # Damage resistance G_c / A_dot_ref
        r_dmg = GEOMETRY_TO_PARAMETER[("damage", "dissipate_damage")](
            {"G_c": 1000.0, "area_rate_ref": 1e-4}
        )
        self.assertAlmostEqual(r_dmg, 1e7, places=4)


class TestStateEquationsAndTimeStepping(unittest.TestCase):

    def test_linear_rlc_energy_balance_and_entropy(self):
        ir = SubstrateIR(domain="mechanical")
        ir.add_junction("j1", "1", "mechanical")
        els = [
            Element("source_effort", {}, {"value": 5.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("store_flow", {}, {"I": 1.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("store_effort", {}, {"C": 0.05}, BondPort("mechanical", "v", "F", "j1")),
            Element("dissipate_entropy", {}, {"R": 2.0}, BondPort("mechanical", "v", "F", "j1")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j1")

        sys = extract_state_equations(ir, bath_temp_K=300.0)
        self.assertEqual(len(sys.state_vars), 2)
        self.assertTrue(sys.equations_text)

        trace = step_time(sys, {"p_1": 0.0, "q_2": 0.0}, t_end=3.0, dt=0.005)
        self.assertFalse(trace.failed)
        self.assertLess(trace.energy_balance_residual, 1e-4)
        self.assertGreater(trace.entropy_gen_total, 0.0)
        self.assertTrue(all(s >= -1e-12 for s in trace.entropy_gen_rate))

    def test_chemical_zero_junction_relaxation(self):
        # 0-junction: chemical species store discharging through a reaction resistance
        ir = SubstrateIR(domain="chemical")
        ir.add_junction("j0", "0", "chemical")
        els = [
            Element("store_effort", {}, {"C": 0.5}, BondPort("chemical", "n_dot", "mu", "j0")),
            Element("dissipate", {}, {"R": 4.0}, BondPort("chemical", "n_dot", "mu", "j0")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j0")

        sys = extract_state_equations(ir, bath_temp_K=298.15)
        # tau = R * C = 2.0 s
        trace = step_time(sys, {"q_0": 2.0}, t_end=2.0, dt=0.01)
        expected = 2.0 * math.exp(-1.0)
        self.assertAlmostEqual(trace.states[-1]["q_0"], expected, places=4)
        self.assertLess(trace.energy_balance_residual, 1e-4)
        self.assertGreater(trace.entropy_gen_total, 0.0)

    def test_thermal_entropy_power_conjugate_relaxation(self):
        # 0-junction: entropy capacitor C_S discharging through entropy resistor R_S
        ir = SubstrateIR(domain="thermal_entropy")
        ir.add_junction("j0", "0", "thermal_entropy")
        els = [
            Element("store_effort", {}, {"C": 10.0}, BondPort("thermal_entropy", "S_dot", "T", "j0")),
            Element("dissipate_entropy", {}, {"R": 0.2}, BondPort("thermal_entropy", "S_dot", "T", "j0")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j0")

        sys = extract_state_equations(ir, bath_temp_K=300.0)
        trace = step_time(sys, {"q_0": 3000.0}, t_end=2.0, dt=0.01)
        # tau = R * C = 2.0 s
        self.assertAlmostEqual(trace.states[-1]["q_0"], 3000.0 * math.exp(-1.0), places=2)
        self.assertLess(trace.energy_balance_residual, 1e-2)
        self.assertGreater(trace.entropy_gen_total, 0.0)

    def test_coupled_damage_loop_accelerates_and_fails(self):
        ir = build_coupled_damage_loop(
            force_N=12.0,
            mass_kg=0.5,
            k0_N_m=60.0,
            damping_N_s_m=6.0,
            damage_rate_const=0.25,
            damage_m=1.5,
            damage_q=1.5,
            omega_fail=0.90,
        )
        assign_causality(ir)
        sys = extract_state_equations(ir, bath_temp_K=300.0)
        trace = step_time(sys, {"p_1": 0.0, "q_2": 0.0, "omega_2": 0.0}, t_end=15.0, dt=0.005)

        # Must be strictly one-way (non-decreasing omega) and hit failure cleanly
        omegas = [s["omega_2"] for s in trace.states]
        for a, b in zip(omegas, omegas[1:]):
            self.assertGreaterEqual(b, a - 1e-12)
        self.assertTrue(trace.failed)
        self.assertIsNotNone(trace.failure_time)
        self.assertIn("degrading store failure", trace.failure_reason)
        self.assertTrue(trace.energy_balance_ok)
        self.assertGreater(trace.entropy_gen_total, 0.0)
        self.assertLess(trace.energy_balance_residual, 1e-2)

    def test_b1_constant_flow_source_power_counted(self):
        # B1: Constant-flow source (2) + spring (C 0.05) + damper (R 2)
        ir = SubstrateIR(domain="mechanical")
        ir.add_junction("j1", "1", "mechanical")
        els = [
            Element("source_flow", {}, {"value": 2.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("store_effort", {}, {"C": 0.05}, BondPort("mechanical", "v", "F", "j1")),
            Element("dissipate", {}, {"R": 2.0}, BondPort("mechanical", "v", "F", "j1")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j1")
        sys = extract_state_equations(ir, bath_temp_K=300.0)
        trace = step_time(sys, {"q_1": 0.0}, t_end=1.0, dt=1e-3)
        self.assertAlmostEqual(trace.energies_stored[-1], 40.0, places=3)
        self.assertTrue(trace.energy_balance_ok)
        self.assertLess(trace.energy_balance_residual, 1e-6)
        self.assertFalse(trace.failed)

    def test_b2_damage_bond_slows_coasting_mass_and_conserves_energy(self):
        # B2: Coasting mass (I=1, p0=0.5, E0=0.125 J) + damage bond (R_dmg=1000)
        ir = SubstrateIR(domain="mechanical-damage")
        ir.add_junction("j1", "1", "mechanical")
        els = [
            Element("store_flow", {}, {"I": 1.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("dissipate_damage", {}, {"R_dmg": 1000.0, "G_c": 0.0}, BondPort("damage", "A_dot", "G", "j1")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j1")
        sys = extract_state_equations(ir, bath_temp_K=300.0)
        # tau = I / R_dmg = 1e-3 s; use dt = 1e-4 s for accurate RK4 decay
        trace = step_time(sys, {"p_0": 0.5, "omega_1": 0.0}, t_end=0.02, dt=1e-4)
        self.assertLess(abs(trace.states[-1]["p_0"]), 1e-6)
        self.assertTrue(trace.energy_balance_ok)
        self.assertLess(trace.energy_balance_residual, 1e-5)

    def test_b3_damage_bond_depends_on_R_dmg_and_respects_G_c_threshold(self):
        # B3: Same coasting mass with R_dmg=1 vs R_dmg=1000 and threshold G_c=1.0
        def run_case(r_dmg, g_c, dt):
            ir = SubstrateIR(domain="mechanical-damage")
            ir.add_junction("j1", "1", "mechanical")
            els = [
                Element("store_flow", {}, {"I": 1.0}, BondPort("mechanical", "v", "F", "j1")),
                Element("dissipate_damage", {}, {"R_dmg": r_dmg, "G_c": g_c}, BondPort("damage", "A_dot", "G", "j1")),
            ]
            for idx, el in enumerate(els):
                ir.elements.append(el)
                ir.add_bond(idx, "a", "j1")
            sys = extract_state_equations(ir, bath_temp_K=300.0)
            return step_time(sys, {"p_0": 0.5, "omega_1": 0.0}, t_end=1.0, dt=dt)

        # With G_c = 1.0: R_dmg = 1 gives G_drive(0) = 0.5 < G_c -> zero damage;
        # R_dmg = 1000 gives G_drive(0) = 500 > G_c -> positive damage.
        t_low = run_case(1.0, 1.0, 1e-3)
        t_high = run_case(1000.0, 1.0, 1e-4)
        self.assertEqual(t_low.states[-1]["omega_1"], 0.0)
        self.assertGreater(t_high.states[-1]["omega_1"], 0.0)
        # Even at G_c = 0, R_dmg = 1 vs 1000 produce different omega at t = 1 s
        t_low0 = run_case(1.0, 0.0, 1e-3)
        t_high0 = run_case(1000.0, 0.0, 1e-4)
        self.assertNotAlmostEqual(t_low0.states[-1]["omega_1"], t_high0.states[-1]["omega_1"], places=3)

    def test_b4_two_masses_on_one_junction_refused(self):
        # B4: Two store_flow masses on one 1-junction
        ir = SubstrateIR(domain="mechanical")
        ir.add_junction("j1", "1", "mechanical")
        els = [
            Element("source_effort", {}, {"value": 5.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("store_flow", {}, {"I": 1.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("store_flow", {}, {"I": 3.0}, BondPort("mechanical", "v", "F", "j1")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j1")
        with self.assertRaises(ValueError) as ctx:
            extract_state_equations(ir)
        self.assertIn("multiple flow-setting elements", str(ctx.exception))

    def test_b5_zero_junction_conflicting_effort_setters_refused(self):
        # B5: 0-junction with both source_effort and store_effort
        ir = SubstrateIR(domain="electrical")
        ir.add_junction("j0", "0", "electrical")
        els = [
            Element("source_effort", {}, {"value": 5.0}, BondPort("electrical", "I", "V", "j0")),
            Element("store_effort", {}, {"C": 0.05}, BondPort("electrical", "I", "V", "j0")),
            Element("dissipate", {}, {"R": 2.0}, BondPort("electrical", "I", "V", "j0")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j0")
        with self.assertRaises(ValueError) as ctx:
            extract_state_equations(ir)
        self.assertIn("multiple effort-setting elements", str(ctx.exception))

    def test_b6_effort_source_and_spring_without_inertia_or_damper_refused(self):
        # B6: 1-junction with force source + spring, no mass and no damper
        ir = SubstrateIR(domain="mechanical")
        ir.add_junction("j1", "1", "mechanical")
        els = [
            Element("source_effort", {}, {"value": 5.0}, BondPort("mechanical", "v", "F", "j1")),
            Element("store_effort", {}, {"C": 0.05}, BondPort("mechanical", "v", "F", "j1")),
        ]
        for idx, el in enumerate(els):
            ir.elements.append(el)
            ir.add_bond(idx, "a", "j1")
        with self.assertRaises(ValueError) as ctx:
            extract_state_equations(ir)
        self.assertIn("algebraic singularity", str(ctx.exception))

    def test_b7_large_dt_flags_energy_balance_violation(self):
        # B7: build_coupled_damage_loop at dt=1e-2 vs dt=1e-3
        ir = build_coupled_damage_loop()
        sys = extract_state_equations(ir, bath_temp_K=300.0)
        t_coarse = step_time(sys, {"p_1": 0.0, "q_2": 0.0, "omega_2": 0.0}, t_end=30.0, dt=1e-2)
        t_fine = step_time(sys, {"p_1": 0.0, "q_2": 0.0, "omega_2": 0.0}, t_end=30.0, dt=1e-3)
        self.assertFalse(t_coarse.energy_balance_ok)
        self.assertTrue(t_coarse.failed)
        self.assertIn("energy balance residual", t_coarse.failure_reason)
        self.assertTrue(t_fine.energy_balance_ok)
        self.assertLess(t_fine.energy_balance_residual, 1e-4)

    def test_terminal_time_is_not_rounded_to_whole_steps(self):
        for t_end in (0.014, 0.004):
            with self.subTest(t_end=t_end):
                ir = SubstrateIR(domain="mechanical-damage")
                ir.add_junction("j1", "1", "mechanical")
                elements = [
                    Element("store_flow", {}, {"I": 1.0},
                            BondPort("mechanical", "v", "F", "j1")),
                    Element("dissipate_damage", {}, {"R_dmg": 1.0, "G_c": 5.0},
                            BondPort("damage", "A_dot", "G", "j1")),
                ]
                for idx, el in enumerate(elements):
                    ir.elements.append(el)
                    ir.add_bond(idx, "a", "j1")
                system = extract_state_equations(ir, bath_temp_K=300.0)
                trace = step_time(system, {"p_0": 0.5, "omega_1": 0.0},
                                  t_end=t_end, dt=0.01)
                self.assertEqual(trace.times[-1], t_end)
                self.assertEqual(trace.requested_t_end, t_end)
                self.assertTrue(trace.end_time_ok)
                self.assertAlmostEqual(trace.states[-1]["p_0"],
                                       0.5 * math.exp(-t_end), places=12)
                self.assertTrue(trace.energy_balance_ok)
                self.assertFalse(trace.failed)

    def test_per_step_check_catches_opposite_errors_that_cancel_at_end(self):
        trace = step_time(_power_pulse_system(), {"x": 0.0}, t_end=0.02, dt=0.01)
        self.assertEqual(len(trace.step_energy_balance_residuals), 2)
        self.assertTrue(all(r > 0.9 for r in trace.step_energy_balance_residuals))
        self.assertFalse(trace.step_energy_balance_ok)
        self.assertTrue(trace.failed)
        # The two errors cancel in the old final-total test.
        self.assertLess(trace.energy_balance_residual, 1e-9)
        self.assertTrue(trace.energy_balance_ok)
        self.assertTrue(trace.end_time_ok)

    def test_power_pulse_between_rk_nodes_is_a_known_blind_spot(self):
        trace = step_time(_power_pulse_system(internode=True), {"x": 0.0},
                          t_end=0.02, dt=0.01)
        # Integral of the injected pulse is 1 J. It is zero at t = 0,
        # h/2 and h for both steps, so every RK4 sample misses it.
        self.assertLess(abs(trace.energy_in_total), 1e-9)
        self.assertTrue(trace.step_energy_balance_ok)
        self.assertFalse(trace.failed)
        self.assertTrue(trace.end_time_ok)

    def test_plain_damper_and_threshold_state_are_separate_elements(self):
        def run_with(extra):
            ir = SubstrateIR(domain="mechanical-damage")
            ir.add_junction("j1", "1", "mechanical")
            elements = [Element("store_flow", {}, {"I": 1.0},
                                BondPort("mechanical", "v", "F", "j1")), extra]
            for idx, el in enumerate(elements):
                ir.elements.append(el)
                ir.add_bond(idx, "a", "j1")
            system = extract_state_equations(ir, bath_temp_K=300.0)
            initial = {"p_0": 0.5}
            for name in [v.name for v in system.state_vars]:
                if name != "p_0":
                    initial[name] = 0.0
            return step_time(system, initial, t_end=0.1, dt=0.001)

        drag = run_with(Element("dissipate", {}, {"R": 2.0},
                                BondPort("mechanical", "v", "F", "j1")))
        below = run_with(Element("dissipate_damage", {}, {"R_dmg": 1e-9, "G_c": 1e9},
                                 BondPort("damage", "A_dot", "G", "j1")))
        self.assertLess(drag.states[-1]["p_0"], 0.5)
        self.assertTrue(drag.energy_balance_ok)
        self.assertFalse(drag.failed)
        self.assertLess(below.states[-1]["p_0"], 0.5)
        self.assertEqual(below.states[-1]["omega_1"], 0.0)
        self.assertTrue(below.energy_balance_ok)
        self.assertFalse(below.failed)


class TestTemperatureStrictHelpers(unittest.TestCase):

    def test_tmp1_k_correct_modulus_direction_and_magnitude(self):
        # At +40 C above ref, steel softens (dE/E = -2.4e-4/C), so k_measured is LOWER
        # than k_ref, meaning k_ref = k_correct_modulus(k_measured) > k_measured.
        # And for normalize_measurement_strict on a cold shop (-40 C, stiffer steel),
        # normalized resonance at 20 C must be LOWER than measured cold frequency.
        cold = T.normalize_measurement_strict(200.0, "mechanical", "resonance_freq_Hz", -40.0)
        self.assertLess(cold["normalized"], 200.0)
        # Expected shift for dT = -60 C: ~ 0.5 * (-2.4e-4 + 12e-6) * (-60) = +0.684% stiffer cold
        # so normalized at 20 C is ~0.68% lower (~198.64 Hz).
        self.assertAlmostEqual(cold["normalized"], 200.0 * math.sqrt(1.0 / ((1 - 2.4e-4 * -60) * (1 + 12e-6 * -60))), places=4)

    def test_tmp2_unified_ref_temp_no_electrical_bias(self):
        # Reading at 20 C (copper TCR ref) needs zero correction under strict helper
        got = T.normalize_measurement_strict(10.0, "electrical", "R_value", 20.0)
        self.assertEqual(got["ref_temp_c"], 20.0)
        self.assertAlmostEqual(got["correction_factor"], 1.0, places=6)

    def test_tmp4_mu_water_strict_refuses_ice_and_matches_table(self):
        with self.assertRaises(ValueError):
            T.mu_water_strict(-1.0)
        with self.assertRaises(ValueError):
            T.mu_water_strict(105.0)
        # Tabulated liquid water viscosities (Pa*s): 0 C ~ 1.79e-3, 20 C ~ 1.002e-3, 100 C ~ 2.82e-4
        self.assertLess(abs(T.mu_water_strict(0.0) / 1.79e-3 - 1.0), 0.025)
        self.assertLess(abs(T.mu_water_strict(20.0) / 1.002e-3 - 1.0), 0.015)
        self.assertLess(abs(T.mu_water_strict(100.0) / 2.82e-4 - 1.0), 0.025)


if __name__ == "__main__":
    unittest.main()
