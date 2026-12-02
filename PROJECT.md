## 1. What we are building

A Python program that builds weekly lecture timetables for Western's Honours Specialization in Computer Science, all four years, for Fall 2025 and Winter 2026. The program decides when every lecture block meets so that no hard rule is broken, then improves the timetable to satisfy preferences.

Scheduling is treated as a **Constraint Satisfaction Problem (CSP)** (Week 4: Constraint Satisfaction and Local Search). The timetable is built from requirements. The real 2025-26 lecture times are not given to the solver; they are only used as a reference to compare against.

### Research questions
1. How much do **MRV** and **MRV plus forward checking** reduce search effort compared with **basic backtracking**?
2. How much does **hill climbing** reduce the preference penalty once a valid timetable exists?
3. How do the solvers behave as the problem gets more congested (fewer timeslots, busier instructors)?
4. How does our timetable compare with Western's real 2025-26 timetable on the same rules and preferences?

---

## 2. Scope

### Included
- CS courses in the Honours Specialization in Computer Science, years 1 to 4.
- Two terms, Fall 2025 and Winter 2026, scheduled as two separate timetables.
- Lecture blocks only, using each course's real block shape (for example one 2-hour block plus one 1-hour block).
- Two sections per course for 1st- and 2nd-year courses, one section for 3rd- and 4th-year courses, in each term the course is offered.
- Real instructors from the 2025-26 offerings, anonymized as IDs.
- Hard constraints, soft constraints (preferences), three complete solvers, hill climbing, an independent validator, a student flexibility metric and a comparison with Western's real timetable.

### Not included
- Rooms, room capacity and room assignment.
- Breadth requirements.
- Non-CS courses (Calculus, Math, Writing, Statistics).
- Labs and tutorials.
- Individual student registration or individual student preferences.
- Seat capacity or enrollment numbers.
- Graphical interfaces.
- Any LLM or external API calls in the program.
- Solvers or algorithms beyond those in section 8.

---

## 3. Data

### 3.1 Sources
- **Course offerings:** `western_cs_offerings_2025_26.xlsx`. One row per course offering with term, section, instructor, real lecture times, Honours role and notes.
- **Program requirements:** Western Academic Calendar, Honours Specialization in Computer Science module and its course pages. Used for required courses, option groups, lecture hours, prerequisites and antirequisites.

### 3.2 Data file
The course data is in `data/western_courses.json` (structure in section 12.2), already converted from the offerings sheet and checked against sections 3.3 to 3.7. Treat it as fixed input.

**Instructor IDs:**
- Co-taught entries are split on "/" into separate people.
- All 30 distinct instructors across both terms get IDs `I01` to `I30`, assigned in alphabetical order of the name as written in the sheet.
- The name-to-ID mapping stays local and is **not** committed to the repository.

### 3.3 Course selection rules
- **Core courses:**
  - Year 1: CS1020, CS1026.
  - Year 2: CS2208, CS2209, CS2210, CS2211, CS2212, CS2214.
  - Year 3: CS3305, CS3307, CS3331, CS3340, CS3342, CS3350 (each in the terms it is offered).
  - Year 4: CS4490Z (thesis).
- **Option group:** CS1027 or CS1037 (Year 1, "choose one").
- **Electives:** every other 3000- and 4000-level CS course in the offerings sheet.
- **Excluded:** CS3319, CS4402, CS4475 and CS4478 have no regular lecture times; CS4470Y and CS4480Y are minor-only.
- CS4490Z is a full-year course. It is scheduled in Fall and keeps the same time in Winter.
- A course's year is the first digit of its number (CS2210 is Year 2).

### 3.4 Sections and instructors
- 1000- and 2000-level courses get **2 sections per term**. 3000- and 4000-level courses get **1 section**.
- Instructors mirror the offerings sheet:
  - If the sheet lists separate sections, section 1 and section 2 take the instructors of the first two listed sections.
  - If the sheet lists one instructor, that instructor teaches both sections.
  - If a section is co-taught (two instructors listed with "/"), both instructors are assigned to it and both are busy whenever it meets.

### 3.5 Block shapes
Each course keeps its real block shape:
- **Default 2h + 1h:** used when the real times are missing (CS2208, CS3331, CS3340, CS3342, CS4433, CS4481, CS4482). It is the most common real pattern, used by 38 of the 50 offerings with listed times. The calendar lists 3 lecture hours for every one of these courses, which matches.
- **Single 3h block:** CS3377, CS3388, CS4458, CS4471, CS4472, CS4473, CS4474.
- **Single 2h block:** CS4446, CS4463.
- **Single 1h block:** CS4490Z.
- **Everything else:** 2h + 1h.

`block_lengths` is stored longest first, so block 0 is always the longest block (for example `[2, 1]`). Every section of a course has the same shape.

Shapes follow the 2025-26 lecture times, not the calendar's listed hours. Two courses differ: the calendar lists 2 lecture hours for CS2212 (real: 2h + 1h) and 3 lecture hours for CS4490Z (real: 1h). Keep the real shapes.

### 3.6 Course tables

**Fall 2025** (25 courses, 65 blocks, 20 instructors)

| Year | Core | Option group | Electives |
|---|---|---|---|
| 1 | CS1020, CS1026 (2 sections each) | CS1027, CS1037 (2 sections each) | none |
| 2 | CS2208, CS2209, CS2210, CS2211, CS2212, CS2214 (2 sections each) | none | none |
| 3 | CS3305, CS3307, CS3331, CS3342 | none | CS3346, CS3357 |
| 4 | CS4490Z | none | CS4411, CS4446, CS4451, CS4463, CS4471, CS4472, CS4481, CS4482 |

**Winter 2026** (26 courses, 64 blocks, 21 instructors)

