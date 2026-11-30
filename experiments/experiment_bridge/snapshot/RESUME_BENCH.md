# Resume bench (T5)

**Status: PROPOSED.** A tool that runs a resume from a saved state and records
where it stops reproducing the uninterrupted run. It also records how big the
saved state is next to whatever regenerates it. Co-authored (JinnZ2, Perplexity), CC0, stdlib only,
Python 3.10. It reads the T4 classifier and two received specimens, and edits
none of them.

```sh
python -m experiments.experiment_bridge.snapshot.resume_bench --selftest
python -m experiments.experiment_bridge.snapshot.resume_bench --output /tmp/resume-bench.json
python tests/test_experiment_bridge_resume.py
```

The committed record [`resume_bench_run.json`](resume_bench_run.json) was
written with `--em-root` pointing at a clone of explorative-math at commit
56737ba. Without `--em-root`, the tesseract entry reads VOID; it is never
skipped.

## Scope

**What it does.** For each system it saves the state at one point and resumes
from that saved state. Then it compares the end state with the uninterrupted run
at declared horizons. It does this at a range of stored precisions and reports:

- **match:** bitwise, or within a declared tolerance;
- **break:** the coarsest precision at which every finer precision still matches;
- **size:** saved-state bytes against generator bytes (rule, parameters and
  start), plus the steps the snapshot skips;
- **T4 class:** each lossy case goes to `snapshot_class.classify()` and
  `resume()` with the growth this bench measured.

**What a result covers.** Five small systems, at the settings listed under
`declared` in the record, on one machine in one process. Every tolerance,
horizon, step size and digit range is a choice made for this bench, with no
external source. Byte counts are compact JSON text with no codec.

**What it does not establish.**
- That a break point holds on another machine, Python build or step size.
- That these byte counts predict storage in a real system.
- Anything about a neural codec, NCM, or a physical process.
- That five systems cover the kinds of snapshot that exist.

## What it measured

| system | snapshot | break (coarsest that still matches) | size against work |
|---|---|---|---|
| `fib_word` | the word at level s, exact | matches at every level tried | The word outgrows its 51-byte generator from level 8. At level 25 it is 196,418 bytes and skips 514,226 letters of work. |
| `fib_word` | letter counts | the word is not recoverable (VOID) | 14 bytes at level 25. The number of words with those counts has 56,726 digits. |
| `spiral` | float state at 1–17 significant digits | bitwise: 17 at every horizon. Within 1e-6: 6 digits up to 10 s, 5 at 20 s and 30 s. | 47 bytes exact. Parameters 97 bytes plus 480 bytes of code. Skips 1,000 RK4 steps. |
| `lorenz` | as `spiral` | bitwise: 17 at every horizon. Within 1e-6: 8, 9, 10, 15, 17 digits at 1, 5, 10, 20, 30 s. | 65 bytes exact. Parameters 125 bytes plus 515 bytes of code. Skips 1,000 steps. |
| `deepseek_key` | the received cache key, read as a summary of a formula | 52 of 58 keys hold more than one function (VOID) | 624 formulas; 80 have no key. |
| `tesseract` | four rotation angles at 1–17 decimals | k = [2, 4, 8] from 6 decimals at rel_tol 1e-6, and from 10 at 1e-9. At 8–9 decimals, 1e-9 gives [2, 4]. | 4 numbers |

T4 classes from measured growth at 3 significant digits and the 30 s horizon:
- `spiral`: ratio 0.0524, STABLE_LOSSY. Refused bare; allowed with a bound.
- `lorenz`: ratio 846, CHAOTIC_REFRESH. Refused bare and with a bound; allowed with refresh.

The claim rows are EBR_023 to EBR_027 in [../CLAIM_TABLE.md](../CLAIM_TABLE.md).

**What the table shows.** A saved state replaces the equations before it only
when two things hold:

1. It holds everything the next step reads, at the precision that step and
   horizon need. The DeepSeek key and the letter counts fail this. So do the
   Lorenz state below 17 digits at 30 s and the tesseract angles below 6
   decimals.
2. It is smaller than its generator, or the skipped work is worth the bytes.
   The Fibonacci word fails the size half from level 8: there the rule is the
   compression and the state is the expansion.

These are statements about the rows above.

## How it connects

- **T4 [`snapshot_class.py`](snapshot_class.py)** sorts snapshot claims and
  decides whether a resume is allowed, without running anything. T5 runs the
  resume and feeds T4 a measured growth instead of a hand reading.
- **EBR_016 to EBR_019.** The received `snapshot_delta.py` covered the same three
  kinds of system at one precision each. T5 adds the precision axis, the
  horizon axis and the size columns. Its 3-digit Lorenz ratio (846) differs from
  EBR_018's 16980. The settings differ: significant digits here, decimals
  there, and another snapshot time. Both are above T4's limit, so the class is
  the same. EBR_018 is unchanged.
- **EBR_020 to EBR_022.** The DeepSeek math-cache specimen is imported unchanged
  from `evidence/deepseek_math_cache_as_received/`. T5 asks one new question of
  it: how many functions share a key.
- **explorative-math Q1.** The angles come from Kimi's
  `q1_tesseract_angles_seed1.json` as preserved in explorative-math PR #13. The
  k probe is that repository's own `toolkit`. The record stores the commit and
  the sha256 of the four files read. Nothing from that repository is copied here.

## Provenance: where it came from

- **The probe.** The user's words, quoted as given. They are probes, not
  positions:
  - Earlier in the session: "Find where the compressions are left off. So the
    calculations all done up to that compression form already are generally
    known."
  - 2026-11-30: "if there's a way to save the screenshots for running phones,
    instead, after those equations, then those equations wouldn't need to be
    saved up, and it would allow space saving."
  - On scope: "As long as there's clear provenance and clear scope, then I
    think it might be just a usable tool within that scope."

  Reading "screenshots" as a saved state to resume from is Perplexity's reading.
  The user has not confirmed it.
- **Inputs, by hash in the record:**
  - `snapshot_class.py` (T4);
  - `evidence/deepseek_math_cache_as_received/ncm_math_cache.py`;
  - explorative-math at 56737ba, the Q1 run JSON and `toolkit/{primitives,probes,composers}.py`;
  - this file's own sha256.
- **Who did what.** Perplexity wrote the bench, chose every value under
  `declared`, ran it and wrote this page. The received specimens are Kimi's and
  DeepSeek's, and they are unchanged.

## Possible merges: where it could go

All of these are PROPOSED. None has been done.

- **T4 inputs.** `snapshot_class.READ` types content and fidelity by hand. A
  later T4 version could take them from a T5 run. It would be a new version
  beside T4, not an edit of it.
- **A save rule for explorative-math runs.** A run record could store its
  generator (script, commit, seed) whenever that is smaller than its output. It
  would store the state, at the precision its tolerance needs, only where the
  state is smaller. That would be a decision for that repository.
- **Refresh.** EBR_018's refresh bound could be measured here at several
  precisions, giving the refresh count against the digits stored.
- **RESEARCH_GAPS.** Cross-machine resume (does 17 digits still give a bitwise
  match on another platform) is the obvious next gap. It is not measured here.

Observer slots: human_interest null, ai_interest null.
