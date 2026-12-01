# Instructions for AI coding assistants

You are helping a four-person student team build a CSP-based course timetabler for CS3346A (Western University). AI assistance is permitted by the course. Two roles write code: R1 (Search) and R2 (Evaluation). Each coding session works for exactly one of them. R2 builds on R1's merged code, and R1 never waits for R2 (`PROJECT.md` section 13.5).

**Before doing anything, read `PROJECT.md` in full.** It is the single source of truth for scope, data, constraints, algorithms, interfaces, experiments and who owns what. If a request conflicts with `PROJECT.md`, or `PROJECT.md` doesn't settle a question, stop and ask instead of guessing.

## Invariants (never change these without the team agreeing first)
- **Hard constraints, preferences and algorithm definitions** are exactly as written in `PROJECT.md` sections 6 to 8, including the tie rules, value order, node counting and limits.
- **Shared dataclasses and function signatures** in `src/model.py` and `PROJECT.md` section 12 are the contract between team members. Propose interface changes; don't make them.
- **`src/validator.py` stays independent.** It must never import from `instances.py`, `constraints.py`, `solvers.py`, `local_search.py` or any helper they use.
- **Determinism:** use `random.Random(seed)` objects only, never the global `random` module state. The same seed must give the same instance and the same node counts.
- **Out of scope:** rooms, breadth, non-CS courses, labs, student registration, GUIs, LLM or network calls, and extra algorithms.
- **Privacy:** instructor names never appear in the repository, tests, results or report. Use IDs only.

## Work loop (follow for every task)
1. **Restate the task.** Say which step it is (for example `R1.5`), which module and which `PROJECT.md` section it implements. Check its status and dependencies in `docs/progress.md`.
2. **Look before writing.** Check `src/` and `tests/` for existing code that already does the job, and reuse or extend it. Don't create a parallel implementation. The validator is the one deliberate exception.
3. **Plan the smallest change** that satisfies the requirement. If the change would touch another role's module, say so and propose it instead of doing it.
4. **Implement** to the coding standards below.
5. **Test.** Add or update tests that cover behaviour and realistic failure cases, not just the happy path. Each step's "Done when" in `PROJECT.md` section 13 lists what the tests must show.
6. **Verify.** Run the test suite and the formatter. Fix any failures you introduced.
7. **Update `docs/progress.md`** for this step: `doing` with what's left, `blocked` with the step it waits on, `ready` once every "Done when" item passes on the step's branch, or `done` once it is merged into `main` (clearing any `reopened` note that was fixed). Never set `verified`; only R3 does that.
8. **Report back** briefly: what changed, why you chose this approach, trade-offs, and any open questions for the team.

Stop and ask at step 1 or 3 if the spec is ambiguous or the request seems to go against it.

## Coding standards
- Use one convention for naming, file structure, error handling and logging, applied everywhere. Once a pattern exists in the codebase, follow it rather than introducing a second one.
- Keep each change scoped to what was asked. Don't refactor, rename or restyle unrelated code. Propose broader changes instead.
- Build only what the current requirements need. No speculative abstractions, configuration systems or extension points.
- Name things after domain concepts (`block`, `section`, `stream`, `placement`, `instructor`, `option_group`), not generic placeholders like `data`, `result`, `handler` or `process_item`, unless the generic name is genuinely clearest.
- Comment only on *why*: non-obvious decisions, constraints and workarounds. Don't describe what the code plainly does, and don't add boilerplate docstrings.
- Python 3.10 or newer, standard library only, except `src/plots.py`, which may use matplotlib. Only use APIs that exist in Python 3.10. If unsure whether something exists, say so instead of guessing. Flag any new dependency with a reason.
- Errors: raise `ValueError` with a clear message for malformed input. Report solver outcomes through `Status` (`SOLVED`, `INFEASIBLE`, `LIMIT`), never through exceptions. Use `logging`, not `print`, except for CLI output.
- Format with Black.
- When editing existing code, show only the changed functions or a clear diff unless the full file is requested.
- No em dashes in code comments, docs or report text.

## Commands
```bash
python -m unittest discover -s tests          # run all tests
black src tests                               # format
python -m src.experiments --experiment E1 --split test --out results/
python -m src.plots --results results/ --out report/figures/
```

## Using /loop
- Start the session by naming the role and what git actions are allowed:
  - "Role R2. Commit to step branches." The loop commits, then stops at each finished step as `ready` for you to merge.
  - "Role R2. Commit, merge and push." The loop also merges each finished step into `main` and pushes, so it can keep going unattended.
- Then run a bare `/loop`. It runs `.claude/loop.md` continuously, one small piece of work per iteration, and uses `docs/progress.md` to keep its place across iterations.
- It fixes `reopened` steps first. It stops when every step of that role is `done`, when only blocked steps remain, when a team decision is needed, or when the same failure survives two attempts. For R2, "only blocked steps remain" usually means waiting for R1; the next session picks up from there.
- Allow file edits and test runs for the session, so the loop doesn't stall on permission prompts.
- `/loop <prompt>` runs your own prompt instead and ignores `.claude/loop.md`. Loops only run while the session is open (backgrounding the session keeps them going).

## Module ownership (see PROJECT.md section 13)
| Module | Role |
|---|---|
| `model.py`, `instances.py`, `constraints.py`, `solvers.py`, `penalty.py`, `local_search.py` and their tests | R1: Search |
| `validator.py`, `metrics.py`, `reference.py`, `experiments.py`, `plots.py` and their tests | R2: Evaluation |
| `data/western_courses.json` | Fixed input; change only with team agreement |
| `results/` | R3: Testing and results |
| `report/sections/r1.md` | R1: Search |
| `report/sections/r2.md` | R2: Evaluation |
| `report/sections/r3.md` | R3: Testing and results |
| `README.md`, `docs/` (except each role's own rows in `docs/progress.md`), the rest of `report/` | R4: Documentation and report |

A session never edits files owned by another role. To report a problem in another role's code, set that step to `reopened` in `docs/progress.md` with a note starting with your role, for example `R2: H3 not checked for pinned blocks`.

## Git
- One short-lived branch per step (for example `r1-05-conflicts`), created from an up-to-date `main`. It is merged into `main` as soon as the step's "Done when" items pass and the full test suite is green: by the author, or by the coding session if the session was allowed to merge. Merges never wait for a review. Never force-push.
- Reviews happen after merging (R2.8 for R1's code, R3.1 for every step). Problems found are reported as `reopened` steps.
- Pull `main` at the start of every session.
- Any change to `src/model.py` or a section 12.4 signature is noted in the decision log, agreed by both coders, and merged on its own.
- Commit messages say what changed and why, in one or two lines.
- Never commit the instructor name-to-ID mapping, the original offerings spreadsheet or anything in `.env`.
- Every results CSV row records the git commit that produced it.
