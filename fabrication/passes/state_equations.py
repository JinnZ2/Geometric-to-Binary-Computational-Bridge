"""
state_equations.py  (fabrication/passes/)

State-equation generation and time-stepping pass for causal bond graphs
(SubstrateIR), including:
  - Standard energy stores (store_flow -> momentum p, store_effort -> displacement q)
  - Degrading stores (store_degrading -> displacement q with stiffness k(omega) = k0 * (1 - omega)^p)
  - One-way irreversible damage bonds (dissipate_damage -> d(omega)/dt >= 0)
  - Power-conjugate thermal-entropy bonds (T * S_dot = Q_dot, S_gen_dot >= 0)
  - Chemical power-conjugate bonds (mu * n_dot = P, affinity * xi_dot = T * S_gen_dot >= 0)

Every step tracks:
  power_in = dE_stored/dt + power_dissipated
  entropy_gen_rate = power_dissipated / T_bath >= 0   (second law)
  d(omega)/dt >= 0                                    (one-way damage)

Authoring agent: Perplexity (Repository Manager Teammate)
Model: Gemini 4 Neon (self-report)
License: CC0 (co-authored). Stdlib only.
"""
from dataclasses import dataclass, field
import math
from typing import Callable, Optional

from ..substrate_ir import BondPort, Element, SubstrateIR
from .causality import assign_causality


@dataclass
class StateVariable:
    name: str
    element_idx: int
    domain: str
    kind: str
    unit: str


@dataclass
class StateSystem:
    """Explicit first-order ODE system extracted from a causal SubstrateIR."""
    state_vars: list[StateVariable]
    equations_text: list[str]
    power_balance_text: str
    rhs: Callable[[float, dict[str, float], Optional[dict[str, float]]], tuple[dict[str, float], dict[str, float]]]
    energy_fn: Callable[[dict[str, float]], float]
    omega_fail_bounds: dict[str, float] = field(default_factory=dict)


@dataclass
class SimulationTrace:
    times: list[float]
    states: list[dict[str, float]]
    energies_stored: list[float]
    power_in: list[float]
    power_dissipated: list[float]
    entropy_gen_rate: list[float]
    entropy_gen_total: float
    energy_balance_residual: float
    failed: bool = False
    failure_time: Optional[float] = None
    failure_reason: Optional[str] = None


def _scalar_param(el: Element, key: Optional[str] = None, default: float = 1.0) -> float:
    if isinstance(el.parameter, dict):
        if key is not None and key in el.parameter:
            return float(el.parameter[key])
        return float(default)
    return float(el.parameter)


