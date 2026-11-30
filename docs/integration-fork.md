# Integration fork — state, tests, rollback (2026-11-30)

**Purpose.** Run the confirmed plugin corrections together against the official
YantrikDB engine 0.25.0, in the research environment only. Not a permanent fork:
each merged branch is expected to be replaced by its upstream implementation.

**Base.** `origin/main` = v0.30.0 (`7fcdb7e`, the release that admits engine 0.25).
**Branch.** `integration/engine-0.25.0`, worktree
`/srv/companion/hermes_hugo/vela/code/integration`.

## Inventory (18 open PRs in `yantrikos/yantrikdb-hermes-plugin`, author Huy3ko)

Integrated (merged cleanly):

| Branch | PR | What it adds |
|---|---|---|
| `fix/recall-fallback-params` | #123 | time window applied to every namespace |
| `fix/feedback-sidecar-atomic` | #124 | atomic recall-feedback sidecar |
| `fix/buffer-transient-latch` | #126 | a 5xx no longer latches the conversation buffer |
| `fix/maintenance-incomplete-surface` | #111 | incomplete maintenance is audible |
| `feat/native-cycle-phases` | #117 | engine cognitive cycle driven where available |
| `feat/memory-inspect-correct` | #113 | inspect/correct memory by rid |
| `feat/skills-namespace-and-outcomes` | #115 | skill namespace + outcomes |
| `feat/recall-scope-fields` | #110 | namespace/record_state per recall hit |
| `feat/extraction-language-packs` | #129 | multilingual extractor — **opt-in**, default `legacy` |

Integrated after contract-level resolution (not just conflict resolution):

* `fix/lifecycle-request-identity` (#122) — both sides rewrote `_run_maintenance`;
  the resolution keeps #122's control flow (stats/ok, transient vs permanent,
  shutdown gate), #117's native cycle behind a capability probe, and #111's
  diagnostics block inside the same `try`. 651 tests.
* `feat/write-outcomes` (#127) — six hunks in the write path; counters placed
  *after* #122's `_live()` guard, #126's no-latch semantics kept, #129's
  provenance block kept, `stats()` takes #127's nulls-on-unreachable version.
  667 tests.

**Excluded with evidence:** `fix/skill-revision-and-outcomes` (#114). It merges
textually, but it and #115 are two implementations of the *same* search path
(truncation/limit both in the outcome re-rank and in the revision lookup).
Concatenating them leaves **5 failing tests** — the contract is "one search
path", not "two". #114 needs a joint implementation with #115, not a merge.

## Integration findings (found by merging, not by reading)

**The cognitive-cycle fallback swallowed failures.** #117 calls
`run_maintenance_cycle()` inside `try/except (AttributeError, TypeError)` to stay
version-tolerant. An `AttributeError` raised *inside* a present implementation is
indistinguishable from an absent method, so a broken cycle fell through to
`think()` and reported success. Two contract tests failed on the merged tree and
passed again after the probe was changed to `hasattr` + a result-type check
(`isinstance(stats, dict)`); a call that returns something other than a result
mapping is now a failure, not a success. Commit `07f7645`.

This is exactly the interaction class the fork exists to find: neither branch is
wrong alone, and neither test suite covers the other's call path.

## Engine 0.25.0 validation (after the #117 fix)

Harness: identical fresh stores, same sequence for both arms, engine wheel 0.25.0,
bge-m3 via Ollama, `YANTRIKDB_ALLOW_UNVERIFIED_EMBEDDER=true` (the store copies
carry another embedder fingerprint).

| | official v0.30.0 | integration candidate |
|---|---|---|
| recall after 6 writes | 803 chars | 559 chars |
| `think()` | ok, 4.2 ms | ok, 4.6 ms |
| `run_maintenance_cycle` | absent (AttributeError) | **runs, 4.0 ms** |
| unsupported phases | — | **`form_beliefs`, `form_lesson_beliefs` reported explicitly** |
| write outcomes | — | started/persisted per path (6 user, 6 buffer, 3 extract) |
| stats | 9 memories, 12 entities | identical |

**#117 fix.** The cycle's kwargs are matched against the engine's actual
signature; a requested phase the wheel does not implement is dropped **and
returned** as `unsupported_phases` plus a `diagnostics` entry with
`status="unsupported"`, and the provider logs a separate warning ("phase(s)
UNSUPPORTED … do not read it as belief formation"). A successful cycle can no
longer suggest belief formation that did not happen. 667 tests still pass.

**The recall difference is explained, and it is a fix, not a regression.**

Measured on one identical store, six queries, with the ids compared instead of
the block size:

* the **found** set is identical in both arms — same rids, same scores;
* the formatter receives **3** results officially and **1** in the integrated
  stand (limit 5 both);
* the two missing rows are exactly the ones with `metadata.source == "extracted"`
  (`preference`, `possession`); the filter is
  `if not cfg.recall_includes_candidates: drop source == "extracted"`
  (`yantrikdb/__init__.py:2552-2559`), applied after the `min_score` gate
  (0.40 → 3 rows: 0.459 / 0.404 / 0.402; two of them extracted → 1).

So the official stand injected **two of three bullets as unconfirmed extracted
candidates** — data the recall *tool* deliberately withholds. #123 unifies the
two paths, which is the contract from the earlier audit ("automatic prefetch must
not bypass the candidate filter"). Accepted and documented; the smaller block is
the intended behaviour.

## Test state

* Full suite on the merged tree: **626 passed, 3 skipped, 2 xfailed**
  (`pytest tests/ -q`, gateway `YANTRIKDB_*` environment cleared).
* Not yet run: engine-level integration against a live 0.25.0 store, and the
  official-vs-integration comparison matrix. **Therefore no install at Helper.**

## Rollback

1. Helper keeps the official 0.30.0 wheel; nothing was installed.
2. Local: `git checkout main` in the integration worktree, or delete the worktree —
   the branch is additive and does not touch `origin/main`.
3. If a later install happens: reinstall the release wheel
   (`pip install --force-reinstall yantrikdb-hermes-plugin==0.30.0`) restores the
   official package; the fork's only footprint is this branch.

## Documented merge log

```
b7be350 Merge remote-tracking branch 'fork/feat/recall-scope-fields' into integration/engine-0.25.0
45c65db Merge remote-tracking branch 'fork/feat/extraction-language-packs' into integration/engine-0.25.0
5ac00ed Merge remote-tracking branch 'fork/feat/skills-namespace-and-outcomes' into integration/engine-0.25.0
4168c37 Merge remote-tracking branch 'fork/feat/memory-inspect-correct' into integration/engine-0.25.0
3fdc34c Merge remote-tracking branch 'fork/feat/native-cycle-phases' into integration/engine-0.25.0
e0c4a40 Merge remote-tracking branch 'fork/fix/maintenance-incomplete-surface' into integration/engine-0.25.0
d862930 Merge remote-tracking branch 'fork/fix/buffer-transient-latch' into integration/engine-0.25.0
268cda4 Merge remote-tracking branch 'fork/fix/feedback-sidecar-atomic' into integration/engine-0.25.0
8398dd8 Merge remote-tracking branch 'fork/fix/recall-fallback-params' into integration/engine-0.25.0
7fcdb7e Merge pull request #119 from yantrikos/deps/admit-engine-0.25
e5ea89b Merge pull request #116 from yantrikos/deps/admit-engine-0.24
```
