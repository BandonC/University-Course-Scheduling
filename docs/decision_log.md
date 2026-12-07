# Decision Log

R3 verification and timing entries recorded per `PROJECT.md` section 13.3.

## 2026-12-03 - R3.2 Data spot check

- **Checked:** Compared 10 courses (`CS1026`, `CS1027`, `CS1037`, `CS2208`, `CS2209`, `CS2210`, `CS2211`, `CS3305`, `CS3388`, `CS4490Z`) across Fall 2025 and Winter 2026 in `data/western_courses.json` against the local offerings spreadsheet (`western_cs_offerings_2025_26.xlsx`, 63 total rows, 56 included rows, 30 distinct instructors assigned `I01` to `I30` alphabetically) and `PROJECT.md` section 3 tables.
- **Findings:**
  - `CS1026`, `CS1027`, `CS1037`, `CS2208`, `CS2209`, `CS2210`, `CS2211`, `CS3305`, `CS3388`, and `CS4490Z` match the sheet and section 3 on term availability, section counts, anonymized instructor assignments (including `CS1026` Winter co-teaching and `CS1027` Winter's three listed sections), block shapes (longest block first, `CS2208` default `[2, 1]` from missing outline times, `CS3388` single 3h evening `19.0`, `CS4490Z` single 1h `Mon 8.5`), and real lecture times.
  - `CS4490Z` is recorded in the sheet under `Full year 2025-26` (`Mon 8:30-9:30`, `I23`) and represented in `data/western_courses.json` under both `Fall 2025` and `Winter 2026` as a `full_year` course (section 3.3).
  - Winter 2026 `CS2209` and `CS2211` each list one section in the sheet and both meet `Fri 9:30-11:30`, confirming the source data behind the expected E6 Winter H2 violation.
- **Outcome:** Spot check passed; zero mismatches found.

## 2026-12-03 - R3.3 Timing check

- **Measured run:** `python -m src.experiments --experiment E1 --split dev --seeds 10 --out practice/` (seeds `0` to `9`, 20 planted instances, 60 rows, `git_commit` `70fd1e9`, zero validator violations).
- **Observed runtime:** `131.788 s` (~2.20 min). Five of the ten Winter instances (`seeds` 4, 6, 7, 8, 9) hit the 1,000,000-node / 10 s `LIMIT` under Solver A (`basic`, ~7.8 to 10.0 s per repeat across 3 repeats), while `mrv` and `mrv_fc` solved all 20 instances (`4.0` to `104.3 ms`).
- **Full test-split estimate:**
  - `E1` (200 test seeds, 20x the 10-seed dev sample): ~44 min (about 30 to 60 min depending on how often Solver A hits `LIMIT` on Winter seeds; worst-case upper bound if all 200 Winter seeds hit the 10 s limit is ~100 min).
  - Remaining experiments (scaled from the `R3.1` 5-dev-seed dry runs on this machine): `E2` ~0.5 min, `E6` ~0.1 min, `E3` ~25 to 35 min, `E4` ~25 to 35 min, `E5` (50 congested test seeds, 10x the 12.7 min 5-seed dry run) ~127 min (~2.1 h).
  - Combined sequential `E1` to `E6` test-split estimate: ~3.5 to 4 hours.

## 2026-12-03 - R3.5 Sanity checks on full test-split results (`git_commit` `70fd1e9`)

- **Sanity checks verified:**
  1. **Solver C vs. Solver A nodes:** Solver C (`mrv_fc`) used strictly fewer nodes than Solver A (`basic`) on 378/400 instances in `E1` (17 equal, 5 greater in Fall), 2/2 in `E2`, and 596/700 in `E5` (29 equal, 75 greater under Fall congestion). Combined `E1` median nodes across both terms dropped from `393.0` (`basic`) to `139.0` (`mrv_fc`), a `64.63%` reduction (surpassing the 20% target), with zero validator failures across all solved runs.
  2. **Hill climbing monotonicity:** `penalty_final <= penalty_initial` held on every climbed row (`401/401` in `E3`, `401/401` in `E4`, `2/2` in `E6`); zero penalty increases occurred.
  3. **E6 Winter reference overlap:** `E6.csv` reports `0` violations for Fall `western`, `1` violation for Winter `western` (confirmed as `H2` between `CS2209` and `CS2211` in `Y2-A, Y2-B`), `0/1` Year 2 flexibility for Winter `western`, and `0` violations for both `hill_climb` rows.
  4. **Flexibility totals:** Every solved row in `E1` to `E5` reports `flex_y1` out of `4` and `flex_y2` out of `64` (`E6` uses real section counts: Fall `2` and `4`, Winter `2` and `1`).
- **Notable and unexpected observations:**
  - **One planted Winter seed hit `LIMIT` under MRV and MRV+FC:** `planted-W26-1178` reached `LIMIT` for all three solvers (`basic`: `1,000,000` nodes; `mrv`: `236,415` nodes at `10,000.451 ms`; `mrv_fc`: `1,000,000` nodes in `6,590.267 ms`). In `E3` and `E4`, hill climbing skipped this instance as specified (`399/400` planted climbed).
  - **Identical node counts between Solver B (`mrv`) and Solver C (`mrv_fc`):** Across all `399` mutually solved `E1` instances and all mutually solved `E5` instances, `mrv` and `mrv_fc` visited identical node and backtrack counts (`0` differences), because `mrv_fc` counts a node before forward checking detects an empty domain while `mrv` selects that same zero-consistent-value block next. Forward checking reduced runtime by maintaining pruned domains instead of rescanning full domains (`17.16x` median speedup in `E1`, `17.74x` in `E5`).
  - **E5 `LIMIT` threshold and congestion effects:** Neither `mrv` nor `mrv_fc` crossed the `> 10%` `LIMIT` threshold at any tested level (`0.0%` at `grid=10`, `grid=8`, `grid=7`, `instr=0`, `instr=40`; `6.0%` at `grid=5` from 6 Fall runs; `2.0%` at `instr=20` from 2 Fall runs), and `0` runs proved `INFEASIBLE`. Solver A (`basic`) exceeded `10%` immediately at baseline (`50.0%` `LIMIT` at `grid=10` and `instr=0` because Winter's pinned thesis follows 4000-level electives in fixed order), yet paradoxically resolved more Winter runs as congestion increased (`3/50` at `grid=8`, `5/50` at `grid=7` and `grid=5`, `13/50` at `instr=20`, `15/50` at `instr=40`) when congestion forced Fall Solver C to place `CS4490Z` away from the earliest fixed-order elective slots.
  - **Non-zero Winter final penalties in E3:** `20/199` solved Winter planted instances in `E3` ended with non-zero penalty (`16` with `9` all in `S2`, `4` with `6` all in `S1`) because `CS4490Z` is pinned (H6) to its Fall Solver C slot (`8:30` or an instructor-disliked cell) and cannot relocate during hill climbing.

## Team design decisions (R4.3, collected from `PROJECT.md` and `docs/progress.md`)

- **Malformed course data (R1.2):** the loader raises `ValueError` for each case listed in `PROJECT.md` 13.1 item 2, such as duplicate course codes, unknown courses in the option group, blocks over 3 hours, and real times that do not match a course's block shape. Each case has one failing test.
- **Value order (R1.4, `PROJECT.md` 8.2):** every daytime value first, Monday to Friday and earliest start first, then the five evening values.
- **Base instances (R1.3):** built with split `none`; the seed only generates disliked cells.
- **Winter CS1027 instructors (R1.3):** CS1027 lists three sections in Winter; our two sections take the instructors of the first two listed sections.
- **Node counting (2026-12-01, R1.7 to R1.9):** a value rejected by the H4 check counts as a node and a backtrack, and in Solver C a value that empties a domain does too. This made Solvers B and C report identical node counts.
- **Congested instances (2026-12-01, R1.14):** the number of instructors removed is rounded down, and a merged instructor keeps the surviving ID's disliked cells.
- **Planted instances (2026-12-01, R1.15):** section quotas come from the base term restricted to the kept courses; electives are kept when `rng.random() < 0.7` in course order.
- **Results commit (R3.4):** final results come from commit `70fd1e9`, committed in `7d0907d` and tagged `final-results`.
