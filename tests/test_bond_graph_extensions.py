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
    build_coupled_damage_loop,
    extract_state_equations,
    step_time,
)
from fabrication import temperature as T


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
        self.assertGreater(trace.entropy_gen_total, 0.0)
        self.assertLess(trace.energy_balance_residual, 1e-2)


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
