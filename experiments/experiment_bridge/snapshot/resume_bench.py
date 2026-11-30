"""T5 resume_bench: run a resume from a saved state and measure where it breaks. Co-authored. CC0.

PROPOSED. Stdlib only; Python 3.10. Where T4 (snapshot_class.py) sorts snapshot
claims and decides whether a resume is allowed, T5 runs the resume and records
three things per snapshot:

  match     does the resumed run reach the same end state as the uninterrupted run
  break     the coarsest stored precision at which it still does (per horizon)
  size      bytes of the saved state against bytes of what regenerates it
            (rule + parameters + start), and the steps the snapshot skips

Each measured lossy snapshot is then handed to T4 classify()/resume() with the
growth T5 measured, so the class comes from a run, not from a hand reading.

  python -m experiments.experiment_bridge.snapshot.resume_bench --output NEW_FILE.json
  python -m experiments.experiment_bridge.snapshot.resume_bench --output NEW_FILE.json \
      --em-root /path/to/explorative-math
  python -m experiments.experiment_bridge.snapshot.resume_bench --selftest

Systems, each a different kind of snapshot:
  fib_word         exact symbolic state that grows (a -> ab, b -> a); plus its
                   letter counts, a many-to-one summary of it
  spiral, lorenz   float state under RK4, stored at 1..17 significant digits
  deepseek_key     the received math-cache key, read as a summary of a formula
  tesseract        (only with --em-root) four rotation angles from explorative-math's
                   Q1 replay, stored at 1..17 decimals; resumed = k list recomputed

Every tolerance, horizon, step size and digit range below is a CHOICE made for
this bench, recorded in the output under "declared". None comes from a
physical or external source. A result is a statement about these systems at
these settings on one machine in one process.
"""
import argparse
import hashlib
import importlib.util
import inspect
import json
import math
import subprocess
import sys

sys.set_int_max_str_digits(0)
from pathlib import Path

from experiments.experiment_bridge.snapshot import snapshot_class as T4

VERSION = "experiment-bridge/resume-bench-1"
HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
DEEPSEEK = BENCH / "evidence" / "deepseek_math_cache_as_received" / "ncm_math_cache.py"
EM_REPLAY_RUN = Path("docs/outside/2026-11-30_kimi-q1-tesseract/as_received/q1_tesseract_angles_seed1.json")

DECLARED = {
    "fib": {"levels": 27, "snapshot_levels": [5, 10, 15, 20, 25]},
    "ode": {"dt": 0.01, "snapshot_time": 10.0, "horizons": [1.0, 5.0, 10.0, 20.0, 30.0],
            "digits": list(range(1, 18)), "match_tol_abs": 1e-6,
            "growth_digits": 3,
            "spiral": {"lambda": -0.1, "omega": 1.0, "start": [1.0, 0.0]},
            "lorenz": {"sigma": 10.0, "rho": 28.0, "beta": 8.0 / 3.0, "start": [1.0, 1.0, 1.0]}},
    "deepseek_key": {"variables": ["x", "y", "z"], "constants": ["2"], "operators": ["+", "*", "-"],
                     "leaves": [2, 3],
                     "points": [{"x": 2, "y": 3, "z": 4}, {"x": 5, "y": 7, "z": 11},
                                {"x": -1, "y": 0.5, "z": 3}]},
    "tesseract": {"decimals": list(range(1, 18)), "rel_tols": [1e-6, 1e-9], "k_max": 24,
                  "target_k": [2, 4, 8]},
}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _big(n):
    """An exact integer when short; otherwise its decimal digit count (JSON keeps it readable)."""
    return n if n < 10 ** 18 else {"decimal_digits": len(str(n))}


def _jbytes(obj):
    return len(json.dumps(obj, separators=(",", ":")).encode())


# ---------------------------------------------------------------- fib_word
FIB_RULE = {"a": "ab", "b": "a"}


def fib_step(word):
    return "".join(FIB_RULE[c] for c in word)


