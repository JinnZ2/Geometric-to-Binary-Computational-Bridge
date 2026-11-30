"""T5 resume_bench: the committed record reproduces, and EBR_023 to EBR_027 hold in it. Co-authored.

Run from repository root: python tests/test_experiment_bridge_resume.py
The tesseract rows need explorative-math; set EM_ROOT to a clone at the
recorded commit to replay them. Without it, those rows are checked in the
committed record only, and the live entry must read VOID.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from experiments.experiment_bridge.snapshot import resume_bench as B  # noqa: E402

RECORD_PATH = ROOT / "experiments" / "experiment_bridge" / "snapshot" / "resume_bench_run.json"
RECORD = json.loads(RECORD_PATH.read_text())
LIVE = B.build(os.environ.get("EM_ROOT"))


def strip(rec):
    rec = json.loads(json.dumps(rec))
    rec.pop("tesseract")
    rec["inputs"].pop("python")
    return rec


class Reproduces(unittest.TestCase):
    def test_bench_local_systems_match_the_record(self):
        self.assertEqual(strip(LIVE), strip(RECORD))

    def test_tesseract_live_is_run_or_void(self):
        if os.environ.get("EM_ROOT"):
            self.assertEqual(LIVE["tesseract"]["rows"], RECORD["tesseract"]["rows"])
        else:
            self.assertEqual(LIVE["tesseract"]["status"], "VOID")

    def test_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "r.json"
            out.write_text("{}")
            rc = subprocess.run([sys.executable, "-m", "experiments.experiment_bridge.snapshot.resume_bench",
                                 "--output", str(out)], cwd=ROOT, capture_output=True).returncode
            self.assertEqual(rc, 2)
            self.assertEqual(out.read_text(), "{}")

    def test_selftest(self):
        rc = subprocess.run([sys.executable, "-m", "experiments.experiment_bridge.snapshot.resume_bench",
                             "--selftest"], cwd=ROOT, capture_output=True).returncode
        self.assertEqual(rc, 0)


class Claims(unittest.TestCase):
    def test_ebr_023_bitwise_at_17_not_16(self):
        for name in ("spiral", "lorenz"):
            rows = {r["digits"]: r for r in RECORD[name]["rows"]}
            self.assertTrue(all(h["bitwise"] for h in rows[17]["horizons"].values()), name)
            self.assertFalse(any(h["bitwise"] for h in rows[16]["horizons"].values()), name)

    def test_ebr_024_digits_depend_on_horizon(self):
        lz = [RECORD["lorenz"]["breaks"][h]["coarsest_digits_within_tol"] for h in ("1.0", "5.0", "10.0", "20.0", "30.0")]
        sp = [RECORD["spiral"]["breaks"][h]["coarsest_digits_within_tol"] for h in ("1.0", "5.0", "10.0", "20.0", "30.0")]
        self.assertEqual(lz, [8, 9, 10, 15, 17])
        self.assertEqual(sp, [6, 6, 6, 5, 5])
        self.assertEqual(RECORD["spiral"]["t4"]["class"], "STABLE_LOSSY")
        self.assertEqual(RECORD["lorenz"]["t4"]["class"], "CHAOTIC_REFRESH")
        self.assertEqual(RECORD["lorenz"]["t4"]["resume_with_bound"], "REFUSED")
        self.assertEqual(RECORD["lorenz"]["t4"]["resume_with_refresh"], "ALLOWED")

    def test_ebr_025_state_outgrows_generator(self):
        f = RECORD["fib_word"]
        self.assertEqual(f["generator_bytes"], 51)
        self.assertEqual(f["first_level_where_state_exceeds_generator"], 8)
        last = f["snapshots"][-1]
        self.assertEqual((last["snapshot_level"], last["full_state"]["snapshot_bytes"],
                          last["full_state"]["letters_skipped"]), (25, 196418, 514226))
        self.assertTrue(all(s["full_state"]["match"] for s in f["snapshots"]))
        self.assertFalse(any(s["counts_summary"]["word_recoverable"] for s in f["snapshots"]))
        for name in ("spiral", "lorenz"):
            o = RECORD[name]
            self.assertLess(o["exact_snapshot_bytes"], o["generator_bytes_params"])

    def test_ebr_026_key_holds_several_functions(self):
        d = RECORD["deepseek_key"]
        self.assertEqual((d["formulas"], d["keys"], d["void_formulas"],
                          d["keys_holding_more_than_one_function"]), (624, 58, 80, 52))
        self.assertEqual(d["t4"], "VOID")

    def test_ebr_027_tesseract_precision(self):
        t = RECORD["tesseract"]
        self.assertEqual(t["status"], "RUN")
        self.assertEqual(t["em_commit"], "56737ba714a162c9acca270f55b9572d2fe7f658")
        self.assertEqual(t["coarsest_decimals_giving_target"], {"1e-06": 6, "1e-09": 10})
        rows = {r["decimals"]: r["k"] for r in t["rows"]}
        self.assertEqual(rows[8]["1e-09"], [2, 4])
        self.assertEqual(rows[5]["1e-06"], [2])

    def test_scope_fields_present(self):
        self.assertEqual(RECORD["status"], "PROPOSED")
        self.assertTrue(RECORD["not_established"])
        self.assertIsNone(RECORD["human_interest"])
        self.assertIsNone(RECORD["ai_interest"])


if __name__ == "__main__":
    unittest.main()