| Year | Core | Option group | Electives |
|---|---|---|---|
| 1 | CS1020, CS1026 (2 sections each) | CS1027 (2 sections) | none |
| 2 | CS2208, CS2209, CS2210, CS2211, CS2212, CS2214 (2 sections each) | none | none |
| 3 | CS3305, CS3307, CS3340, CS3350 | none | CS3346, CS3377, CS3388 |
| 4 | CS4490Z (time fixed from Fall) | none | CS4417, CS4433, CS4452, CS4453, CS4458, CS4459, CS4473, CS4474, CS4483 |

### 3.7 Prerequisites and antirequisites
Only courses in the dataset are listed. Math, Calculus, Data Science, Engineering Science, Software Engineering, ECE and AISE courses are omitted. No course in the dataset lists a corequisite.

**Core and option courses**

| Course | Prerequisites in the dataset | Antirequisites in the dataset |
|---|---|---|
| CS1020 | none | none |
| CS1026 | none | none |
| CS1027 | CS1026 (or CS1025, outside the dataset) | CS1037 |
| CS1037 | none | CS1027 |
| CS2208 | CS1027 or CS1037; and CS1020 | none |
| CS2209 | CS1027 or CS1037; and CS1020 | none |
| CS2210 | CS1027 or CS1037 | none |
| CS2211 | CS1027 or CS1037 | none |
| CS2212 | CS2210 and CS2211 | none |
| CS2214 | CS1027 or CS1037; and CS1020 | none |
| CS3305 | CS2208 and CS2211 | none |
| CS3307 | CS2212 | none |
| CS3331 | CS2214 | none |
| CS3340 | CS2210, CS2211 and CS2214 | none |
| CS3342 | CS2211 | none |
| CS3350 | CS2208, CS2209, CS2210 and CS2211 | none |
| CS4490Z | 2.0 courses from CS3305, CS3307, CS3331, CS3340, CS3342, CS3350 | none (CS4470Y and CS4480Y are excluded) |

**Electives**

| Course | Prerequisites in the dataset | Antirequisites in the dataset |
|---|---|---|
| CS3346 | CS2210 and CS2211; and CS2209 | none |
| CS3357 | CS2210 and CS2211 | none |
| CS3377 | none (registration in year 3 or 4 of a CS module) | none |
| CS3388 | CS2211 | none |
| CS4411 | none (CS3319, which is not scheduled) | none |
| CS4417 | none (CS3319, which is not scheduled) | none |
| CS4433 | 2.0 courses from CS3305, CS3307, CS3331, CS3340, CS3342, CS3350 | none |
| CS4446 | CS3340 | none |
| CS4451 | none | none |
| CS4452 | none | none |
| CS4453 | none | none |
| CS4458 | CS3305 and CS3357 | none |
| CS4459 | CS3305 or CS3357 | none |
| CS4463 | CS3331 and CS3340 | none |
| CS4471 | CS3307 | none |
| CS4472 | CS3307 | none |
| CS4473 | CS3307 | none |
| CS4474 | CS3307 | none |
| CS4481 | CS3305, CS3307 or CS3342 | none |
| CS4482 | CS3305, CS3307 and CS3340 | none |
| CS4483 | CS3307 | none |

**`may_overlap` pairs.** A relationship only affects scheduling when both courses meet in the same stream (H2) or are an option course and a core course of its stream (H4). Prerequisites that point to an earlier year never matter, because different years are in different streams. Electives belong to no stream, so the elective table has no effect on any rule; it is recorded for completeness. That leaves:

| Pair | Relationship | Effect |
|---|---|---|
| CS1026, CS1027 | CS1026 is a prerequisite of CS1027 | Under H4, CS1027 only has to avoid CS1020 |
| CS2210, CS2212 | CS2210 is a prerequisite of CS2212 | May overlap within a Year 2 stream |
| CS2211, CS2212 | CS2211 is a prerequisite of CS2212 | May overlap within a Year 2 stream |

CS1027 and CS1037 are antirequisites, but both are option courses in the same group, so the pair has no effect on any rule.

---

## 4. Time model

- **Days:** Mon, Tue, Wed, Thu, Fri.
- **Daytime start times:** hourly at half past the hour, so 8:30, 9:30, ..., 5:30 p.m. That is 10 start times, stored in `Instance.day_starts` as `(8.5, 9.5, ..., 17.5)`.
- **Daytime rule:** a block of length L may use start s only if s is in `day_starts` and s + L <= 18.5, so it ends by 6:30 p.m. For example, a 2h block can start between 8:30 and 4:30.
- **Evening:** 3-hour blocks may also start at 7:00 p.m. (19.0, ending 10:00 p.m.). No other block length may use evenings. The evening start is not part of `day_starts`, and congestion never removes it.
- **Full-grid domain sizes:** a 1h block has 50 values (5 days x 10 starts), a 2h block has 45 (5 x 9), and a 3h block has 45 (5 x 8 daytime + 5 evening).
- Times are stored as decimal hours: 8:30 = 8.5, 7:00 p.m. = 19.0.
- **Overlap:** two blocks overlap if they are on the same day and their time intervals intersect. Back-to-back blocks (one ends at 10:30, the next starts at 10:30) do not overlap.

---

## 5. CSP formulation

- **Variable:** one lecture block of one section of one course. For example, CS2210 section 1 has block 0 (2h) and block 1 (1h). In Fall that gives 65 variables, and in Winter 64.
- **Domain:** every valid `(day, start)` for that block's length (section 4). A pinned block has a domain of exactly its pinned value, even if that value is not otherwise in the grid (for example after congestion removes start times).
- **Assignment:** a mapping from block to `(day, start)`. It is complete when every block has a value.
- **Priority:** core courses (including the thesis) = 3, option-group courses = 2, electives = 1. Every block inherits its course's priority.

### 5.1 Streams
Streams model which classes a group of students takes together. They exist per term.

| Stream | Members |
|---|---|
| Y1-A | Section 1 of each Year 1 core course |
| Y1-B | Section 2 of each Year 1 core course |
| Y2-A | Section 1 of each Year 2 core course |
| Y2-B | Section 2 of each Year 2 core course |
| Y3 | Each Year 3 core course offered that term |
| Y4 | CS4490Z |

