"""
pairs.py  (fabrication/power_bonds_2026_12_30/)

Part a. Bond pairs whose product is a watt in every medium.

A bond carries two variables. When their product is power, a coupler
between two media can be checked by one rule: watts in = watts out
(plus what is stored, plus what is turned to heat). The table at the
top of fabrication/substrate_ir.py lists seven pairs. Read with the
units below, three of them multiply to watts and four do not:

    electrical  current x voltage                  W
    mechanical  force x velocity                   W
    acoustic    volume flow x pressure             W
    fluidic     mass flow x pressure               W kg/m^3
    optical     photon flux x field amplitude      V/(m s)
    magnetic    flux x MMF                         J   (energy, not power)
    thermal     heat flow x temperature difference W K

The old pairs are KEPT here beside the new ones, with the conversion.
They remain the right tool for ratios inside one medium: an impedance
ratio, a flux split, a steady temperature rise. `ratio_examples()`
shows three cases where old and new give the same ratio.

Units of the old names are this file's reading of them; the old table
states symbols, not units.

License: CC0. Stdlib only.
"""
from dataclasses import dataclass
from math import exp

from .units import (
    AMP, JOULE, KELVIN, KG, M, MOL, NEWTON, ONE, PASCAL, S, VOLT, WATT, WEBER,
    is_watt, show,
)

PLANCK = 6.62607015e-34          # J s, exact by definition (SI 2019)
LIGHT_SPEED = 299792458.0        # m/s, exact by definition
VACUUM_PERMITTIVITY = 8.8541878128e-12   # F/m


@dataclass(frozen=True)
class Pair:
    """One bond pair. `effort` is the across variable, `flow` the through one."""
    medium: str
    effort: str
    effort_unit: object
    flow: str
    flow_unit: object
    note: str = ""

    def product_unit(self):
        return self.effort_unit * self.flow_unit

    def is_power(self):
        return is_watt(self.product_unit())


# -----------------------------------------------------------------
# The seven pairs as listed in fabrication/substrate_ir.py (main at
# 683d57e). Flow and effort are copied as that table labels them.
# -----------------------------------------------------------------
OLD_PAIRS = {
    "electrical": Pair("electrical", "voltage", VOLT, "current", AMP),
    "mechanical": Pair("mechanical", "velocity", M / S, "force", NEWTON,
                       "labels as in the old table; see README, finding 2"),
    "acoustic": Pair("acoustic", "pressure", PASCAL, "volume flow", M ** 3 / S),
    "fluidic": Pair("fluidic", "pressure", PASCAL, "mass flow", KG / S),
    "optical": Pair("optical", "field amplitude", VOLT / M, "photon flux", ONE / S),
    "magnetic": Pair("magnetic", "MMF", AMP, "flux", WEBER),
    "thermal": Pair("thermal", "temperature difference", KELVIN, "heat flow", WATT),
}

# -----------------------------------------------------------------
# Pairs whose product is a watt. The first three are unchanged in
# product; mechanical is relabelled to match backends/mechanical.py
# (force is the effort there).
# -----------------------------------------------------------------
POWER_PAIRS = {
    "electrical": Pair("electrical", "voltage", VOLT, "current", AMP,
                       "unchanged"),
    "mechanical": Pair("mechanical", "force", NEWTON, "velocity", M / S,
                       "same product; force as effort, as in backends/mechanical.py"),
    "acoustic": Pair("acoustic", "pressure", PASCAL, "volume flow", M ** 3 / S,
                     "unchanged"),
    "fluidic": Pair("fluidic", "pressure", PASCAL, "volume flow", M ** 3 / S,
                    "volume flow = mass flow / density"),
    "optical": Pair("optical", "photon energy", JOULE, "photon flux", ONE / S,
                    "photon energy = h c / wavelength; one wavelength at a time"),
    "magnetic": Pair("magnetic", "MMF", AMP, "flux rate", WEBER / S,
                     "flux rate = d(flux)/dt; flux itself becomes the stored state"),
    "thermal": Pair("thermal", "temperature", KELVIN, "entropy flow", WATT / KELVIN,
                    "entropy flow = heat flow / temperature at that port"),
    # part d
    "chemical": Pair("chemical", "chemical potential", JOULE / MOL,
                     "molar flow", MOL / S,
                     "a reaction uses affinity (J/mol) x rate of reaction (mol/s)"),
    # part c
    "damage": Pair("damage", "crack driving force", JOULE / M ** 2,
                   "new crack area per second", M ** 2 / S,
                   "one-way: the flow is never negative"),
}

# Same shape as the damage pair, for damage that is not one crack.
# Listed with units only; no part in this folder uses them yet.
DAMAGE_VARIANTS = {
    "spread damage": Pair("damage", "energy released per unit damage", JOULE,
                          "damage rate", ONE / S, "damage is a number from 0 to 1"),
    "wear": Pair("damage", "energy per worn volume", JOULE / M ** 3,
                 "worn volume per second", M ** 3 / S),
}


def check_table(table):
    """Names of the pairs in `table` whose product is not a watt, with the unit found."""
    bad = []
    for name, pair in table.items():
        if not pair.is_power():
            bad.append((name, show(pair.product_unit())))
    return bad