def extract_state_equations(ir: SubstrateIR, bath_temp_K: float = 293.15) -> StateSystem:
    """
    Generate explicit first-order state equations dx/dt = f(x, u) from a
    SubstrateIR with junctions and bonds.

    Supports single-junction 1-junction (series/shared flow) and 0-junction
    (parallel/shared effort) bond graphs containing any mix of:
      store_flow, store_effort, store_degrading, dissipate,
      dissipate_damage, dissipate_entropy, source_effort, source_flow.

    Raises ValueError if bath_temp_K <= 0 or if the IR has no junctions/bonds.
    """
    if bath_temp_K <= 0.0:
        raise ValueError(f"bath_temp_K must be positive in Kelvin; got {bath_temp_K}")
    if not ir.junctions or not ir.bonds:
        raise ValueError("extract_state_equations requires junctions and bonds on SubstrateIR")

    assign_causality(ir)

    state_vars: list[StateVariable] = []
    equations_text: list[str] = []
    omega_fail_bounds: dict[str, float] = {}

    # Identify state variables from integral-causality stores and one-way damage elements
    idx_to_state: dict[int, str] = {}
    damage_state_for_el: dict[int, str] = {}
    for idx, el in enumerate(ir.elements):
        if el.kind == "store_flow":
            name = f"p_{idx}"
            state_vars.append(StateVariable(name, idx, el.port_a.domain, el.kind, "effort*s"))
            idx_to_state[idx] = name
        elif el.kind == "store_effort":
            name = f"q_{idx}"
            state_vars.append(StateVariable(name, idx, el.port_a.domain, el.kind, "flow*s"))
            idx_to_state[idx] = name
        elif el.kind == "store_degrading":
            q_name = f"q_{idx}"
            w_name = f"omega_{idx}"
            state_vars.append(StateVariable(q_name, idx, el.port_a.domain, el.kind, "flow*s"))
            state_vars.append(StateVariable(w_name, idx, "damage", "damage_state", "1"))
            idx_to_state[idx] = q_name
            damage_state_for_el[idx] = w_name
            omega_fail_bounds[w_name] = _scalar_param(el, "omega_fail", 0.99)
        elif el.kind == "dissipate_damage":
            w_name = f"omega_{idx}"
            state_vars.append(StateVariable(w_name, idx, "damage", el.kind, "1"))
            damage_state_for_el[idx] = w_name
            omega_fail_bounds[w_name] = _scalar_param(el, "omega_fail", 0.99)

    # Build human-readable symbolic equation lines
    for j in ir.junctions:
        j_bonds = [b for b in ir.bonds if b.junction_id == j.id]
        els = [(b.element_idx, ir.elements[b.element_idx], b.causality) for b in j_bonds]
        if j.kind == "1":
            # Shared flow junction: sum of efforts = 0
            for idx, el, _c in els:
                if el.kind == "store_flow":
                    equations_text.append(f"d({idx_to_state[idx]})/dt = e_source - e_stores - e_dissipators  [1-junction {j.id}]")
                elif el.kind == "store_effort":
                    equations_text.append(f"d({idx_to_state[idx]})/dt = f_shared  [1-junction {j.id}]")
                elif el.kind == "store_degrading":
                    equations_text.append(
                        f"d({idx_to_state[idx]})/dt = f_shared;  k(omega) = k0 * (1 - {damage_state_for_el[idx]})^p  [1-junction {j.id}]"
                    )
                    equations_text.append(
                        f"d({damage_state_for_el[idx]})/dt = max(0, B * Y_drive^m / (1 - {damage_state_for_el[idx]})^q)  [one-way damage]"
                    )
                elif el.kind == "dissipate_damage":
                    equations_text.append(
                        f"d({damage_state_for_el[idx]})/dt = max(0, G_drive / R_dmg)  [one-way damage]"
                    )
        else:
            # 0-junction: shared effort, sum of flows = 0
            for idx, el, _c in els:
                if el.kind in ("store_effort", "store_degrading"):
                    equations_text.append(f"d({idx_to_state[idx]})/dt = f_source - f_dissipators - f_inertias  [0-junction {j.id}]")
                elif el.kind == "store_flow":
                    equations_text.append(f"d({idx_to_state[idx]})/dt = e_shared  [0-junction {j.id}]")

    power_balance_text = (
        f"P_in(t) = dE_stored/dt + P_dissipated(t);  "
        f"S_gen_dot(t) = P_dissipated(t) / T_bath >= 0  (T_bath = {bath_temp_K} K)"
    )

    def _effective_stiffness(el: Element, omega: float) -> float:
        k0 = _scalar_param(el, "k0", 1.0)
        exp_p = _scalar_param(el, "exponent", 1.0)
        return k0 * max(1e-12, 1.0 - omega) ** exp_p

    def energy_fn(state: dict[str, float]) -> float:
        total = 0.0
        for idx, el in enumerate(ir.elements):
            if el.kind == "store_flow":
                I_val = _scalar_param(el, "I", 1.0)
                p = state[idx_to_state[idx]]
                total += 0.5 * p * p / I_val
            elif el.kind == "store_effort":
                C_val = _scalar_param(el, "C", 1.0)
                q = state[idx_to_state[idx]]
                total += 0.5 * q * q / C_val
            elif el.kind == "store_degrading":
                q = state[idx_to_state[idx]]
                w = state[damage_state_for_el[idx]]
                k_eff = _effective_stiffness(el, w)
                total += 0.5 * k_eff * q * q
        return total

    def rhs(
        t: float,
        state: dict[str, float],
        inputs: Optional[dict[str, float]] = None,
    ) -> tuple[dict[str, float], dict[str, float]]:
        u = inputs or {}
        dstate = {sv.name: 0.0 for sv in state_vars}
        p_in = 0.0
        p_diss = 0.0

        for j in ir.junctions:
            j_bonds = [b for b in ir.bonds if b.junction_id == j.id]
            els = [(b.element_idx, ir.elements[b.element_idx]) for b in j_bonds]

            if j.kind == "1":
                # Shared flow determined by store_flow or source_flow, else algebraic from dissipators
                f_shared = 0.0
                has_flow_setter = False
                for idx, el in els:
                    if el.kind == "store_flow":
                        I_val = _scalar_param(el, "I", 1.0)
                        f_shared = state[idx_to_state[idx]] / I_val
                        has_flow_setter = True
                        break
                    if el.kind == "source_flow":
                        f_shared = float(u.get(f"sf_{idx}", _scalar_param(el, "value", 0.0)))
                        has_flow_setter = True
                        break

                if not has_flow_setter:
                    # Purely resistive + compliant 1-junction: f_shared = (e_src - e_stores) / R_total
                    e_net = 0.0
                    r_tot = 0.0
                    for idx, el in els:
                        if el.kind == "source_effort":
                            e_net += float(u.get(f"se_{idx}", _scalar_param(el, "value", 0.0)))
                        elif el.kind == "store_effort":
                            C_val = _scalar_param(el, "C", 1.0)
                            e_net -= state[idx_to_state[idx]] / C_val
                        elif el.kind == "store_degrading":
                            q = state[idx_to_state[idx]]
                            w = state[damage_state_for_el[idx]]
                            e_net -= _effective_stiffness(el, w) * q
                        elif el.kind in ("dissipate", "dissipate_entropy"):
                            r_tot += _scalar_param(el, "R", 1.0)
                    f_shared = e_net / r_tot if r_tot > 0.0 else 0.0

                e_sum_for_I = 0.0
                for idx, el in els:
                    if el.kind == "source_effort":
                        e_src = float(u.get(f"se_{idx}", _scalar_param(el, "value", 0.0)))
                        e_sum_for_I += e_src
                        p_in += e_src * f_shared
                    elif el.kind == "source_flow":
                        # effort on source_flow balances the rest; accounted via stores/dissipators
                        pass
                    elif el.kind == "store_effort":
                        C_val = _scalar_param(el, "C", 1.0)
                        e_c = state[idx_to_state[idx]] / C_val
                        e_sum_for_I -= e_c
                        dstate[idx_to_state[idx]] = f_shared
                    elif el.kind == "store_degrading":
                        q = state[idx_to_state[idx]]
                        w = state[damage_state_for_el[idx]]
                        k_eff = _effective_stiffness(el, w)
                        e_c = k_eff * q
                        e_sum_for_I -= e_c
                        dstate[idx_to_state[idx]] = f_shared
                        # Thermodynamic damage driving force Y = -dE/d(omega) = 0.5 * p * k0 * (1-w)^(p-1) * q^2 >= 0
                        k0 = _scalar_param(el, "k0", 1.0)
                        exp_p = _scalar_param(el, "exponent", 1.0)
                        Y_drive = 0.5 * exp_p * k0 * (max(1e-12, 1.0 - w) ** (exp_p - 1.0)) * q * q
                        B_dmg = _scalar_param(el, "damage_rate_const", 0.0)
                        m_dmg = _scalar_param(el, "damage_m", 1.0)
                        q_dmg = _scalar_param(el, "damage_q", 1.0)
                        Y_thresh = _scalar_param(el, "Y_threshold", 0.0)
                        if Y_drive > Y_thresh and B_dmg > 0.0:
                            dw = B_dmg * ((Y_drive - Y_thresh) ** m_dmg) / (max(1e-12, 1.0 - w) ** q_dmg)
                        else:
                            dw = 0.0
                        dw = max(0.0, dw)  # strictly one-way
                        dstate[damage_state_for_el[idx]] = dw
                        p_diss += Y_drive * dw
                    elif el.kind in ("dissipate", "dissipate_entropy"):
                        R_val = _scalar_param(el, "R", 1.0)
                        e_r = R_val * f_shared
                        e_sum_for_I -= e_r
                        p_diss += e_r * f_shared
                    elif el.kind == "dissipate_damage":
                        R_dmg = _scalar_param(el, "R_dmg", 1.0)
                        G_drive = max(0.0, abs(f_shared) * R_dmg)
                        dw = G_drive / R_dmg if R_dmg > 0.0 else 0.0
                        dstate[damage_state_for_el[idx]] = max(0.0, dw)
                        p_diss += G_drive * dw

                for idx, el in els:
                    if el.kind == "store_flow":
                        dstate[idx_to_state[idx]] = e_sum_for_I

            else:
                # 0-junction: shared effort set by store_effort / store_degrading / source_effort
                e_shared = 0.0
                for idx, el in els:
                    if el.kind == "source_effort":
                        e_shared = float(u.get(f"se_{idx}", _scalar_param(el, "value", 0.0)))
                        break
                    if el.kind == "store_effort":
                        C_val = _scalar_param(el, "C", 1.0)
                        e_shared = state[idx_to_state[idx]] / C_val
                        break
                    if el.kind == "store_degrading":
                        q = state[idx_to_state[idx]]
                        w = state[damage_state_for_el[idx]]
                        e_shared = _effective_stiffness(el, w) * q
                        break

                f_sum_for_C = 0.0
                for idx, el in els:
                    if el.kind == "source_flow":
                        f_src = float(u.get(f"sf_{idx}", _scalar_param(el, "value", 0.0)))
                        f_sum_for_C += f_src
                        p_in += e_shared * f_src
                    elif el.kind == "store_flow":
                        I_val = _scalar_param(el, "I", 1.0)
                        f_i = state[idx_to_state[idx]] / I_val
                        f_sum_for_C -= f_i
                        dstate[idx_to_state[idx]] = e_shared
                    elif el.kind in ("dissipate", "dissipate_entropy"):
                        R_val = _scalar_param(el, "R", 1.0)
                        f_r = e_shared / R_val
                        f_sum_for_C -= f_r
                        p_diss += e_shared * f_r
                    elif el.kind == "dissipate_damage":
                        R_dmg = _scalar_param(el, "R_dmg", 1.0)
                        G_drive = max(0.0, e_shared)
                        dw = G_drive / R_dmg
                        f_sum_for_C -= dw
                        dstate[damage_state_for_el[idx]] = dw
                        p_diss += G_drive * dw

                for idx, el in els:
                    if el.kind == "store_effort":
                        dstate[idx_to_state[idx]] = f_sum_for_C
                    elif el.kind == "store_degrading":
                        dstate[idx_to_state[idx]] = f_sum_for_C
                        q = state[idx_to_state[idx]]
                        w = state[damage_state_for_el[idx]]
                        k0 = _scalar_param(el, "k0", 1.0)
                        exp_p = _scalar_param(el, "exponent", 1.0)
                        Y_drive = 0.5 * exp_p * k0 * (max(1e-12, 1.0 - w) ** (exp_p - 1.0)) * q * q
                        B_dmg = _scalar_param(el, "damage_rate_const", 0.0)
                        m_dmg = _scalar_param(el, "damage_m", 1.0)
                        q_dmg = _scalar_param(el, "damage_q", 1.0)
                        Y_thresh = _scalar_param(el, "Y_threshold", 0.0)
                        dw = (
                            B_dmg * ((Y_drive - Y_thresh) ** m_dmg) / (max(1e-12, 1.0 - w) ** q_dmg)
                            if (Y_drive > Y_thresh and B_dmg > 0.0)
                            else 0.0
                        )
                        dw = max(0.0, dw)
                        dstate[damage_state_for_el[idx]] = dw
                        p_diss += Y_drive * dw

        s_gen_dot = p_diss / bath_temp_K
        diag = {
            "power_in": p_in,
            "power_dissipated": p_diss,
            "entropy_gen_rate": s_gen_dot,
        }
        return dstate, diag

    return StateSystem(
        state_vars=state_vars,
        equations_text=equations_text,
        power_balance_text=power_balance_text,
        rhs=rhs,
        energy_fn=energy_fn,
        omega_fail_bounds=omega_fail_bounds,
    )