Each option group is checked per stream. Section 1 of each option course belongs to Y1-A's option group, and section 2 belongs to Y1-B's.

Electives belong to no stream. They are constrained only by H1 and H3, plus H5 for 4000-level electives.

---

## 6. Hard constraints

A timetable is valid only if it satisfies all of these.

**H1. Instructor clash.** Two blocks that share any instructor cannot overlap.
- *Why:* one person cannot teach two classes at once.
- *Example:* if I07 teaches CS2211 and CS3305, no CS2211 block can overlap a CS3305 block.
- *Notes:*
  - Applies to all classes, core and elective, including two sections of the same course taught by one person.
  - Applies to `may_overlap` pairs too.

**H2. Stream clash.** Two blocks of **different** courses in the same stream cannot overlap, unless the course pair is in `may_overlap`.
- *Why:* students in that stream must be able to attend all their core courses.
- *Example:* in Y2-A, no CS2208 section 1 block can overlap a CS2210 section 1 block. A CS2208 section 1 block may overlap a CS2210 section 2 block, because those are in different streams.

**H3. Different days.** Two blocks of the same section cannot be on the same day.
- *Why:* a lecture's 2h and 1h blocks are meant to be on separate days.
- *Example:* if CS3305's 2h block is on Monday, its 1h block cannot be on Monday.

**H4. Option group availability.** In each stream that has an option group, at least one option section in that stream must have **every** one of its blocks clear of every core block in the stream. Core blocks of courses that form a `may_overlap` pair with the option course are ignored.
- *Why:* students must have at least one option they can fit around their core.
- *Example:* in Y1-A in Fall, either CS1027 section 1 must avoid every CS1020 section 1 block (it may overlap CS1026, its prerequisite), or CS1037 section 1 must avoid every CS1020 section 1 and CS1026 section 1 block. In Winter only CS1027 is offered, so CS1027 section 1 must avoid CS1020 section 1.
- *Note:* this constraint involves many blocks at once, so it is checked differently (section 8.2).

**H5. Thesis protection.** No 4000-level elective block may overlap the CS4490Z block.
- *Why:* 4th-year students must be able to take electives alongside the thesis.

**H6. Full-year pin.** In Winter, CS4490Z is pinned to the slot it received in Fall.
- *Why:* a full-year course meets at the same time all year.
- *Where the pin comes from:*
  1. The Fall Solver C result for the same family, seed and congestion level.
  2. If that run did not return `SOLVED`, Western's real slot, Mon 8:30.
  3. The reference instance always uses the real slot, Mon 8:30.

### 6.1 Allowed overlaps (`may_overlap`)
- **Prerequisite pairs:** students finish the prerequisite before taking the course, so the two never appear in one student's term.
- **Antirequisite pairs:** a student cannot take both.
- These relax H2 and H4 only. H1, H3, H5 and H6 always apply.

---

## 7. Soft constraints (preferences)

A preference never makes a timetable invalid. Each broken preference adds to a penalty score, and **lower is better**.

| ID | Preference | Penalty |
|---|---|---|
| S1 | A block covers a one-hour cell its instructor dislikes | 2 x priority, per block |
| S2 | A core block starts at 8:30 | 3 x priority, per block |
| S3 | Two blocks of the same section fall on adjacent weekdays (for example Mon and Tue) | 2 x priority, per pair |
| S4 | A gap of more than 2 hours between consecutive core blocks of one stream on one day | 1, per gap |

- **S1 cells:**
  - **Generation:** from the instance seed, each instructor (in ID order) draws a count from 1 to 3, then that many distinct cells from the 50 daytime cells. A cell is `(day, start)` with start in 8.5 to 17.5 and covers one hour.
  - **Coverage:** a block covers a cell if they are on the same day and the cell's hour lies inside the block's interval. A 2h block starting at 9.5 covers the 9.5 and 10.5 cells. Evening blocks cover no cells.
  - **Penalty:** a block is penalized once per covered disliked cell, and a co-taught block once per instructor who dislikes the cell.
- **S4 gaps:** for each stream and day, sort that stream's core blocks by start time. For each consecutive pair, `gap = next_start - previous_end`. Add 1 for every gap over 2 hours.
- **Weights:** all weights live in one constant in `penalty.py`.
- **Breakdown:** the penalty is always reported as a total plus a breakdown by S1 to S4.

---

## 8. Algorithms

### 8.1 Conflict list (precomputed)
Before search, record for every pair of blocks whether and how they conflict:
- `different_day`: same section (H3).
- `no_overlap`: H1, H2 or H5 applies.
- No entry: the pair is unconstrained.

Check each pair in this order: same section, then shared instructor, then H2 stream rule, then H5 thesis rule. Instructor is checked before `may_overlap`, so prerequisite pairs with a shared instructor still cannot overlap.

### 8.2 Shared solver rules
- **Value order:** every daytime value first, ordered by day (Mon to Fri) and then earliest start. The five evening values (3h blocks only) come after all daytime values, Mon to Fri. For example, Fri 15:30 is tried before Mon 19:00. A pinned block has only its pin. The same order is used by all three solvers, so differences come only from variable ordering and propagation.
- **Consistency check:** a value is consistent if it does not clash with any already-assigned neighbour in the conflict list.
- **H4 check:** run H4 for a stream's option group as soon as all of that stream's core blocks and option blocks are assigned. Also fail early once every option section in the group is fully assigned and none is clear.
- **H6:** handled by the pinned block's single-value domain.

### 8.3 Solver A: basic backtracking (baseline)
- **Variable order:** fixed, sorted by `(course, section, block index)`.
- **Search:** try values in value order, recurse on a consistent value, undo on failure.

### 8.4 Solver B: backtracking with MRV
- **Variable choice:** the unassigned block with the fewest consistent values given the current assignment, computed on demand. "Consistent" here means pairwise consistent with the conflict list. H4 is not used for counting.
- **Tie rule:**
  1. Higher priority.
  2. Longer block.
  3. More conflict-list neighbours.
  4. `(course, section, block index)`.