# -----------------------------------------------------------------
# Conversions, old pair -> power pair. Each returns
# {"effort": ..., "flow": ..., "power_W": effort * flow}.
# -----------------------------------------------------------------
def _out(effort, flow):
    return {"effort": effort, "flow": flow, "power_W": effort * flow}


def fluidic_to_power(pressure_Pa, mass_flow_kg_s, density_kg_m3):
    """Volume flow = mass flow / density. Needs the density."""
    if density_kg_m3 <= 0:
        raise ValueError("density must be positive")
    return _out(pressure_Pa, mass_flow_kg_s / density_kg_m3)


def magnetic_to_power(mmf_A, flux_rate_Wb_s):
    """Needs the RATE of flux. One reading of flux x MMF is an energy
    (twice the stored energy for a linear core), and no time enters it."""
    return _out(mmf_A, flux_rate_Wb_s)


def thermal_to_power(heat_flow_W, temperature_K):
    """Entropy flow = heat flow / absolute temperature of that port."""
    if temperature_K <= 0:
        raise ValueError("absolute temperature must be positive")
    return _out(temperature_K, heat_flow_W / temperature_K)


def optical_to_power(photon_flux_per_s, wavelength_m):
    """Photon energy = h c / wavelength. Needs the wavelength."""
    if wavelength_m <= 0:
        raise ValueError("wavelength must be positive")
    return _out(PLANCK * LIGHT_SPEED / wavelength_m, photon_flux_per_s)


def field_amplitude(power_W, beam_area_m2, refractive_index=1.0):
    """Back to the old optical effort. Power is quadratic in the field:
    P = (1/2) c eps0 n E^2 A, so E is not a partner of photon flux in a
    product. Needs beam area and index."""
    return (2.0 * power_W / (LIGHT_SPEED * VACUUM_PERMITTIVITY
                             * refractive_index * beam_area_m2)) ** 0.5


# -----------------------------------------------------------------
# Thermal parts written in the power pair.
# -----------------------------------------------------------------
def conduct(T_hot_K, T_cold_K, R_th_K_per_W):
    """Steady conduction through a thermal resistance.

    All the heat that goes in comes out, so nothing is lost in energy.
    Entropy is MADE: it leaves at the cold side with more than came in.
    """
    q = (T_hot_K - T_cold_K) / R_th_K_per_W
    s_in = q / T_hot_K
    s_out = q / T_cold_K
    return {
        "heat_W": q,
        "entropy_in_W_per_K": s_in,
        "entropy_out_W_per_K": s_out,
        "entropy_made_W_per_K": s_out - s_in,
        "power_in_W": T_hot_K * s_in,
        "power_out_W": T_cold_K * s_out,
    }


def conduction_faults(result, rel=1e-9):
    """What is wrong with a conduction result: energy not carried through,
    or entropy destroyed. An empty list means nothing was found."""
    faults = []
    p_in, p_out = result["power_in_W"], result["power_out_W"]
    if abs(p_in - p_out) > rel * max(abs(p_in), abs(p_out), 1e-300):
        faults.append("power in %.6g W, power out %.6g W" % (p_in, p_out))
    if result["entropy_made_W_per_K"] < 0.0:
        faults.append("entropy made is negative: %.6g W/K"
                      % result["entropy_made_W_per_K"])
    return faults


def lump_temperature(entropy_J_per_K, C_th_J_per_K, T_ref_K):
    """Heat store with entropy as its state. T = dU/dS = T_ref exp(S / C).
    S is counted from the state where T = T_ref."""
    return T_ref_K * exp(entropy_J_per_K / C_th_J_per_K)


def lump_energy(entropy_J_per_K, C_th_J_per_K, T_ref_K):
    """U = C T, counted from absolute zero for a constant heat capacity."""
    return C_th_J_per_K * lump_temperature(entropy_J_per_K, C_th_J_per_K, T_ref_K)


# -----------------------------------------------------------------
# "The old pairs work for ratios."
# -----------------------------------------------------------------
def ratio_examples():
    """Three ratios worked in the old pair and in the power pair.
    Returns [(name, old_value, new_value)]."""
    out = []

    # fluidic: ratio of two pipe resistances carrying the same fluid
    rho = 998.0
    dp1, mdot1 = 2000.0, 0.010
    dp2, mdot2 = 500.0, 0.020
    old = (dp1 / mdot1) / (dp2 / mdot2)
    new = (dp1 / (mdot1 / rho)) / (dp2 / (mdot2 / rho))
    out.append(("fluidic resistance ratio", old, new))

    # magnetic: share of flux taken by one of two parallel reluctances.
    # A common MMF across both; the split is the same for flux and flux rate.
    r1, r2 = 2.0e6, 6.0e6
    old = (1.0 / r1) / (1.0 / r1 + 1.0 / r2)
    w = 2.0 * 3.141592653589793 * 50.0          # flux rate = w * flux, both legs
    new = (w / r1) / (w / r1 + w / r2)
    out.append(("magnetic flux share", old, new))

    # thermal: steady temperature rise of a heated lump above ambient
    q, r_th, t_amb = 3.0, 12.0, 293.15
    old = q * r_th
    t_hot = t_amb + q * r_th
    new = conduct(t_hot, t_amb, r_th)["power_in_W"] * r_th
    out.append(("thermal steady rise, K", old, new))
    return out
