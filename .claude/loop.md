Each iteration, do one small, complete piece of work, then decide whether to continue.

1. Read `PROJECT.md` if you haven't this session, and follow `CLAUDE.md`.
2. Find the role this session works for, R1 or R2. It should be stated earlier in the conversation. If it isn't, run `python -m unittest discover -s tests`, report the result in a few lines, and end the loop. Don't guess a role.
3. Pull `main` into the working branch if it has moved, then read `docs/progress.md`. Trust the progress file over your memory of earlier iterations.
4. Run the test suite.
   - If a test fails in a module this role owns, fix that first, following the CLAUDE.md work loop.
   - If it fails in another role's module, set that step to `reopened` with a note starting with this role, and don't edit that code.
5. Pick the work for this iteration, in this order:
   1. a step of this role that is `reopened`;
   2. a step of this role that is `ready`, if this session is allowed to merge (go straight to step 8);
   3. a step of this role that is `doing`;
   4. the first `todo` or `blocked` step in this role's order (PROJECT.md sections 13.1 and 13.2) whose dependencies are now `done` or `verified`. Start it on a new branch from an up-to-date `main`.
   - If a step's dependencies aren't ready, mark it `blocked` with the step it waits on, and look at the next one.
6. Work on it until one part of its "Done when" passes, or the whole step if it is small. Implement, test, and format with Black.
7. Update the step's row in `docs/progress.md`:
   - `doing`, with what's left;
   - `blocked`, with what it waits on;
   - `ready` once every "Done when" item passes and the full test suite is green, clearing any `reopened` note that was fixed.

   Never set `verified`.
8. Git, following what this session was allowed at the start:
   - **Commit allowed:** commit to the step's branch. When a step is `ready`, say its branch is ready to merge.
   - **Merge and push allowed:** when a step is `ready`, pull `main`, merge the step's branch into it, run the full test suite on `main`, and only if it is green push `main` and set the step to `done`. If the merge conflicts or tests fail, leave the step `ready` with a note and stop.
   - If the push is rejected because `main` moved (the other coder pushed first), pull `main` again, redo the merge, rerun the full test suite, and push. If that fails twice, leave the step `ready` with a note and stop.
   - Never force-push, and never push anything that hasn't passed the full test suite.
9. End the iteration with a short note: the step, what changed, which "Done when" items now pass, and what comes next.

**Stop the loop** when any of these is true:
- Every step of this role is `done` or `verified`.
- This session isn't allowed to merge, and the next step depends on a step of this role that is still `ready`.
- Every remaining step of this role is `blocked`. For R2 this usually means waiting for R1, so say which R1 steps it waits on.
- The next piece of work needs a team decision, such as a change to `src/model.py`, a section 12.4 signature, a constraint or the data file, or an edit to another role's files.
- The same failure has survived two attempts.

When stopping, say why in one line and record it in `docs/progress.md`.

Never change hard constraints, preferences, algorithm definitions or shared interfaces from inside the loop.