### 8.5 Solver C: MRV plus forward checking
- **Domains:** a current domain is kept for every unassigned block.
- **Pruning:** after assigning a block, every value that now clashes is removed from each unassigned neighbour. For `no_overlap`, that means same-day values whose interval intersects; for `different_day`, any same-day value.
- **Dead ends:** if any domain becomes empty, undo and try the next value.
- **Undo:** exactly the removed values are restored on backtrack, tracked per assignment.
- **Variable choice:** the smallest current domain, using Solver B's tie rule.

### 8.6 Limits, statuses and counting
- **Limits:** 1,000,000 nodes or 10 seconds per run, whichever comes first. Both are configurable.
- **Statuses:**
  - `SOLVED`: a complete valid assignment was found.
  - `INFEASIBLE`: the search space was exhausted. This is a proof that no valid timetable exists.
  - `LIMIT`: the node or time limit was reached first.
- **Node:** one value that passes the pairwise consistency check and is assigned. It counts even if H4 or forward checking then rejects it and it is undone straight away, so every solver's pruning work is visible. Every solver counts it the same way.
- **Backtrack:** one undo of an assignment, including an undo straight after an H4 or forward-checking failure.
- Solvers report outcomes through the status and never raise for infeasible or limit cases.

### 8.7 Hill climbing
- **Start:** a valid timetable from Solver C.
- **Move:** relocate one block to another value in its domain. A move is legal only if every hard constraint still holds. Check legality with the `constraints.py` helpers (conflict list plus H4), not the validator.
- **Steepest descent:** evaluate all legal moves and take the one with the largest penalty decrease. Break ties by `(course, section, block index, value order)`.
- **Stop:** when no legal move lowers the penalty.
- **Restarts:** 10 by default.
  - Restart 0 starts from Solver C with the normal value order.
  - Restart r (r >= 1) starts from Solver C with the value order shuffled by `random.Random(seed * 1000 + r)`.
  - Keep the best final timetable, with ties going to the lower restart number. Record each restart's starting and final penalty.
  - A restart whose Solver C run does not return `SOLVED` is skipped and recorded as skipped.
- **Reported penalties:** `penalty_initial` is restart 0's starting penalty. `penalty_final` is the best final penalty across all restarts.
- **Limits:** hill climbing never runs if Solver C did not return `SOLVED`, and it cannot prove infeasibility.

### 8.8 Validator
- **Independence:** `validator.py` checks a complete assignment against H1 to H6 from scratch, using only the instance data. It must **not** import the conflict list, solvers or any solver helper.
- **Extra checks:**
  - `COMPLETE`: every block in the instance has a placement, and there are no unknown blocks.
  - `DOMAIN`: every placement is a valid value for its block (section 4, or the pinned value).
- **Output:** a list of violations (an empty list means valid). Each violation names the rule and the blocks involved.
- **Usage:** every timetable returned by any solver or by hill climbing is validated. A non-empty result is a bug and is recorded in the results.

---

## 9. Metrics

- **Search effort:**
  - Nodes and backtracks, which are deterministic for a given instance.
  - Runtime in milliseconds via `time.perf_counter_ns`, with the median of 3 repeats reported.
- **Status rates:** the share of instances `SOLVED`, `INFEASIBLE` and `LIMIT` for each solver.
- **Penalty:** total and S1 to S4 breakdown, before and after hill climbing.
- **Flexibility:**
  - **What it is:** for each term and for Years 1 and 2, the number of ways a student could pick one section of every core course with no overlaps between the chosen sections. `may_overlap` pairs are ignored.
  - **Ranges:** the total is the product of each core course's section count. In base, planted and congested instances, Year 1 has 2 core courses, so 2^2 = 4 combinations, and Year 2 has 6, so 2^6 = 64. In the reference instance, single-section courses contribute a factor of 1.
  - **What streams guarantee:** at least 2 combinations always work (all section 1s and all section 2s).
  - **Reporting:** report `clash_free / total`.
- **Validator failures:** expected to be zero.

---

## 10. Instances

### 10.1 Families
- **Base:**
  - **What it is:** the two real terms (Fall 2025 and Winter 2026), built from `data/western_courses.json` with the rules in section 3.
  - **Seed role:** the seed only generates instructor disliked cells.
- **Planted:**
  - **Courses:** from the base term, keep every core and option course, and keep each elective with probability 0.7.
  - **Hidden timetable:** build a random timetable that satisfies H2 to H6, using a randomized greedy: place blocks in random order at a random valid value, and start over on a dead end. Allow up to 1,000 attempts.
  - **Instructors:**
    - Reassign instructors so each one teaches the same number of sections as they teach among the kept courses of the base instance, and no instructor has two overlapping blocks in the hidden timetable. This guarantees H1.
    - A co-taught section keeps its number of instructors and counts toward each of them.
    - Use a randomized greedy: sections with more blocks first, choosing a random instructor with quota left and no overlap. Allow up to 1,000 attempts, then rebuild the hidden timetable.
  - **Failure:** if 1,000 hidden timetables all fail, the seed is skipped and logged.
  - **Result:** discard the hidden timetable and mark `planted_feasible: true`. These instances are guaranteed solvable.
- **Congested:**
  - **Starting point:** the base term with real instructors.
  - **One dimension at a time:** vary either the grid or the instructors, never both.
  - **Grid levels:** keep 10, 8, 7 or 5 of the 10 daytime start times, chosen at random by seed. The evening start is never removed. The level string is `grid=10`, `grid=8`, and so on.
  - **Instructor levels:** remove 0%, 20% or 40% of the instructors, rounding the number removed down (a 20% cut of 21 removes 4). Repeatedly merge two randomly chosen instructors until the count is reached. The merged instructor keeps the surviving ID, teaches everything both taught, and keeps only the surviving ID's disliked cells. The level string is `instr=0`, `instr=20` or `instr=40`.
  - **Result:** these may be infeasible, so mark them `planted_feasible: false`.
