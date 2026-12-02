# Course scheduling with constraint satisfaction

A CS3346A project that builds weekly lecture timetables for Western's Honours Specialization in Computer Science (years 1 to 4, Fall 2025 and Winter 2026). Scheduling is modelled as a constraint satisfaction problem: three backtracking solvers find a timetable that meets every hard constraint, and hill climbing then lowers a preference penalty.

The project asks how much MRV and MRV with forward checking reduce search effort compared with basic backtracking, how much hill climbing improves preferences, how the solvers behave as the problem gets more congested, and how our timetable compares with Western's real 2025-26 timetable under the same rules.

## Requirements

- Python 3.10 or newer (developed with Python 3.14.0).
- [Black](https://black.readthedocs.io/), to format the code (tested with 26.10.1).
- [matplotlib](https://matplotlib.org/), to draw the figures in `src/plots.py` (tested with 3.11.2). Everything else uses the standard library only. Without matplotlib the tests for `plots.py` are skipped and everything else still runs.

## Setup

```bash
git clone https://github.com/BandonC/University-Course-Scheduling.git
cd University-Course-Scheduling
```

Optionally create and activate a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate        # macOS and Linux
.venv\Scripts\activate           # Windows
```

Install the packages:

```bash
pip install black matplotlib
```

All commands below are run from the repository root.

## Repository layout

```
data/western_courses.json  course data (fixed input)
src/model.py               dataclasses shared by every module
src/instances.py           load data, build terms, planted and congested variants
src/constraints.py         conflict list, overlap helpers, H4 check
src/solvers.py             Solvers A (basic), B (MRV) and C (MRV plus forward checking)
src/penalty.py             S1 to S4 preference scoring and weights
src/local_search.py        hill climbing with restarts
src/validator.py           independent hard-constraint checker
src/metrics.py             student flexibility metric
src/reference.py           Western's real timetable as an assignment
src/experiments.py         runs E1 to E6 and writes CSVs
src/plots.py               matplotlib figures from the CSVs
tests/                     unittest modules, one per src module
results/                   experiment CSVs
docs/                      progress tracker and team logs
report/                    report sections and figures
```

## Data

`data/western_courses.json` holds the 38 CS courses used in the project: each course's year, kind (core, option or elective), lecture block shape, and for each term it is offered the instructors of each section and Western's real lecture times. It also lists the Year 1 option group, the full-year thesis course and the course pairs allowed to overlap. The format is described in `PROJECT.md` section 12.2.

Instructors are anonymized as IDs `I01` to `I30`. The mapping from names to IDs and the original offerings spreadsheet are kept private and are not in the repository.

## Running the tests

```bash
python -m unittest discover -s tests
```

To format the code:

```bash
black src tests
```

## Running the experiments

Each experiment writes one CSV, `<out>/<experiment>.csv` (for example `results/E1.csv`), with one row per run. Every row records the git commit that produced it.

| Experiment | Command | What it does |
|---|---|---|
| E1 | `python -m src.experiments --experiment E1 --split test --out results/` | Solvers A, B and C on planted instances: nodes, backtracks, runtime, status |
| E2 | `python -m src.experiments --experiment E2 --split test --out results/` | Solvers A, B and C on the real Fall and Winter terms |
| E3 | `python -m src.experiments --experiment E3 --split test --out results/` | Hill climbing on the real terms and planted instances: penalty before and after |
| E4 | `python -m src.experiments --experiment E4 --split test --out results/` | Year 1 and Year 2 student flexibility of the E2 and E3 timetables |
| E5 | `python -m src.experiments --experiment E5 --split test --out results/` | Solvers A, B and C on congested instances (fewer start times or instructors) |
| E6 | `python -m src.experiments --experiment E6 --split test --out results/` | Western's real timetable against ours: violations, penalty, flexibility |

Seeds (`PROJECT.md` section 10.2):

- `--split test`: seeds 1000 to 1199 for planted instances (E1, E3, E4) and seeds 1000 to 1049 for each congestion level (E5). All reported results use the test split.
- `--split dev`: seeds 0 to 99, for debugging and tuning only.
- The real terms and Western's timetable (E2, E6, and the real-term rows of E3 and E4) always use seed 1000, so `--split` does not change them, but it is still required.

Optional flags:

- `--seeds N` uses only the first N seeds of the split, for a short practice run.
- `--data PATH` reads a different course data file (default `data/western_courses.json`).

Every solver run is repeated 3 times, and each run stops at 1,000,000 nodes or 10 seconds, so the full test-split runs take much longer than the practice run below.

**Practice run.** To check that everything works, run each experiment on the first 2 development seeds (seeds 0 and 1) into a scratch folder (`practice/` is ignored by git):

```bash
python -m src.experiments --experiment E1 --split dev --seeds 2 --out practice/
python -m src.experiments --experiment E2 --split dev --seeds 2 --out practice/
python -m src.experiments --experiment E3 --split dev --seeds 2 --out practice/
python -m src.experiments --experiment E4 --split dev --seeds 2 --out practice/
python -m src.experiments --experiment E5 --split dev --seeds 2 --out practice/
python -m src.experiments --experiment E6 --split dev --seeds 2 --out practice/
```

Practice-run times for these 2 development seeds, on one laptop: E1 3 s, E2 31 s, E3 47 s, E4 77 s, E5 6 min, E6 9 s, about 9 minutes in total. These are not estimates for the test split. In `practice/E6.csv`, the `western` Winter row reports 1 validator violation; that is the expected H2 clash in Western's real timetable (CS2209 and CS2211), not a bug.

## Regenerating the figures

```bash
python -m src.plots --results results/ --out report/figures/
```

This reads `E1.csv`, `E3.csv`, `E5.csv` and `E6.csv` from `results/` and saves `e1_nodes.png`, `e3_penalty.png`, `e5_grid.png`, `e5_instructors.png` and `e6_reference.png` to `report/figures/`. A missing CSV skips its figure with a warning. For the practice run, use `--results practice/ --out practice/`.

## Reproducing the reported results

1. Find the commit in the `git_commit` column of the results CSVs, for example:

   ```bash
   python -c "import csv; print({row['git_commit'] for row in csv.DictReader(open('results/E1.csv'))})"
   ```

2. Check it out: `git checkout <commit>`.
3. Run the six experiment commands above with `--split test`, then regenerate the figures.

Node and backtrack counts are deterministic for a given seed, so they should match exactly. Runtimes depend on the machine, and a run that stops at the 10-second limit can end at a different node count.

## Further documentation

- `PROJECT.md`: the full specification (scope, data, constraints, algorithms, experiments, team tasks).
- `docs/progress.md`: status of every step and notes on decisions made during implementation.
- `report/`: the report sections and figures.
- `CLAUDE.md`: instructions for AI coding assistants.
