# Progress

Status values and rules are in PROJECT.md section 13.6. Coding sessions update their own rows, and set another role's step to `reopened` to report a problem. Only R3 sets `verified`.

| Step | Work | Status | Notes |
|---|---|---|---|
| R1.1 | `model.py` dataclasses | done | Provided with `tests/test_model.py` |
| R1.2 | `instances.load_course_data` | done | Malformed cases as listed in PROJECT.md 13.1 item 2, one failing test each |
| R1.3 | `instances.build_term` | done | Base instances use split `none`; may_overlap keeps all three pairs in both terms |
| R1.4 | `instances.domain` | done | Value order: all daytime values, then the five evening values (PROJECT.md 8.2) |
| R1.5 | `constraints.overlaps`, `constraints.build_conflicts` | done | H2 uses core sections only (option vs core is H4); thesis identified by code CS4490Z |
| R1.6 | `constraints.option_group_ok` | done | Early failure only once every option section is fully placed and clashes (8.2); a stream with no option sections returns True |
| R1.7 | Solver A (`basic`) | done | A value counts as a node only after passing the pairwise and H4 checks |
| R1.8 | Solver B (`mrv`) | done | A-B agreement now checked by the three-way test from R1.9; runs ending in LIMIT at 20,000 nodes are skipped |
| R1.9 | Solver C (`mrv_fc`) | done | Base Fall and Winter SOLVED (65 and 66 nodes). A value whose pruning empties a domain is undone without counting a node or backtrack, as with H4 failures. A, B and C agreement is one test in MrvFcSolverTest |
| R1.10 | `value_order_seed` | done | One random.Random(value_order_seed) shuffles each block's values in (course, section, block index) order; applies to all three solvers. Callers pass seed * 1000 + r (8.7) |
| R1.11 | `penalty.score` | done | `PenaltyBreakdown` is a frozen dataclass in penalty.py (not model.py). Scores partial assignments too, counting only placed blocks |
| R1.12 | `local_search.hill_climb` | done | `HillClimbResult` (assignment, breakdown, restarts, plus penalty_initial and penalty_final) and `RestartRecord` live in local_search.py. |
| R1.13 | Hill climbing speed | done | `penalty.MoveScorer` scores a move from the S1 to S3 terms of its block and section and S4 on the old and new day only. 10 restarts take about 8 s (Fall) and 7 s (Winter), down from about 90 s. Both base terms reach penalty 0 on every restart |
| R1.14 | `instances.congested_variant` | done | Needs team confirmation: (1) "rounded down" applied to the number removed (Winter 21 to 17 and 13, not 16 and 12); (2) a merged instructor keeps the surviving ID's disliked cells; (3) disliked cells come from the base instance, not the congested seed; (4) grid_starts=10 with instructor_cut=0 is labelled `grid=10`, so E5 must set `congestion_level` to `instr=0` itself |
| R1.15 | `instances.planted_variant` | done | Needs team confirmation: section quotas come from the base instance restricted to the kept courses (dropped electives would otherwise leave quotas unfillable). Electives kept when rng.random() < 0.7 in course order; planted instances keep base disliked cells. A hidden-timetable greedy that fails 1,000 attempts skips the seed straight away |
| R1.16 | Report: data, instances, CSP, solvers, preferences, hill climbing | blocked | Waits on R4.2 (report skeleton in R4-owned `report/`). Loop stopped 2026-12-01: every R1 code step is done; the report needs the skeleton and team agreement on where R1 writes |
| R2.1 | `validator.validate` | todo | Needs R1.1 only |
| R2.2 | `metrics.flexibility` | todo | Needs R1.1 only |
| R2.3 | `reference.reference_instance` | todo | Needs R1.3, R1.4 |
| R2.4 | Solver check | todo | Needs R1.9 |
| R2.5 | Hill climbing and instance check | todo | Needs R1.12, R1.15 |
| R2.6 | `experiments.py` | todo | E2, E6 need R1.9 and R2.3; E3, E4 need R1.12; E1, E5 need R1.14, R1.15 |
| R2.7 | `plots.py` | todo | |
| R2.8 | Spec review of R1 code | todo | Ongoing, never blocks merges |
| R2.9 | Report: validation, metrics, setup, E4, E6 | todo | |
| R3.1 | Step checks on a fresh clone | todo | Ongoing |
| R3.2 | Data spot check | todo | |
| R3.3 | Timing check | todo | Needs R2.6 |
| R3.4 | Full runs E1 to E6 | todo | Needs code freeze |
| R3.5 | Sanity checks | todo | Needs R3.4 |
| R3.6 | Figure checks | todo | Needs R2.7 and R3.4 |
| R3.7 | Report: results and failure analysis | todo | |
| R4.1 | Repository skeleton | done | Provided in the starter repo |
| R4.2 | Report skeleton | todo | |
| R4.3 | `docs/` logs | todo | Ongoing |
| R4.4 | `README.md` | todo | |
| R4.5 | Reproducibility appendix | todo | |
| R4.6 | Final report | todo | |