- **Reference:**
  - **Structure:** Western's real timetable, using only courses with known times, their real section counts (at most 2, taking the first two listed) and real instructors.
  - **Placements:** each section's real blocks, converted to `(day, start)`. The longest real block maps to block 0.
  - **Single-section courses:** a Year 1 or Year 2 core course with only one real section belongs to both streams of its year. A single-section option course belongs to both Year 1 option groups.

### 10.2 Seeds and splits
- **Development:** seeds 0 to 99. Use them for debugging and for choosing anything tunable (restarts, limits, generator knobs).
- **Test:** seeds 1000 to 1199 for planted instances, and seeds 1000 to 1049 per congestion level. They are never used for tuning, and all reported results come from them.
- **Randomness:** always use `random.Random(seed)` objects, never the global `random` state.
- **Fixed seed:** base and reference instances use seed 1000, which only affects instructor disliked cells.
- **Term order:** Fall is solved before Winter for the same seed, so H6 can pin CS4490Z.
- **Instance IDs:** `<family>-<term>-<seed>` with term `F25` or `W26`, plus `-<level>` for congested. Examples: `planted-F25-1003`, `congested-W26-1012-grid=7`.

---

## 11. Experiments

| ID | Experiment | Instances | Output |
|---|---|---|---|
| E1 | Solver comparison: A, B, C | Planted, test split | Nodes, backtracks, runtime, statuses |
| E2 | Real terms | Base Fall and Winter | Same as E1 |
| E3 | Preference improvement | Base Fall and Winter and the planted instances of the chosen split: E3 runs its own Solver C start, then hill climbing. Restart 0 starts from the same Solver C timetable that E1 and E2 produce | Penalty before and after, with S1 to S4 breakdown |
| E4 | Student flexibility | Reruns E2 and E3, because the CSVs don't store timetables | Year 1 and Year 2 flexibility per term |
| E5 | Failure analysis | Congested, all levels | Share resolved (`SOLVED` or `INFEASIBLE`) within limits, median nodes, and the level where each solver starts hitting `LIMIT` |
| E6 | Western reference | Reference | Validator violations, penalty and flexibility of the real timetable, compared with our Solver C plus hill climbing result on the same structure |

**Notes**
- **Both terms:** every experiment runs Fall and Winter.
- **Repeats:** each solver run is repeated 3 times. Nodes and backtracks must match across repeats, and the median runtime is reported.
- **Success target for E1:** across all planted test runs in both terms, Solver C uses at least 20% fewer median nodes than Solver A, with zero validator failures. `LIMIT` runs count at the node count they reached.
- **E5 threshold:** a solver "starts hitting `LIMIT`" at the first level where more than 10% of its runs end in `LIMIT`.
- **Expected E6 finding:** Western's real Winter 2026 timetable has CS2209 and CS2211 both meeting Fri 9:30 to 11:30. The validator should flag this as an H2 violation, since both courses have a single real section and so belong to both Year 2 streams. That is the only violation of H1, H2, H3 or H5 in either real term among the sections with listed times, and every real placement fits the time grid in section 4.

### 11.1 Results CSV
One row per run, written to `results/<experiment>.csv`:

```
experiment,instance_id,family,term,seed,split,congestion_level,n_courses,n_blocks,n_instructors,planted_feasible,solver,status,nodes,backtracks,runtime_ms,penalty_initial,penalty_final,s1,s2,s3,s4,flex_y1,flex_y2,validator_violations,git_commit
```

- Leave a field empty when it doesn't apply. For example, the penalty fields are empty for a run without hill climbing.
- `s1` to `s4` are the breakdown of `penalty_final`.
- `flex_y1` and `flex_y2` are written as `clash_free/total`, for example `12/64`.
- `validator_violations` is the number of violations.
- `git_commit` is the output of `git rev-parse --short HEAD`, or empty if unavailable.

### 11.2 Figures
- **E1:** box plot of nodes per solver, one panel per term.
- **E3:** penalty before and after hill climbing, with the S1 to S4 breakdown.
- **E5:** share of runs resolved within limits per solver against congestion level, one plot for grid levels and one for instructor levels.
- **E6:** penalty breakdown and flexibility of Western's real timetable next to ours.

---

## 12. Code

### 12.1 Layout
```
data/western_courses.json
src/model.py          # dataclasses shared by every module
src/instances.py      # load data, build terms, planted and congested variants
src/constraints.py    # conflict list, overlap helpers, H4 check
src/solvers.py        # Solvers A, B, C
src/penalty.py        # S1 to S4 scoring and weights
src/local_search.py   # hill climbing with restarts
src/validator.py      # independent hard-constraint checker
src/metrics.py        # flexibility
src/reference.py      # Western's real timetable as an assignment
src/experiments.py    # runs E1 to E6, writes CSVs
src/plots.py          # matplotlib figures from CSVs
tests/                # unittest test modules, one per src module
results/              # result CSVs only; figures go to report/figures/
docs/                 # progress.md, decision log, meeting notes, contribution log
report/               # report source and figures
```

### 12.2 Data file shape
```json
{
  "courses": [
    {
      "code": "CS2210",
      "year": 2,
      "kind": "core",
      "block_lengths": [2, 1],
      "shape_source": "real",
      "offerings": {
        "Fall 2025": {
          "sections": [["I24"], ["I01"]],
          "real_times": [
            [["Tue", 15.5, 2], ["Thu", 15.5, 1]],
            [["Fri", 10.5, 2], ["Wed", 11.5, 1]]
          ]
        },
        "Winter 2026": {"sections": [["I14"]], "real_times": [[["Mon", 15.5, 2], ["Wed", 15.5, 1]]]}
      }
    }
  ],
  "option_groups": [{"id": "Y1-option", "year": 1, "courses": ["CS1027", "CS1037"]}],
  "full_year": ["CS4490Z"],
  "may_overlap": [
    {"courses": ["CS1026", "CS1027"], "reason": "prerequisite"},
    {"courses": ["CS2210", "CS2212"], "reason": "prerequisite"},
    {"courses": ["CS2211", "CS2212"], "reason": "prerequisite"}
  ]
}
```

