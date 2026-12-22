---
# step-loop settings for this repository. This is the operator's file: no step,
# and no agent of the loop, edits it. /step-loop:step stops if it changes during a run.
step_loop: 1
gate: "make check"
focused_test: "python3 -m unittest <modules>"   # e.g. tests.test_attach_select
integration_branch: build
protected_branch: main
ci: required                     # required | none
issues: false                    # true: each step names an issue in PLAN.md
commit_title: "step <NN>: <Title>"
pr_title: "step <NN>: <Title>"
issue_trailer: ""                # e.g. "Fixes #<issue>"; "" if none
read_only_paths:                 # never edited by a step; .claude/ and STEP-LOOP.md always are
  - .github/
rules_file: CLAUDE.md
docs_that_move:                  # documents a change of behaviour must update
  - README.md
  - docs/DESIGN.md
  - docs/MAC-CHECKS.md
  - docs/SANDY-CONTRACTS.md
regenerate: []                   # scripts that regenerate generated files
operator_decisions:              # besides PLAN.md's Decisions table
  - docs/DESIGN.md section 2 (the D rows; CONFIRMED or ASSUMED)
process_limit: null              # e.g. 512, if this machine has one
suite_end_markers:               # the lines the gate prints when it ends normally
  - "Ran <N> tests in"
  - "OK"
models:
  planner: opus
  implementer: sonnet
  verifier: opus
fingerprint_ignored_paths: []    # gitignored paths the verifier must not change either
unattended_log: decisions/       # gitignored: the dark-mode marker and decision logs
---

# Step loop: settings for this repository

These settings are read by the `step-loop` plugin's `/step-loop:step` skill and its
planner, implementer and verifier. They can add rules to the loop, never loosen it.

## Sandbox rules

- Never run `tmux`, `docker`, `ssh`, or `sandy --start`, `--stop` or `--attach`, not even to read their help. The loop usually runs inside a sandy sandbox, where they would share or break the live session's tmux server, and Dan's hosts are not reachable from here.
- Tests use no network, SSH, `tmux`, `docker` or `sandy`. Hosts are faked with recorded fixtures and fake executables placed first on a test-local `PATH`. Tests write only to temporary directories, never to `~/Library`, `~/.sandy`, `~/.config` or a real iTerm2 folder.
- One test suite at a time.
- Read-only on this machine: `.git/hooks`, `.github/workflows`, `.claude/settings.local.json`. A workflow change ships as `steps/NN-<slug>.<name>.patch` beside the step's plan, for the operator to apply.

## Platform caveats

- tidepool runs on the operator's Mac against Linux and macOS hosts, with iTerm2. None of these exist here. Anything that needs a real host, iTerm2 or macOS becomes a check in `docs/MAC-CHECKS.md` for the operator, with the exact command and expected output, and is carried as unverified in the step's report.
- Python 3.9 runs only in CI; this machine has a newer Python. The gate parses every `.py` file with `ast.parse(..., feature_version=(3, 9))`, and CI runs the suite on 3.9.
- macOS pseudo-terminal behaviour differs from Linux and is proven only by the macOS CI job (found in step 18). Every pty test must be bounded so a hang fails rather than stalls CI.

## Notes

- Python 3.9 or later, standard library only; no dependency without the operator.
- No real names, hostnames, usernames, home paths, IP addresses or tokens in any committed file, fixtures included.
- tidepool uses only sandy's published contracts (`docs/SANDY-CONTRACTS.md`, DESIGN D2). A need they do not cover stops the step and goes to the operator.
- The operator's decisions are DESIGN section 2. A step that would change a row stops and asks.
- A step touches no other repository and sends nothing outward.
