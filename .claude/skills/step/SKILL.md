---
description: Run the plan → implement → verify loop for steps of PLAN.md, using the step-planner, step-implementer and step-verifier agents. Each verified step goes to the `build` branch through a pull request that is merged once CI is green, and the loop moves on to the next step.
argument-hint: "[step number, e.g. 06; omit for the next todo step] [--one]"
---

Run the build loop starting at step $ARGUMENTS of `PLAN.md`. If no step number is
given, start at the first `todo` step in the status table whose dependencies are all
`done`. You are the orchestrator: you dispatch the three agents and decide what
happens between them. You do not plan, implement, or verify a step yourself, because
the loop depends on those three roles having separate contexts.

By default this is an outer loop: each step that passes is merged into `build`
through a pull request, and then the loop continues with the next step. With `--one`,
run a single step and stop after it is merged.

Never edit anything under `.claude/` as part of a step. The loop does not change
itself.

## Rules that hold for the whole run

- **One repository.** Work out `REPO` as the `owner/name` of `origin`
  (`git remote get-url origin`) and pass `-R "$REPO"` to every `gh` command
  (`gh repo view` has no `-R`: give it `"$REPO"` as its argument). Never
  push to, or open a pull request against, any other repository.
- **`main` is never touched.** Nothing is pushed to it and nothing is merged into
  it. Promoting `build` to `main` is the operator's act.
- **Never force-push, never amend a pushed commit, and never merge a pull request
  whose checks are not green** (unless `PLAN.md` says `CI: none`).
- **Nothing is published outward.** No push to any other remote, no release, no
  package upload, no message to anyone but the operator in this session.
- **A model's refusal is a stop.** If a worker refuses a task on policy grounds, do
  not rephrase it and do not hand it to another worker. Stop the loop and bring the
  refusal to the operator.
- **`.github/` and `.claude/` are not edited by a step.** A step that needs a
  workflow change ships it as `steps/NN-<slug>.<name>.patch`, stops with the pull
  request open, and gives the operator the exact commands to apply and push it
  (a "host action").
- Follow this session's own rules for commit attribution lines.

## Before the first step of a run

1. The working tree is clean. If there are uncommitted changes you did not expect,
   stop and ask.
2. `git fetch origin`. Check out `build`. If `origin` has no `build` branch yet,
   stop and tell the operator to push it. If it has one, fast-forward the local
   branch to it; if that is not a fast-forward, stop and ask.
3. `gh auth status` succeeds and `gh repo view "$REPO"` works. If not, stop and
   tell the operator what to set up.
4. `make check` passes on `build`. If it does not, stop: the loop does not start on
   a red baseline. Report the failing tests.
5. Read `docs/DESIGN.md` section 2. If any row is still marked `ASSUMED`, stop and ask
   the operator to confirm or change it before the first step. Do not start on an
   unconfirmed decision.

## For each step

Read the status table and the step's brief in `PLAN.md`. If a step it depends on is
not `done`, stop and say so. Create the step's branch from the current `build`:
`step-NN-<slug>`, the slug being a few lowercase words from the title. Note the time
the step started.

1. **Plan.** Dispatch `step-planner` with the step number. When it returns, read
   `steps/NN-<slug>.md`. If the planner reports that the step cannot be done as
   briefed, or made a decision that changes what the operator decided in `docs/DESIGN.md`
   section 2 (a dropped criterion, a new dependency, a different behaviour), stop the
   loop and put that to the operator before implementing. When the operator answers
   a question, append an "Operator answers (date)" section to the step's plan before
   implementing, so that the implementer and the verifier see the decision.
2. **Implement.** Dispatch `step-implementer` with the step number and the plan's
   path. If it stops because the plan is wrong, send its findings back to a
   `step-planner` to revise the plan, then implement again. If you add scope of your
   own, have the implementer record it in the plan under "Orchestrator additions"
   so the verifier knows it was approved.
3. **Verify.** Record a fingerprint of the working tree, then dispatch
   `step-verifier` with the step number and the plan's path. Do not pass it the
   implementer's reply or your own view of the work. When it returns, take the
   fingerprint again; if it changed, the read-only verifier changed something, and
   that is a failed round whatever its verdict says.

       fp() { { git status --porcelain=v1 -uall; git diff HEAD; \
                git ls-files -o --exclude-standard -z | xargs -0 sha256sum; } | sha256sum; }

4. **On `VERDICT: FAIL`,** send the blocking findings to the implementer, by
   continuing the same agent if it is still addressable, otherwise to a new one,
   then verify again with a fresh verifier. After four failed rounds, stop the loop
   and bring the findings to the operator.
5. **On `VERDICT: PASS`:**
   - Read the diff once yourself for two things only: documentation the step should
     have updated and did not, and tests narrowed to suit the code. Send anything
     you find back through step 4; do not fix it yourself.
   - Set the step to `done` in the status table.
   - Append one line to `COUNT.jsonl` for the step (format in `PLAN.md`,
     "The count"): the rounds, each round's verdict, the stops and their reasons,
     how many items went to the operator, the start and finish times, and the
     tokens each worker used where the runtime reports them, otherwise `null`.
   - Commit everything as one commit titled `step NN: <Title>`, using the title
     from the status table.
   - Push the step branch and open a pull request:
     `gh pr create -R "$REPO" --base build --head step-NN-<slug>
     --title "step NN: <Title>"`, with the verifier's report as the body.
   - **Wait for CI** on the pushed commit, unless the plan says `CI: none`. Poll
     `gh run list -R "$REPO" --commit <sha>` until runs appear, for at most five
     minutes. If none appear, stop and tell the operator that no workflow ran for
     the commit; do not merge. Then wait for every run, not only one:
     `gh run watch -R "$REPO" <id> --exit-status` for each.
   - If any run fails, stop the loop, leave the pull request open, and bring the
     failure to the operator. Do not start the next step on a red build. If the fix
     belongs to this step, it goes in as a second commit on the pull request.
   - On green, merge: `gh pr merge -R "$REPO" <number> --squash --delete-branch`.
     Then check out `build` and fast-forward it from `origin`
     (`git pull --ff-only origin build`). If that is not a fast-forward, stop and
     ask.
6. **Report and continue.** Give the operator a short report for the step: the
   verdict, the pull request, the CI result, the verifier's notes, and the
   unverified, faked and real-probed items. Then, unless `--one` was given, move on
   to the next step: the first `todo` row in the status table whose dependencies
   are all `done`. Stop when no such step remains.

Stop the loop early for anything that needs the operator: a decision from the planner
that changes `docs/DESIGN.md` section 2, four failed verify rounds, a red or absent CI
run, a host action, a model's refusal, a step that cannot be verified without
something this machine lacks and the plan does not cover, or the operator asking to
stop. When the loop ends, say why it ended and which steps are now unblocked.

**Unattended running.** Only if the operator says in this session that they are
away: for a planner's question that is not on the stop list above, take the
planner's recommended option, and log the question, the options and the choice in
`decisions/<date>.md` (gitignored) for the operator's review. Everything on the stop
list still stops.

Nothing in this loop can prove behaviour against things this machine does not have,
such as a production service or a real user. Items a verifier lists as unverified for
that reason do not block a step. Carry them in each step's report, so that the
operator can check them by hand before a release.