- **`sections`:** the instructor IDs of every listed section, in listed order. CS1027 in Winter lists three sections. Section-count rules (section 3.4) are applied in `instances.py`, not in the data file.
- **`real_times`:** one list per listed section, each block as `[day, start, length]`, longest block first. It is `null` for the whole offering when no section has listed times.
- **`shape_source`:** `"real"` or `"default"`.
- **`may_overlap`:** exactly the three pairs in section 3.7.
- The example above is the real CS2210 entry from the data file.

### 12.3 Shared interfaces (`model.py`)
These are the contract between team members. Change them only after agreeing as a team.

```python
from dataclasses import dataclass, field
from typing import Literal

Status = Literal["SOLVED", "INFEASIBLE", "LIMIT"]


@dataclass(frozen=True)
class Placement:
    day: str  # "Mon" to "Fri"
    start: float  # decimal hours, 8.5 = 8:30


@dataclass(frozen=True)
class Block:
    course: str
    section: int  # 1 or 2
    index: int  # 0 for the first block of the section
    length: int  # hours


@dataclass(frozen=True)
class Section:
    course: str
    number: int
    instructors: frozenset[str]
    blocks: tuple[Block, ...]


@dataclass(frozen=True)
class Course:
    code: str
    year: int
    kind: Literal["core", "option", "elective"]
    priority: int
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class Stream:
    stream_id: str  # "Y1-A", "Y3", ...
    year: int
    core_sections: tuple[tuple[str, int], ...]  # (course, section)
    option_sections: tuple[tuple[str, int], ...]


@dataclass
class Instance:
    instance_id: str
    family: Literal["base", "planted", "congested", "reference"]
    term: Literal["Fall 2025", "Winter 2026"]
    seed: int
    split: Literal["dev", "test", "none"]
    courses: tuple[Course, ...]
    streams: tuple[Stream, ...]
    day_starts: tuple[float, ...]  # allowed daytime start times
    may_overlap: frozenset[frozenset[str]]  # unordered course pairs
    instructor_disliked: dict[str, frozenset[tuple[str, float]]]  # (day, hour start)
    pinned: dict[Block, Placement] = field(default_factory=dict)
    planted_feasible: bool | None = None
    congestion_level: str = ""


Assignment = dict[Block, Placement]


@dataclass
class SolverResult:
    status: Status
    assignment: Assignment | None
    nodes: int
    backtracks: int
    runtime_ms: float
```

### 12.4 Module functions
| Module | Function |
|---|---|
| `instances` | `load_course_data(path) -> dict` |
| `instances` | `build_term(course_data, term, seed, pinned=None) -> Instance` |
| `instances` | `planted_variant(base, seed) -> Instance \| None` (`None` means the seed was skipped) |
| `instances` | `congested_variant(base, seed, grid_starts=10, instructor_cut=0) -> Instance` (`instructor_cut` in percent) |
| `instances` | `domain(instance, block) -> tuple[Placement, ...]` |
| `constraints` | `overlaps(a, a_len, b, b_len) -> bool` |
| `constraints` | `build_conflicts(instance) -> dict[Block, dict[Block, str]]` |
| `constraints` | `option_group_ok(instance, assignment, stream) -> bool \| None` (`None` means not yet decidable) |
| `solvers` | `solve(instance, method, max_nodes=1_000_000, max_seconds=10.0, value_order_seed=None) -> SolverResult`, with `method` in `{"basic", "mrv", "mrv_fc"}` |
| `penalty` | `score(instance, assignment) -> PenaltyBreakdown` (fields `total, s1, s2, s3, s4`) |
| `local_search` | `hill_climb(instance, restarts=10, seed=0) -> HillClimbResult` (best assignment, best breakdown, per-restart start and end totals) |
| `validator` | `validate(instance, assignment) -> list[Violation]` (fields `rule, blocks, detail`) |
| `metrics` | `flexibility(instance, assignment, year) -> tuple[int, int]` (clash-free, total) |
| `reference` | `reference_instance(course_data, term, seed) -> tuple[Instance, Assignment]` |
| `experiments` | CLI: `python -m src.experiments --experiment E1 --split test --out results/`. `--split` is required for every experiment, even E2 and E6, which always use seed 1000. Optional: `--seeds N` runs only the first N seeds of the split (practice runs only, never for reported results); `--data PATH` reads a different course data file (default `data/western_courses.json`) |
| `plots` | CLI: `python -m src.plots --results results/ --out report/figures/` |

### 12.5 Environment and standards
- **Python:** 3.10 or newer; record the exact version used.
- **Libraries:** standard library only for everything except `plots.py`, which uses matplotlib. Tests use `unittest`. Propose any new dependency to the team first, with a reason.
- **Formatting:** Black.
- **Errors:** malformed input raises `ValueError` with a clear message. Solver outcomes go through `Status`. Use the `logging` module, with no `print` outside CLI output.
- **Naming:** use domain names (`block`, `section`, `stream`, `placement`, `instructor`), not `data`, `result` or `handler`.
- **Comments:** explain *why*, never *what*.
- **Scope:** build only what this file requires.
- Full coding rules for AI assistants are in `CLAUDE.md`.

---

## 13. Team tasks

The work is split into four roles. Two roles write code and two do not.

| Role | Focus | Writes code |
|---|---|---|
| R1: Search | Data loading, instances, constraints, the three solvers, preferences, hill climbing | Yes |
| R2: Evaluation | Validator, flexibility metric, reference timetable, integration checks, experiments, figures | Yes |
| R3: Testing and results | Checks finished steps, runs the full experiments, analyses results | No |
| R4: Documentation and report | Repository setup, docs, README, report | No |

**How the two coders work in tandem**
- R2 builds on R1's work. R1 never waits for R2, so R1 can work through every step on its own schedule.
- R2 has independent work to start with (the validator and the metric), then picks up R1's merged code as it lands.
- Coordination happens in `docs/progress.md`, not in meetings (sections 13.5 and 13.6).

