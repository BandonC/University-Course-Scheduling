# Progress

Status values and rules are in PROJECT.md section 13.6. Coding sessions update their own rows, and set another role's step to `reopened` to report a problem. Only R3 sets `verified`.

| Step | Work | Status | Notes |
|---|---|---|---|
| R1.1 | `model.py` dataclasses | verified | Provided with `tests/test_model.py` |
| R1.2 | `instances.load_course_data` | verified | Malformed cases as listed in PROJECT.md 13.1 item 2, one failing test each |
| R1.3 | `instances.build_term` | verified | Base instances use split `none`; may_overlap keeps all three pairs in both terms |
| R1.4 | `instances.domain` | verified | Value order: all daytime values, then the five evening values (PROJECT.md 8.2) |
| R1.5 | `constraints.overlaps`, `constraints.build_conflicts` | verified | H2 uses core sections only (option vs core is H4); thesis identified by code CS4490Z |
| R1.6 | `constraints.option_group_ok` | verified | Early failure only once every option section is fully placed and clashes (8.2); a stream with no option sections returns True |
| R1.7 | Solver A (`basic`) | verified | Node counting follows PROJECT.md 8.6 as updated 2026-12-01: values rejected by H4 count as a node and a backtrack |
| R1.8 | Solver B (`mrv`) | verified | Node counting as in R1.7. A-B agreement checked by the three-way test from R1.9; runs ending in LIMIT at 20,000 nodes are skipped |
| R1.9 | Solver C (`mrv_fc`) | verified | Node counting as in R1.7, and a value that empties a domain also counts as a node and a backtrack. Base Fall and Winter SOLVED |
| R1.10 | `value_order_seed` | verified | One random.Random(value_order_seed) shuffles each block's values in (course, section, block index) order; applies to all three solvers. Callers pass seed * 1000 + r (8.7) |
| R1.11 | `penalty.score` | verified | `PenaltyBreakdown` is a frozen dataclass in penalty.py (not model.py). Scores partial assignments too, counting only placed blocks |
| R1.12 | `local_search.hill_climb` | verified | `HillClimbResult` (assignment, breakdown, restarts, plus penalty_initial and penalty_final) and `RestartRecord` live in local_search.py. |
| R1.13 | Hill climbing speed | verified | `penalty.MoveScorer` scores a move from the S1 to S3 terms of its block and section and S4 on the old and new day only. 10 restarts take about 8 s (Fall) and 7 s (Winter), down from about 90 s. Both base terms reach penalty 0 on every restart |
| R1.14 | `instances.congested_variant` | verified | Confirmed by the team 2026-12-01 (PROJECT.md 10.1): the number removed is rounded down (Winter 21 to 17 and 13), and a merged instructor keeps the surviving ID's disliked cells from the base instance. For R2: grid_starts=10 with instructor_cut=0 is labelled `grid=10`, so E5 must set `congestion_level` to `instr=0` itself |
| R1.15 | `instances.planted_variant` | verified | Confirmed by the team 2026-12-01 (PROJECT.md 10.1): section quotas come from the base instance restricted to the kept courses (dropped electives would otherwise leave quotas unfillable). Electives kept when rng.random() < 0.7 in course order; planted instances keep base disliked cells. A hidden-timetable greedy that fails 1,000 attempts skips the seed straight away |
| R1.16 | Report: data, instances, CSP, solvers, preferences, hill climbing | verified | `report/sections/r1.md` checked against merged code, including the R1.7 to R1.9 node-counting fix |
| R2.1 | `validator.validate` | verified | `Violation` is a frozen dataclass in validator.py. A pinned block off its pin is reported as H6, not DOMAIN. H1 skips pairs within one section (H3 covers them). An H2 clash between single-section courses in both streams is reported once, naming both streams. H4 is skipped while its blocks are missing (COMPLETE reports them). Solver C base Fall and Winter results validate clean |
| R2.2 | `metrics.flexibility` | verified | Counts core courses of the year only; an overlap between a `may_overlap` pair is not a clash (same reading as H2). Reuses `constraints.overlaps`. Base Fall and Winter Solver C results give totals 4 and 64 |
| R2.3 | `reference.reference_instance` | verified | Built from `build_term`, so streams, may_overlap and disliked cells match base; courses without real times are dropped and leave their streams. Fall has 0 violations; Winter has one H2 (CS2209 and CS2211 block 0, Fri 9:30), reported once across Y2-A and Y2-B. Flexibility: Fall 2/2 and 4/4, Winter 2/2 and 0/1 |
| R2.4 | Solver check | verified | `SolverOutputTest` in tests/test_validator.py: Solvers A, B and C on base Fall and Winter (Winter pinned from Fall Solver C) and 30 small generated terms, capped at 20,000 nodes. Every returned timetable has zero violations; no problems for R1. Note for E2: with CS4490Z pinned (Fall C gives Mon 10:30; the real Mon 8:30 behaves the same), base Winter Solver A hits LIMIT at 1,000,000 nodes, about 7 s per run, because the fixed order reaches the pinned thesis after every 4000-level elective. B and C solve it in 147 nodes |
| R2.5 | Hill climbing and instance check | verified | `HillClimbAndPlantedOutputTest` in tests/test_validator.py. Hill climbing (10 restarts) on base Fall and Winter (Winter pinned from Fall Solver C) validates clean and reaches penalty 0. Solver C solves planted dev seeds 0 to 19 in both terms (40 instances, none skipped) with zero violations. No problems for R1 |
| R2.6 | `experiments.py` | verified | Dry runs on 5 dev seeds complete for E1 to E6 with zero validator violations (E5 took 11 min, so about 2 h for the 50 test seeds). Optional `--seeds N` flag added for dry runs; the documented command is unchanged. Repeats: runtime is the median of 3 and the other fields come from the median-runtime repeat; differing node counts are logged as errors unless a repeat hit LIMIT (a time limit can stop repeats at different nodes). E3 rows use solver `hill_climb`, run once, and keep Solver C's status when it fails. E4 reruns E2 and E3 because CSVs hold no timetables. E5 runs grid=10 once and writes it again as instr=0. E6 has a `western` row (penalty_final only) and a `hill_climb` row per term |
| R2.7 | `plots.py` | verified | `python -m src.plots --results results/ --out report/figures/` draws e1_nodes, e3_penalty, e5_grid, e5_instructors and e6_reference from the CSVs; a missing CSV skips its figure with a warning. Needs matplotlib (tested with 3.11.2), the one allowed dependency; tests/test_plots.py skips without it. For R4: README setup should say `pip install matplotlib` |
| R2.8 | Spec review of R1 code | verified | Reviewed constraints.py, solvers.py, penalty.py and local_search.py at a26c9e0 against sections 6 to 8: conflict order and instructor-before-may_overlap (8.1), H4 timing and early failure (8.2), value order and seeded shuffle, tie rule, MRV counting without H4, forward-checking restore, node and backtrack counting and limits (8.3 to 8.6), S1 to S4 and MoveScorer locality (7), restarts, steepest-descent tie order and legality (8.7). No problems found; nothing reopened. Rerun if R1 changes these modules |
| R2.9 | Report: validation, metrics, setup, E4, E6 | verified | `report/sections/r2.md`. E6 and the base rows of E4 use seed 1000, so their numbers are final as merged; planted E4 flexibility is left for the R3.4 test run. Finding for the report: all 15 of our Winter E6 penalty comes from the pinned thesis at Mon 8:30 (S2 9, S1 6), and Western's Winter timetable carries the same 15. Loop stopped 2026-12-01: every R2 step done |
| R3.1 | Step checks on a fresh clone | done | Verified R1.1 to R1.16, R2.1 to R2.9, and R4.1 on a fresh clone at fdc519d (264 unit tests pass in 38.7 s, E1 to E6 5-dev-seed dry runs pass, plots.py builds all 5 figures). R4.4 left done (black not installed in this Python 3.13.5 environment) |
| R3.2 | Data spot check | blocked | Needs `western_cs_offerings_2025_26.xlsx` locally to compare 10 courses; `data/western_courses.json` matches PROJECT.md section 3 tables, and `docs/` has no decision log yet (R4.3) |
| R3.3 | Timing check | todo | Needs R2.6 |
| R3.4 | Full runs E1 to E6 | todo | Needs code freeze |
| R3.5 | Sanity checks | todo | Needs R3.4 |
| R3.6 | Figure checks | todo | Needs R2.7 and R3.4 |
| R3.7 | Report: results and failure analysis | todo | |
| R4.1 | Repository skeleton | verified | Provided in the starter repo |
| R4.2 | Report skeleton | todo | |
| R4.3 | `docs/` logs | todo | Ongoing |
| R4.4 | `README.md` | done | Every command checked on a fresh clone (commit fc89d7a, Python 3.14.0, Black 26.10.1, matplotlib 3.11.2): tests pass, Black clean, practice run of E1 to E6 on dev seeds 0 and 1 and the figures complete. Practice outputs go to `practice/`, now in .gitignore |
| R4.5 | Reproducibility appendix | todo | |
| R4.6 | Final report | todo | |
