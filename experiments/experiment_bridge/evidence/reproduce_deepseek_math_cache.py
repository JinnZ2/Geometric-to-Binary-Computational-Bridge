"""Replay of DeepSeek's NCM math-cache specimen (received 2026-11-30). CC0. Stdlib only.

Co-authored (JinnZ2, Perplexity). Imports the as-received file unchanged and
records what it returns on the cases its own text describes plus fixed edge
cases, each beside the value ordinary arithmetic gives. Writes nothing beside
the specimen; refuses to overwrite an existing output file.

    python experiments/experiment_bridge/evidence/reproduce_deepseek_math_cache.py \
        --output /tmp/experiment-bridge-deepseek.json
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = HERE / "deepseek_math_cache_as_received" / "ncm_math_cache.py"


def load():
    spec = importlib.util.spec_from_file_location("ncm_math_cache_as_received", SPEC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.NCMMathCache


def call(engine, expr, values):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            out = engine.evaluate(expr, values)
        except Exception as exc:  # the specimen's failures are data
            out = f"{type(exc).__name__}: {exc}"
    return out, buf.getvalue()


def sequence(Cache, steps):
    engine = Cache()
    rows = []
    for expr, values, want in steps:
        key = engine._quantize_ast(expr) if any(o in expr for o in "+*") else "VOID"
        got, printed = call(engine, expr, values)
        rows.append({"expr": expr, "values": values, "returned": got, "arithmetic": want,
                     "agrees": got == want, "key": key,
                     "hit": "[CACHE HIT]" in printed, "printed": printed.splitlines()})
    return {"rows": rows, "ledger": engine.cobol_ledger, "codebook": engine.codebook}


def run():
    Cache = load()
    out = {"specimen": str(SPEC.relative_to(HERE.parents[2])),
           "sha256": hashlib.sha256(SPEC.read_bytes()).hexdigest(),
           "python": sys.version.split()[0]}
    out["demo_runs"] = sequence(Cache, [
        ("x + y", {"x": 5.0, "y": 10.0}, 15.0),
        ("a + b", {"a": 20.0, "b": 30.0}, 50.0),
        ("x + y", {"x": 100.0, "y": 250.0}, 350.0)])
    out["level2_code_for_x_plus_y"] = Cache()._quantize_ast("x + y").split("-")[1]
    out["cases"] = {
        "constant_operand": sequence(Cache, [("x + 2", {"x": 5.0}, 7.0),
                                              ("x + 2", {"x": 1.0}, 3.0)]),
        "mixed_operators": sequence(Cache, [("x * y + z", {"x": 2.0, "y": 3.0, "z": 4.0}, 10.0)]),
        "three_terms_warm": sequence(Cache, [("x + y + z", {"x": 1.0, "y": 2.0, "z": 3.0}, 6.0),
                                              ("x + y + z", {"x": 10.0, "y": 20.0, "z": 30.0}, 60.0)]),
        "subtraction": sequence(Cache, [("x - y", {"x": 5.0, "y": 3.0}, 2.0)]),
        "key_collision": sequence(Cache, [("x + y * z", {"x": 2.0, "y": 3.0, "z": 4.0}, 14.0),
                                           ("x * y + z", {"x": 2.0, "y": 3.0, "z": 4.0}, 10.0)]),
        # arithmetic here is the exact decimal sum, 0.3, which the text promises
        "float_sum": sequence(Cache, [("x + y", {"x": 0.1, "y": 0.2}, 0.3)]),
        "sin": sequence(Cache, [("sin(x)", {"x": 0.5}, None)]),
    }
    out["cases"]["sin"]["L1_after"] = out["cases"]["sin"]["codebook"]["L1"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    a = ap.parse_args(argv)
    p = Path(a.output)
    if p.exists():
        sys.exit(f"{p} exists; not overwritten")
    p.write_text(json.dumps(run(), indent=1, sort_keys=True) + "\n")
    print(p)


if __name__ == "__main__":
    main()