Each role writes the report subsection for its own work. Steps are listed in build order, and each step says what must be true before it counts as done.

### 13.1 R1: Search
1. **`src/model.py`:** the dataclasses in section 12.3. Already in the repository with tests in `tests/test_model.py`.
2. **`instances.load_course_data`:** reads `data/western_courses.json`. *Done when:* malformed data raises `ValueError`, with one failing test per case. Malformed means any of:
   - a duplicate course code;
   - an unknown course in `option_groups`, `may_overlap` or `full_year`;
   - `block_lengths` not longest first, or containing a block over 3 hours;
   - a term name other than `Fall 2025` or `Winter 2026`;
   - a course with no offerings, or a term that no course is offered in;
   - a full-year course not offered in both terms;
   - an offering with an empty `sections` list;
   - non-null `real_times` whose length differs from `sections`, or whose blocks don't match `block_lengths`.
3. **`instances.build_term`:** applies the section rules (3.4), priorities (5), streams and option sections (5.1), `may_overlap`, `day_starts`, disliked cells (S1 in section 7) and `pinned`. *Done when:*
   - base Fall and Winter have 65 and 64 blocks and 20 and 21 instructors;
   - stream membership matches section 5.1;
   - Winter's Year 1 option group contains only CS1027;
   - the same seed gives an identical instance.
4. **`instances.domain`** (section 4). *Done when:* full-grid sizes are 50, 45 and 45 for 1h, 2h and 3h blocks, only 3h blocks get the evening value, and a pinned block returns exactly its pin.
5. **`constraints.overlaps` and `constraints.build_conflicts`** (section 8.1). *Done when:* tests cover each conflict kind, the `may_overlap` exemption, a shared instructor overriding `may_overlap`, and H5 pairs.
6. **`constraints.option_group_ok`** (H4, section 8.2). *Done when:* it returns `True` with one clear option, `False` when every option clashes, `None` while blocks are still unassigned, and ignores `may_overlap` core courses.
7. **Solver A, `basic`** (section 8.3), with node and backtrack counting and both limits (section 8.6). *Done when:* it solves a small hand-built instance, returns `INFEASIBLE` on a tiny infeasible instance, and returns `LIMIT` when `max_nodes` is very small.
8. **Solver B, `mrv`** (section 8.4), with the full tie rule. *Done when:* a test confirms the tie order, and Solver B agrees with Solver A on `SOLVED` or `INFEASIBLE` on small generated instances.
9. **Solver C, `mrv_fc`** (section 8.5). *Done when:* domains are restored exactly after backtracking, Solver C agrees with Solvers A and B on small generated instances, and it returns `SOLVED` on base Fall and Winter. If a base term does not solve, record why in the decision log.
10. **`value_order_seed`:** the shuffled value order used by hill climbing restarts. *Done when:* the same seed gives the same result, and node counts are identical across repeated runs.
11. **`penalty.score`:** S1 to S4, with all weights in one constant (section 7). *Done when:* each rule has a hand-built test with a known penalty, and the breakdown sums to the total.
12. **`local_search.hill_climb`** (section 8.7). *Done when:* it never returns a higher penalty than its start, its result still passes `build_conflicts` and `option_group_ok` checks, and it gives identical results for the same seed.
13. **Hill climbing speed:** evaluate each move by its change in penalty rather than rescoring the whole timetable. *Done when:* a 10-restart run on a base term finishes in under 5 minutes.
14. **`instances.congested_variant`** (section 10.1). *Done when:* each grid level keeps exactly 10, 8, 7 or 5 daytime starts and never removes the evening start, each instructor level reaches the exact instructor count, and results are identical for the same seed.
15. **`instances.planted_variant`** (section 10.1). *Done when:*
    - the hidden timetable passes `build_conflicts` and `option_group_ok` checks before it is discarded;
    - each instructor's section count matches the base instance;
    - a failing seed returns `None` and is logged;
    - the same seed gives an identical instance.
16. **Report section** in `report/sections/r1.md`: data and instance generation, CSP formulation, Solvers A to C, preferences and hill climbing. Can be drafted at any point from this file, and is finalized once R1.15 is `done` so it matches the merged code. *Done when:* every method in R1's steps is described, with no claims the code doesn't support.

### 13.2 R2: Evaluation
1. **`validator.validate`:** H1 to H6, `COMPLETE` and `DOMAIN` (section 8.8), written without importing `instances.py`, `constraints.py`, `solvers.py` or `local_search.py`. Needs only `model.py`, so it can start right away. *Done when:* there is one failing hand-built timetable per rule, a hand-built valid timetable passes, and a `may_overlap` pair that shares an instructor still fails H1.
2. **`metrics.flexibility`** (section 9). Needs only `model.py`. *Done when:* totals are 4 and 64 on base-style instances, and hand-built cases give the expected clash-free counts.
3. **`reference.reference_instance`** (section 10.1). Needs R1.3 and R1.4. Reuses `instances.py` code to build the instance rather than duplicating it. *Done when:* the Fall reference timetable has zero violations, the Winter one has only H2 violations, all between CS2209 and CS2211, and reference flexibility totals use the real section counts.
4. **Solver check:** run Solvers A, B and C on base Fall and Winter and a few small generated instances, and validate every result. Needs R1.9. *Done when:* every returned timetable has zero violations, or each problem is reported back to R1 (section 13.5).
5. **Hill climbing and instance check:** validate hill climbing results on base Fall and Winter, and Solver C results on 20 planted development instances. Needs R1.12 and R1.15. *Done when:* everything has zero violations, or each problem is reported back to R1.
6. **`experiments.py`:** E1 to E6 (section 11), the CSV format (11.1), 3 repeats per solver run, and Winter pins taken from Fall (H6).
   - **Build order:** E2 and E6 first (they need only the solvers and the reference), then E3 and E4 once R1.12 is done, then E1 and E5 once R1.14 and R1.15 are done.
   - *Done when:* every experiment completes a dry run on 5 development seeds.