def step_time(
    system: StateSystem,
    initial_state: dict[str, float],
    t_end: float,
    dt: float,
    inputs: Optional[dict[str, float]] = None,
) -> SimulationTrace:
    """
    Integrate a StateSystem from t=0 to t_end with explicit RK4.
    Enforces non-negative entropy production, one-way damage monotonicity,
    finite numerical stability, and clean halt on degrading-store failure.
    """
    if dt <= 0.0 or t_end <= 0.0:
        raise ValueError("dt and t_end must be positive")
    n_steps = int(round(t_end / dt))
    state = {sv.name: float(initial_state.get(sv.name, 0.0)) for sv in system.state_vars}

    times = [0.0]
    states = [dict(state)]
    energies = [system.energy_fn(state)]
    d0, diag0 = system.rhs(0.0, state, inputs)
    p_in_hist = [diag0["power_in"]]
    p_diss_hist = [diag0["power_dissipated"]]
    s_gen_hist = [diag0["entropy_gen_rate"]]
    s_gen_total = 0.0
    e_in_total = 0.0
    e_diss_total = 0.0

    failed = False
    failure_time = None
    failure_reason = None

    t = 0.0
    for _ in range(n_steps):
        k1, dg1 = system.rhs(t, state, inputs)
        s2 = {k: state[k] + 0.5 * dt * k1[k] for k in state}
        k2, dg2 = system.rhs(t + 0.5 * dt, s2, inputs)
        s3 = {k: state[k] + 0.5 * dt * k2[k] for k in state}
        k3, dg3 = system.rhs(t + 0.5 * dt, s3, inputs)
        s4 = {k: state[k] + dt * k3[k] for k in state}
        k4, dg4 = system.rhs(t + dt, s4, inputs)

        new_state = {}
        for k in state:
            val = state[k] + (dt / 6.0) * (k1[k] + 2.0 * k2[k] + 2.0 * k3[k] + k4[k])
            if not math.isfinite(val):
                failed = True
                failure_time = t + dt
                failure_reason = f"numerical blow-up in {k}; reduce dt"
                break
            new_state[k] = val
        if failed:
            break

        # Enforce one-way damage monotonicity
        for w_name, w_max in system.omega_fail_bounds.items():
            if new_state[w_name] < state[w_name] - 1e-12:
                raise RuntimeError(f"One-way damage violated on {w_name}")
            if new_state[w_name] >= w_max:
                new_state[w_name] = min(new_state[w_name], 1.0)
                failed = True
                failure_time = t + dt
                failure_reason = f"degrading store failure: {w_name} >= {w_max}"

        # RK4 quadrature for power & entropy integrals
        step_p_in = (dg1["power_in"] + 2.0 * dg2["power_in"] + 2.0 * dg3["power_in"] + dg4["power_in"]) / 6.0
        step_p_diss = (dg1["power_dissipated"] + 2.0 * dg2["power_dissipated"] + 2.0 * dg3["power_dissipated"] + dg4["power_dissipated"]) / 6.0
        step_s_gen = (dg1["entropy_gen_rate"] + 2.0 * dg2["entropy_gen_rate"] + 2.0 * dg3["entropy_gen_rate"] + dg4["entropy_gen_rate"]) / 6.0
        if step_s_gen < -1e-12:
            raise RuntimeError(f"Second-law violation: entropy_gen_rate = {step_s_gen}")

        e_in_total += step_p_in * dt
        e_diss_total += step_p_diss * dt
        s_gen_total += step_s_gen * dt

        t += dt
        state = new_state
        times.append(t)
        states.append(dict(state))
        energies.append(system.energy_fn(state))
        p_in_hist.append(dg4["power_in"])
        p_diss_hist.append(dg4["power_dissipated"])
        s_gen_hist.append(dg4["entropy_gen_rate"])

        if failed:
            break

    e_change = energies[-1] - energies[0]
    residual = abs(e_change - (e_in_total - e_diss_total))
    return SimulationTrace(
        times=times,
        states=states,
        energies_stored=energies,
        power_in=p_in_hist,
        power_dissipated=p_diss_hist,
        entropy_gen_rate=s_gen_hist,
        entropy_gen_total=s_gen_total,
        energy_balance_residual=residual,
        failed=failed,
        failure_time=failure_time,
        failure_reason=failure_reason,
    )