def fib_bench(levels, snaps):
    words = ["a"]
    for _ in range(levels):
        words.append(fib_step(words[-1]))
    end = words[levels]
    generator = {"rule": FIB_RULE, "start": "a", "levels": levels}
    rows = []
    for s in snaps:
        w = words[s]
        for _ in range(levels - s):
            w = fib_step(w)
        counts = (words[s].count("a"), words[s].count("b"))
        n = sum(counts)
        rows.append({
            "snapshot_level": s,
            "full_state": {"match": w == end, "snapshot_bytes": len(words[s].encode()),
                           "letters_skipped": sum(len(x) for x in words[1:s + 1])},
            "counts_summary": {"counts": list(counts), "snapshot_bytes": _jbytes(list(counts)),
                               "words_with_these_counts": _big(math.comb(n, counts[1])),
                               "word_recoverable": math.comb(n, counts[1]) == 1},
        })
    gen_bytes = _jbytes(generator)
    crossover = next((lvl for lvl, w in enumerate(words) if len(w.encode()) > gen_bytes), None)
    return {"generator": generator, "generator_bytes": gen_bytes,
            "end_state_bytes": len(end.encode()),
            "first_level_where_state_exceeds_generator": crossover,
            "snapshots": rows,
            "t4_full_state": T4.resume({"content": "FULL_STATE", "fidelity": "EXACT", "growth": None}),
            "t4_counts_for_word": T4.resume({"content": "SUMMARY", "fidelity": None, "growth": None})}


# ---------------------------------------------------------------- ODEs under RK4
def spiral_f(p):
    lam, om = p["lambda"], p["omega"]
    return lambda s: (lam * s[0] - om * s[1], om * s[0] + lam * s[1])


def lorenz_f(p):
    sg, rh, bt = p["sigma"], p["rho"], p["beta"]
    return lambda s: (sg * (s[1] - s[0]), s[0] * (rh - s[2]) - s[1], s[0] * s[1] - bt * s[2])


def rk4(f, s, dt, n):
    for _ in range(n):
        k1 = f(s)
        k2 = f(tuple(a + dt / 2 * b for a, b in zip(s, k1)))
        k3 = f(tuple(a + dt / 2 * b for a, b in zip(s, k2)))
        k4 = f(tuple(a + dt * b for a, b in zip(s, k3)))
        s = tuple(a + dt / 6 * (b + 2 * c + 2 * d + e) for a, b, c, d, e in zip(s, k1, k2, k3, k4))
    return s


def sig(x, d):
    return float(f"{x:.{d - 1}e}")


def ode_bench(name, make_f, params, cfg):
    f = make_f(params)
    dt = cfg["dt"]
    n_snap = round(cfg["snapshot_time"] / dt)
    state = rk4(f, tuple(params["start"]), dt, n_snap)
    refs = {h: rk4(f, state, dt, round(h / dt)) for h in cfg["horizons"]}
    gen = {"system": name, "params": params, "dt": dt, "steps": n_snap}
    gen_code = len(inspect.getsource(make_f).encode()) + len(inspect.getsource(rk4).encode())
    exact_bytes = _jbytes([repr(x) for x in state])
    rows = []
    for d in cfg["digits"]:
        stored = tuple(sig(x, d) for x in state)
        injected = max(abs(a - b) for a, b in zip(stored, state))
        per_h = {}
        for h in cfg["horizons"]:
            got = rk4(f, stored, dt, round(h / dt))
            err = max(abs(a - b) for a, b in zip(got, refs[h]))
            per_h[str(h)] = {"error": err, "bitwise": got == refs[h],
                             "within_tol": err <= cfg["match_tol_abs"],
                             "growth": (err / injected) if injected > 0 else None}
        rows.append({"digits": d, "snapshot_bytes": _jbytes([f"{x:.{d - 1}e}" for x in stored]),
                     "injected_error": injected, "horizons": per_h})
    breaks = {}
    for h in cfg["horizons"]:
        k = str(h)
        ok = [r["digits"] for r in rows if r["horizons"][k]["within_tol"]]
        bw = [r["digits"] for r in rows if r["horizons"][k]["bitwise"]]
        # coarsest d such that d and every finer d still match
        breaks[k] = {"coarsest_digits_within_tol": _coarsest_stable(ok, cfg["digits"]),
                     "coarsest_digits_bitwise": _coarsest_stable(bw, cfg["digits"])}
    g = next(r for r in rows if r["digits"] == cfg["growth_digits"])
    h_last = str(cfg["horizons"][-1])
    growth = g["horizons"][h_last]["growth"]
    snap = {"content": "FULL_STATE", "fidelity": "LOSSY", "growth": growth}
    return {"generator": gen, "generator_bytes_params": _jbytes(gen),
            "generator_bytes_code": gen_code, "exact_snapshot_bytes": exact_bytes,
            "steps_skipped": n_snap, "rows": rows, "breaks": breaks,
            "t4": {"snapshot": snap, "measured_at": {"digits": cfg["growth_digits"], "horizon": h_last},
                   "class": T4.classify(snap)["class"],
                   "resume_bare": T4.resume(snap)["decision"],
                   "resume_with_bound": T4.resume(snap, {"bound": 3.0})["decision"],
                   "resume_with_refresh": T4.resume(snap, {"refresh_tau": 0.5})["decision"]},
            "t4_exact": T4.resume({"content": "FULL_STATE", "fidelity": "EXACT", "growth": None})["decision"]}