7. **`plots.py`:** the figures in section 11.2. *Done when:* every figure regenerates from the CSVs with one command.
8. **Spec review:** read R1's merged code for `constraints.py`, `solvers.py`, `penalty.py` and `local_search.py` against sections 6 to 8. This is asynchronous and never blocks a merge. Report anything wrong back to R1.
9. **Report section** in `report/sections/r2.md`: validation, metrics, experimental setup, E4 and E6. Can be drafted at any point, and is finalized once R2.6 is `done`.

### 13.3 R3: Testing and results
1. **Step checks:** whenever a step is marked `done` in `docs/progress.md`, pull `main` on a fresh clone, run `python -m unittest discover -s tests`, and confirm each "Done when" item has a passing test. Mark the step `verified`, or reopen it with a note (section 13.6).
2. **Data spot check:** compare 10 courses in `data/western_courses.json` against the offerings sheet and the tables in section 3: sections, block shapes and real times. Record the result in the decision log.
3. **Timing check:** once R2.6 is done, run E1 on 10 development seeds and estimate the full test-split runtime. Record the estimate in the decision log.
4. **Full runs:** after every R1 and R2 code step is `verified`, run E1 to E6 on the test split. Never pass `--seeds`, so the whole test split runs. *Done when:* all CSVs are in `results/`, every row has a git commit, and every row reports zero validator violations except E6's Western reference rows, where the Winter row is expected to report the CS2209/CS2211 H2 violation. Then tag the results commit (`git tag final-results`).
5. **Sanity checks:**
   - Solver C rarely uses more nodes than Solver A.
   - Hill climbing never raises a penalty.
   - E6 flags the CS2209/CS2211 overlap in Winter.
   - The flexibility totals are 4 and 64.

   Record anything unexpected in the decision log.
6. **Figures:** check every figure against its CSV for correct labels, units and values.
7. **Report section** in `report/sections/r3.md`: results (E1 to E3, E5) and failure analysis.

### 13.4 R4: Documentation and report
1. **Repository skeleton:**
   - folders as in section 12.1;
   - a `tests/` package;
   - a `.gitignore` covering the instructor ID mapping, the offerings spreadsheet, `.env` and the `practice/` output folder;
   - a `README.md` stub.
   *Done when:* `python -m unittest discover -s tests` runs.
2. **Report skeleton:** the outline in section 14, with the owning role for each subsection.
3. **`docs/`:** a decision log seeded from this file, meeting notes and a contribution log, kept current throughout.
4. **`README.md`:** setup, and the commands to run tests, run experiments and redraw figures, filled in as modules land. *Done when:* someone with a fresh clone can follow it end to end.
5. **Reproducibility appendix:** the checklist in section 14.
6. **Final report:**
   - integrate the role sections from `report/sections/`;
   - write the introduction, limitations and conclusion;
   - place the figures and tables;
   - proofread and prepare the submission.

### 13.5 Working in tandem
- **One direction only:** R2 depends on R1; R1 never depends on R2. R1's tests use the `constraints.py` helpers, not the validator, so R1 can finish every step without R2.
- **When R2 is waiting:** R2's dependencies are R1.3 and R1.4 for the reference, R1.9 for the solver check, and R1.12, R1.14 and R1.15 for the rest. If none of R2's remaining steps can start, R2's session ends and picks up next time.
- **Reporting a problem to R1:** R2 and R3 never edit R1's files. They set the R1 step's status to `reopened` with a note starting with their role, for example `R2: H3 not checked for pinned blocks`. R1's next session fixes reopened steps before anything else. R1 reports problems in R2's code the same way.
- **Merging:** one short-lived branch per step, merged into `main` by its author (or the author's coding session, if allowed) as soon as the step's "Done when" items pass and the full test suite is green. Merges never wait for a review, so neither coder blocks the other. Reviews (R2.8, R3.1) happen after merging.
- **Staying current:** pull `main` at the start of every session.
- **Separate files:** each coder keeps their own test files and hand-built test instances.
- **Interface changes:** any change to `model.py` or a function signature in section 12.4 is written as a note in the decision log, agreed by both coders, and merged on its own.
- **Code freeze:** before R3.4, every R1 and R2 code step must be `verified`. After that, only bug fixes are merged.

### 13.6 Progress file
`docs/progress.md` holds one row per step, using the IDs `R1.1` to `R4.6`. Each row has a status:

| Status | Meaning |
|---|---|
| `todo` | Not started |
| `doing` | In progress; the note says what's left |
| `blocked` | Waiting on another step; the note names it |
| `reopened` | Another role found a problem; the note says what |
| `ready` | "Done when" items pass on the step's branch, waiting to be merged |
| `done` | Merged into `main` |
| `verified` | R3 has confirmed it on a fresh clone |

- Coding sessions read this file at the start of every iteration and update it at the end.
- R3 is the only role that sets `verified`, and makes that change directly on `main`.
- If the file conflicts during a merge, keep `reopened` and any notes. Otherwise keep the most advanced status: `verified` > `done` > `ready` > `doing` or `blocked` > `todo`.
- A step that depends on another step can start only once that step is `done` or `verified`, because only then is its code on `main`.

---

## 14. Report and reproducibility appendix

**Report outline:**
1. Introduction and research questions.
2. Problem and data.
3. CSP model and constraints.
4. Methods.
5. Experimental setup.
6. Results (E1 to E6).
7. Failure analysis.
8. Limitations.
9. Conclusion.
10. Appendix.

**Limitations to state:**
- Streams simplify how students choose sections.
- Lecture blocks only.
- CS courses only.
- Instructor preferences are generated, not real.
- Default block shapes are used for courses whose outlines have no times.
- Section counts follow the project's rule rather than Western's real counts.

**Appendix checklist:**
- Python and package versions.
- Data: what was hand-entered, defaults used and the anonymization method.
- Seeds for every split and family.
- Solver limits, tie rules, penalty weights and hill climbing restarts.
- Exact commands to regenerate instances, rerun experiments and redraw figures.
- The git commit that produced the final results.
- Known limitations.
- Each role's contributions.
