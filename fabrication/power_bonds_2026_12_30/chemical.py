"""
chemical.py  (fabrication/power_bonds_2026_12_30/)

Part d. The chemical medium.

    matter moving     chemical potential [J/mol]  x  molar flow [mol/s]        = watts
    a reaction        affinity [J/mol]            x  rate of reaction [mol/s]  = watts

The store is an ideal mixture at fixed pressure with constant heat
capacities. Its state is its entropy S and the amounts n_i. Everything
else follows from one energy function, the enthalpy H(S, n):

    temperature           T    = dH/dS
    chemical potential    mu_i = dH/dn_i   (at fixed S)

A reaction A <-> B runs at  r = kf(T) n_A - kr(T) n_B.  Its affinity is
mu_A - mu_B. The power  affinity x r  leaves the chemical side and comes
back as entropy made in the same mixture, affinity x r / T. Energy is
kept; entropy is made. The familiar "heat of reaction" is not put in by
hand: it comes out of H(S, n).

The reverse rate is not a free number. kr = kf / K, with
K = exp(-(standard Gibbs energy change) / (R T)). Only then is
affinity x r never negative.

Ideal mixture, one reaction, first-order rates: a small model. Real
solutions, electrodes, surfaces and transport limits are not here.

License: CC0. Stdlib only.
"""
from math import exp, log

from .units import AMP, JOULE, MOL, S, VOLT

GAS_CONSTANT = 8.314462618       # J/(mol K), exact by definition (SI 2019), rounded
FARADAY = 96485.33212            # C/mol, exact by definition (SI 2019), rounded
FARADAY_UNIT = AMP * S / MOL


class Species:
    """h0 [J/mol] and s0 [J/(mol K)] at the reference temperature, pure;
    cp [J/(mol K)], taken constant."""

    def __init__(self, name, h0, s0, cp):
        self.name = name
        self.h0 = float(h0)
        self.s0 = float(s0)
        self.cp = float(cp)


class Mixture:
    """Ideal mixture at fixed pressure."""

    def __init__(self, species, T_ref=298.15):
        self.species = list(species)
        self.T_ref = float(T_ref)

    def _mixing_entropy(self, n):
        total = sum(n)
        return -GAS_CONSTANT * sum(ni * log(ni / total) for ni in n if ni > 0.0)

    def heat_capacity(self, n):
        return sum(ni * sp.cp for ni, sp in zip(n, self.species))

    def entropy_at(self, T, n):
        """S of the mixture at temperature T: used to set a starting state."""
        base = sum(ni * (sp.s0 + sp.cp * log(T / self.T_ref))
                   for ni, sp in zip(n, self.species))
        return base + self._mixing_entropy(n)

    def temperature(self, S, n):
        base = sum(ni * sp.s0 for ni, sp in zip(n, self.species))
        return self.T_ref * exp((S - base - self._mixing_entropy(n))
                                / self.heat_capacity(n))

    def enthalpy(self, S, n):
        T = self.temperature(S, n)
        return sum(ni * (sp.h0 + sp.cp * (T - self.T_ref))
                   for ni, sp in zip(n, self.species))

    def standard_potential(self, i, T):
        """mu of pure species i at temperature T."""
        sp = self.species[i]
        return (sp.h0 + sp.cp * (T - self.T_ref)
                - T * (sp.s0 + sp.cp * log(T / self.T_ref)))

    def potentials(self, S, n):
        """mu_i = dH/dn_i at fixed S, for every species."""
        T = self.temperature(S, n)
        total = sum(n)
        return [self.standard_potential(i, T) + GAS_CONSTANT * T * log(ni / total)
                if ni > 0.0 else float("-inf")
                for i, ni in enumerate(n)]


class Reaction:
    """A <-> B, one mole for one mole, first order each way.

    kf(T) = prefactor * exp(-barrier / (R T)), in 1/s.
    kr(T) = kf(T) / K(T). Passing `reverse_rate` breaks that tie on
    purpose; it exists for the broken case in the checks.
    """

    def __init__(self, mixture, reactant, product, prefactor, barrier,
                 reverse_rate=None):
        self.mixture = mixture
        self.a = reactant
        self.b = product
        self.prefactor = float(prefactor)
        self.barrier = float(barrier)
        self.reverse_rate = reverse_rate

    def standard_gibbs_change(self, T):
        m = self.mixture
        return m.standard_potential(self.b, T) - m.standard_potential(self.a, T)

    def equilibrium_constant(self, T):
        return exp(-self.standard_gibbs_change(T) / (GAS_CONSTANT * T))

    def forward(self, T):
        return self.prefactor * exp(-self.barrier / (GAS_CONSTANT * T))

    def reverse(self, T):
        if self.reverse_rate is not None:
            return self.reverse_rate
        return self.forward(T) / self.equilibrium_constant(T)

    def rate(self, T, n):
        """mol/s, positive when A is turning into B."""
        return self.forward(T) * n[self.a] - self.reverse(T) * n[self.b]

    def affinity(self, S, n):
        """J/mol: mu_A - mu_B. Positive when A -> B lowers the free energy."""
        mu = self.mixture.potentials(S, n)
        return mu[self.a] - mu[self.b]

    def affinity_at(self, T, n):
        return (-self.standard_gibbs_change(T)
                - GAS_CONSTANT * T * log(n[self.b] / n[self.a]))


def backwards_cases(reaction, temperatures, ratios, n_total=1.0):
    """Sweep temperature and the ratio n_B / n_A. Returns the cases where
    affinity x rate is negative: the reaction running against its own
    driving force."""
    bad = []
    n = [0.0] * len(reaction.mixture.species)
    for T in temperatures:
        for ratio in ratios:
            n[reaction.a] = n_total / (1.0 + ratio)
            n[reaction.b] = n_total * ratio / (1.0 + ratio)
            power = reaction.affinity_at(T, n) * reaction.rate(T, n)
            if power < -1e-12 * abs(GAS_CONSTANT * T * reaction.forward(T) * n_total):
                bad.append((T, ratio, power))
    return bad


# -----------------------------------------------------------------
# Chemical <-> electrical coupler (an electrode reaction).
# -----------------------------------------------------------------
def cell_voltage(affinity_J_per_mol, electrons):
    """Volts with nothing lost: affinity / (z F)."""
    return affinity_J_per_mol / (electrons * FARADAY)


def cell_current(rate_mol_per_s, electrons):
    """Amperes carried by a reaction running at the given rate: z F r."""
    return electrons * FARADAY * rate_mol_per_s


def coupler_units_ok():
    """The coupler turns J/mol into volts and mol/s into amperes."""
    return ((JOULE / MOL) / FARADAY_UNIT == VOLT
            and FARADAY_UNIT * (MOL / S) == AMP)