def _coarsest_stable(ok, digits):
    ok = set(ok)
    best = None
    for d in sorted(digits, reverse=True):
        if d in ok:
            best = d
        else:
            break
    return best


# ---------------------------------------------------------------- deepseek key as a summary
def _formulas(cfg):
    leaves = cfg["variables"] + cfg["constants"]
    out = []
    for n in cfg["leaves"]:
        def rec(prefix, left):
            if left == 0:
                out.append("".join(prefix))
                return
            for leaf in leaves:
                if left == 1:
                    rec(prefix + [leaf], 0)
                else:
                    for op in cfg["operators"]:
                        rec(prefix + [leaf, op], left - 1)
        rec([], n)
    return out


def _arith(expr, pt):
    return eval(expr, {"__builtins__": {}}, dict(pt))  # fixed grammar built above, no input text


def deepseek_bench(cfg):
    spec = importlib.util.spec_from_file_location("ncm_math_cache_as_received", DEEPSEEK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    eng = mod.NCMMathCache()
    groups = {}
    for e in _formulas(cfg):
        key = eng._quantize_ast(e)
        fn = tuple(_arith(e, p) for p in cfg["points"])
        groups.setdefault(key, {}).setdefault(fn, []).append(e)
    rows = [{"key": k, "formulas": sum(len(v) for v in g.values()), "distinct_functions": len(g),
             "example": [v[0] for v in list(g.values())[:3]]} for k, g in sorted(groups.items())]
    keyed = [r for r in rows if r["key"] != "VOID"]
    return {"specimen_sha256": _sha(DEEPSEEK.read_bytes()),
            "formulas": sum(r["formulas"] for r in rows),
            "keys": len(keyed), "void_formulas": sum(r["formulas"] for r in rows if r["key"] == "VOID"),
            "keys_holding_more_than_one_function": sum(1 for r in keyed if r["distinct_functions"] > 1),
            "largest_key": max(keyed, key=lambda r: r["distinct_functions"]),
            "rows": rows,
            "t4": T4.resume({"content": "SUMMARY", "fidelity": None, "growth": None})["decision"],
            "reading": "the key is read as a SUMMARY of the formula: a resume of the value from it is "
                       "only exact when every formula under that key computes the same function"}


# ---------------------------------------------------------------- tesseract (explorative-math)
def tesseract_bench(em_root, cfg):
    if em_root is None:
        return {"status": "VOID", "reason": "explorative-math root not supplied (--em-root)"}
    em_root = Path(em_root).resolve()
    sys.path.insert(0, str(em_root))
    try:
        from toolkit import primitives as P, probes as Q, composers as C
    finally:
        sys.path.pop(0)
    run_path = em_root / EM_REPLAY_RUN
    run = json.loads(run_path.read_text())
    planes = [(tuple(int(x) for x in k[len("plane ("):-1].split(",")), v)
              for k, v in run["outputs"]["angles"].items()]
    H = P.hypercube(4)

    def k(pa, tol):
        return Q.rotational_symmetry(C.rotate_project(H, pa), k_max=cfg["k_max"], rel_tol=tol)

    rows = []
    for d in cfg["decimals"] + [None]:
        pa = planes if d is None else [(p, round(v, d)) for p, v in planes]
        rows.append({"decimals": d if d is not None else "as_received",
                     "snapshot_bytes": _jbytes([v for _, v in pa]),
                     "k": {str(t): k(pa, t) for t in cfg["rel_tols"]}})
    breaks = {}
    for t in cfg["rel_tols"]:
        ok = [r["decimals"] for r in rows if r["decimals"] != "as_received"
              and r["k"][str(t)] == cfg["target_k"]]
        breaks[str(t)] = _coarsest_stable(ok, cfg["decimals"])
    try:
        commit = subprocess.run(["git", "-C", str(em_root), "rev-parse", "HEAD"], capture_output=True,
                                text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        commit = None
    files = {str(p.relative_to(em_root)): _sha(p.read_bytes()) for p in
             [run_path, em_root / "toolkit" / "primitives.py", em_root / "toolkit" / "probes.py",
              em_root / "toolkit" / "composers.py"]}
    return {"status": "RUN", "em_commit": commit, "files_sha256": files,
            "planes_in_order": [[list(p), v] for p, v in planes], "rows": rows,
            "coarsest_decimals_giving_target": breaks,
            "reading": "the snapshot is the angle list; what is resumed is the k list. A snapshot that "
                       "returns a different k list is a full state that lost what the probe reads"}


# ---------------------------------------------------------------- build
def build(em_root=None):
    d = DECLARED
    return {
        "version": VERSION, "status": "PROPOSED",
        "scope": "resume-from-snapshot measurements on five small systems at declared settings, "
                 "one machine, one process; not a theory of checkpointing or compression",
        "inputs": {"t4_sha256": _sha((HERE / "snapshot_class.py").read_bytes()),
                   "self_sha256": _sha(Path(__file__).read_bytes()),
                   "python": sys.version.split()[0]},
        "declared": d,
        "declared_note": "every value under declared is a choice for this bench, with no external source",
        "fib_word": fib_bench(d["fib"]["levels"], d["fib"]["snapshot_levels"]),
        "spiral": ode_bench("spiral", spiral_f, d["ode"]["spiral"], d["ode"]),
        "lorenz": ode_bench("lorenz", lorenz_f, d["ode"]["lorenz"], d["ode"]),
        "deepseek_key": deepseek_bench(d["deepseek_key"]),
        "tesseract": tesseract_bench(em_root, d["tesseract"]),
        "not_established": [
            "that these break points hold on another machine, Python build or step size",
            "that byte counts here predict storage in any real system (JSON text, no codec)",
            "anything about a neural codec, NCM, or a physical process",
            "that the five systems cover the kinds of snapshot that exist",
        ],
        "human_interest": None, "ai_interest": None,
    }


def selftest():
    fb = fib_bench(12, [4, 8])
    sp = ode_bench("spiral", spiral_f, DECLARED["ode"]["spiral"],
                   dict(DECLARED["ode"], horizons=[1.0], digits=[3, 17]))
    checks = [
        ("an exact word snapshot resumes to the same word", all(r["full_state"]["match"] for r in fb["snapshots"])),
        ("letter counts do not determine the word past level 2",
         not fb["snapshots"][-1]["counts_summary"]["word_recoverable"]),
        ("17 significant digits resume the spiral bitwise",
         sp["rows"][-1]["horizons"]["1.0"]["bitwise"]),
        ("3 significant digits do not", not sp["rows"][0]["horizons"]["1.0"]["bitwise"]),
        ("the T4 rule refuses a bare lossy resume", sp["t4"]["resume_bare"] == "REFUSED"),
        ("a missing explorative-math root is VOID, not skipped",
         tesseract_bench(None, DECLARED["tesseract"])["status"] == "VOID"),
    ]
    for name, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + name)
    print(f"checks: {len(checks)}   failed: {sum(1 for _, ok in checks if not ok)}")
    return 0 if all(ok for _, ok in checks) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description="T5 resume_bench")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--em-root", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.output is None:
        parser.error("--output is required (or --selftest)")
    if args.output.exists():
        print(f"refusing to overwrite {args.output}", file=sys.stderr)
        return 2
    rec = build(args.em_root)
    args.output.write_text(json.dumps(rec, indent=1, ensure_ascii=True) + "\n", encoding="ascii")
    print("written ->", args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
