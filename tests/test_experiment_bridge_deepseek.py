"""DeepSeek NCM math-cache specimen (received 2026-11-30): the findings reproduce.

Co-authored (JinnZ2, Perplexity). Passing means each finding reproduced,
including defects; it does not mean the specimen passed validation.
Run from repository root: python tests/test_experiment_bridge_deepseek.py
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "experiments" / "experiment_bridge" / "evidence"
RECEIVED = EVIDENCE / "deepseek_math_cache_as_received"

spec = importlib.util.spec_from_file_location(
    "reproduce_deepseek_math_cache", EVIDENCE / "reproduce_deepseek_math_cache.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
OUT = R.run()


def rows(case):
    return OUT["cases"][case]["rows"]


class Received(unittest.TestCase):
    def test_manifest_hashes(self):
        m = json.loads((RECEIVED / "MANIFEST.json").read_text())
        for f in m["files"]:
            data = (RECEIVED / f["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), f["sha256"])
            self.assertEqual(len(data), f["bytes"])

    def test_code_is_cut_from_response(self):
        code = (RECEIVED / "ncm_math_cache.py").read_text()
        self.assertIn(code.rstrip("\n"), (RECEIVED / "response.md").read_text())

    def test_snapshot_matches_replay(self):
        snap = json.loads((EVIDENCE / "deepseek_math_cache_reproduction.json").read_text())
        fresh = json.loads(json.dumps(OUT, sort_keys=True))
        snap.pop("python"); fresh.pop("python")
        self.assertEqual(snap, fresh)

    def test_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "o.json"
            p.write_text("{}")
            with self.assertRaises(SystemExit):
                R.main(["--output", str(p)])
            self.assertEqual(p.read_text(), "{}")


class Findings(unittest.TestCase):
    def test_demo_prints_as_stated(self):
        self.assertEqual([r["returned"] for r in OUT["demo_runs"]["rows"]], [15.0, 50.0, 350.0])
        self.assertEqual([r["hit"] for r in OUT["demo_runs"]["rows"]], [False, False, True])

    def test_x_plus_y_is_var_var_not_var_const(self):
        self.assertEqual(OUT["level2_code_for_x_plus_y"], "1")  # L2 VAR_VAR

    def test_constant_dropped_then_crash(self):
        cold, warm = rows("constant_operand")
        self.assertEqual(cold["returned"], 5.0)
        self.assertTrue(warm["returned"].startswith("IndexError"))

    def test_mixed_operators_summed(self):
        self.assertEqual(rows("mixed_operators")[0]["returned"], 9.0)

    def test_warm_hit_uses_two_terms(self):
        self.assertEqual(rows("three_terms_warm")[1]["returned"], 30.0)

    def test_subtraction_void(self):
        self.assertEqual(rows("subtraction")[0]["returned"], "CALCULATE_RAW")

    def test_two_formulas_one_key(self):
        a, b = rows("key_collision")
        self.assertEqual(a["key"], b["key"])
        self.assertTrue(b["hit"])
        self.assertEqual((a["returned"], b["returned"]), (9.0, 5.0))

    def test_not_exact_decimal(self):
        self.assertEqual(rows("float_sum")[0]["returned"], 0.1 + 0.2)
        self.assertNotEqual(rows("float_sum")[0]["returned"], 0.3)

    def test_sin_void_no_new_code(self):
        self.assertEqual(rows("sin")[0]["returned"], "CALCULATE_RAW")
        self.assertNotIn("SIN", OUT["cases"]["sin"]["L1_after"])


if __name__ == "__main__":
    unittest.main()