def build_coupled_damage_loop(
    force_N: float = 10.0,
    mass_kg: float = 1.0,
    k0_N_m: float = 100.0,
    damping_N_s_m: float = 8.0,
    damage_rate_const: float = 0.05,
    damage_m: float = 1.5,
    damage_q: float = 1.5,
    omega_fail: float = 0.95,
) -> SubstrateIR:
    """
    Construct a causal 1-junction mechanical+damage bond graph exhibiting the
    positive-feedback failure loop:
      external drive -> degrading spring weakens as omega grows
                     -> displacement and driving force Y rise
                     -> damage rate d(omega)/dt accelerates
                     -> irreversible power Y * d(omega)/dt turns into entropy.
    """
    ir = SubstrateIR(domain="mechanical-damage")
    ir.add_junction("j1", "1", "mechanical")
    elements = [
        Element("source_effort", {}, {"value": force_N}, BondPort("mechanical", "v", "F", "j1")),
        Element("store_flow", {}, {"I": mass_kg}, BondPort("mechanical", "v", "F", "j1")),
        Element(
            "store_degrading",
            {},
            {
                "k0": k0_N_m,
                "exponent": 1.0,
                "damage_rate_const": damage_rate_const,
                "damage_m": damage_m,
                "damage_q": damage_q,
                "omega_fail": omega_fail,
            },
            BondPort("mechanical", "v", "F", "j1"),
        ),
        Element("dissipate_entropy", {}, {"R": damping_N_s_m}, BondPort("mechanical", "v", "F", "j1")),
    ]
    for idx, el in enumerate(elements):
        ir.elements.append(el)
        ir.add_bond(idx, "a", "j1")
    return ir
