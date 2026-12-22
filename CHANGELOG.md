# Changelog

All notable changes to this marketplace are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). While the version is below 1.0.0, a minor bump may change behaviour; upgrade notes say what you need to do.

Plugin versions live in each `plugins/<plugin>/.claude-plugin/plugin.json`. The marketplace version is the `sdlc-core` version.

## [Unreleased]

- **Restore Python 3.9 CI.** Resolve Windows directory links with missing targets before validating artifact paths. Use Ubuntu 24.04 for the Python 3.9 job.
- **Concurrent state updates preserve history.** Local CLI writes use a project lock and a state revision. Approval and settings confirmations do not hold the lock while waiting, and outdated decisions must be reviewed again.
- **Artifact reads stay inside the project.** Submission, approval, traceability checks and stale verification validate artifact paths before reading contents. Out-of-project paths cannot be accepted through submission exceptions.
- **Approval checks the submitted revision.** Edited, removed, or newly present review artifacts require resubmission before approval. Pending reviews from older versions need one fresh submission. Existing approvals remain valid under the existing verification rules.

## [0.3.1] — 2026-11-06

First published release since 0.2.0. It includes all the 0.3.0 work (plugin versions were bumped to 0.3.0 but it was never released), so the lists below cover everything since 0.2.0.

### Added
- **Read-only web dashboard** (`ui/`, roadmap step 6a): Next.js, TypeScript and Tailwind, listening on `127.0.0.1:4310`. It shows each registered project's pipeline per feature, what is waiting for approval, open decisions, stale approvals, the AC to task to test traceability matrix, artifacts (Markdown viewer) and recent activity. It runs the existing `sdlc_state.py status|next|trace|verify --json` instead of re-implementing the process, never changes a project, and keeps its list of project folders in `~/.agentic-sdlc-ui/projects.json`. Approvals still happen in Claude Code. See `ui/README.md`. CI gets a `ui` job (typecheck, tests, build).
- **Brownfield foundation (roadmap Phase 3).**
  - **`enhancement` lane:** all phases except Discovery, for changes to existing behaviour.
  - **Living spec** at `docs/system/spec.md`: one description of how the system behaves today, as stable `CAP-n` entries that cite their source feature and code evidence. `SDLC spec init` creates it from a template. `next --json` now has a `living_spec` field (`mode`, `path`, `exists`), and the conductor passes the touched capabilities to the phase skills as context.
  - **`sdlc-release:spec-updater`** merges each change into the spec at release, and the Release phase now requires `08-release/spec-update.md` (with a "Living spec" heading), which contains every added or changed entry for the approver to read. How much each lane updates: full for features and enhancements, only if behaviour changed for bug fixes, a short note plus a follow-up issue for hotfixes.
  - **`adopt` lane and `/sdlc-core:adopt`:** onboards an existing codebase. `sdlc-design:baseline-drafter` reverse-engineers `docs/system/architecture.md`, the first living spec and an adoption report (with confidence per area and unconfirmed items), and the Tech Lead approves the baseline at the Design gate.
  - `spec-writer` and `design-drafter` read the living spec when it exists. `tools/check_consistency.py` checks lane `skills_override` skills.
- **Model standard for agents.** Each agent now sets its own `model:`: `security-reviewer` and `test-auditor` on Opus; `code-reviewer`, `design-reviewer` and `requirements-reviewer` on Sonnet. The conductor dispatches parallel build workers on Sonnet. Your main session keeps the model you chose. See `docs/process.md` and `CONTRIBUTING.md`.
- **`context-gatherer` agent** (sdlc-review, Haiku). It collects a factual brief of the diff (diff summary, ACs and design excerpts word for word, touched files, test commands, installed scanners). `pr-reviewer` and `security-checklist` run it once and share the brief with both reviewers.
- `docs/ROADMAP.md`: the planned phases of work.

- **`tools/eval_plugin.py`**: runs `claude plugin eval` against a temporary copy of a plugin with its `sdlc-core` dependency removed, optionally with the agents' `model:` lines removed (`--inherit-models`) for a baseline, and prints the output tokens per model for each case.
- **Reviewer evals** that run the agent for real: `sdlc-review` (`finds-multiple-flaws`, `security-finds-injection`), `sdlc-requirements` (`reviewer-finds-gaps`), `sdlc-design` (`reviewer-finds-flaws`) and `sdlc-qa` (`auditor-finds-false-greens`).

- **Lighter `chore` review.** `next --json` now has a `conditional_agents` list. In the `chore` lane the Opus `security-reviewer` runs only when the diff touches authentication or authorization, input handling, secrets, dependency manifests or lockfiles, or infrastructure and CI files. `security-checklist` and `pr-reviewer` apply it, and a skip is recorded in the review report. All other lanes run both reviewers as before.

### Changed (process size)
- **Conductor slimmed.** The `conductor` skill is about 25% smaller (1,262 to 947 words). The fallback phase table (`references/phase-contract.md`) and the parallel-build rules (`references/parallel-build.md`) now load only when needed, and the lane table is replaced by `SDLC lanes`. The loop and hard rules are unchanged.

### Fixed
- **Blocked-command hook no longer denies harmless commands (#7, thanks @mattabate).** `blocked_commands` patterns were matched against the whole command, so `git push origin my-branch && git checkout main`, `git push origin feature/main-menu` or a commit message mentioning `kubectl apply` were denied. Patterns now match each shell segment (split on `&&`, `;`, `|`) with quoted text removed, and the payload of `sh -c "..."` is checked the same way, so `bash -c "git push origin main"` is still denied. The default push pattern now requires `main` or `master` to be its own push argument (`origin main`, `HEAD:main`, `+main`). Unquoted text is still matched, so `echo terraform apply` is denied.
- **Plugin evals never loaded the plugin.** `claude plugin eval` reported `dependency-unsatisfied: sdlc-core` and skipped the plugin, so the "with plugin" arm was the bare model. The existing `finds-idor` case also never dispatched the `code-reviewer` agent (no `Agent` tool, and the prompt did not name it), so its `format` check failed in every run. The case now names the agent and allows the `Agent` tool. Other plugins' existing evals (for example `sdlc-requirements`' `ears-acceptance-criteria`) share the dependency problem, so run them through `tools/eval_plugin.py`.

### Changed
- `code-reviewer` and `security-reviewer` accept the brief, start from the changed files and their direct callers, and keep their output to the findings table. If there are more than 25 findings the lowest-severity ones are counted rather than listed. Blocker, Major, Critical and High findings are never dropped.
- Plugin versions: `sdlc-core`, `sdlc-design`, `sdlc-qa`, `sdlc-requirements` and `sdlc-review` are 0.3.0, and `sdlc-core` (the marketplace version) is 0.3.1.

### Upgrade notes
- Reviewer subagents now run on Sonnet (security on Opus) regardless of your session model. To change a role, edit `model:` in its agent file.

## [0.2.0] — 2026-10-02

### Added
- **Human-only approvals.** A new `UserPromptSubmit` hook (`sdlc_prompt.py`) issues a one-time token when the user types `/sdlc-core:approve` or `/sdlc-core:settings`. The token expires after 30 minutes and is used up by one action. `sdlc_state.py approve`, and any settings change that weakens a gate, need the token or an interactive terminal confirmation.
- **Stale-approval detection.** Approvals store a SHA-256 of each artifact. `status` shows `approved (STALE)` after an edit, and the new `verify` command lists the changes.
- **Exit checks** when a phase moves to `in_review`:
  - every phase: artifacts exist, and key sections are present
  - Planning: every AC has a task
  - QA: every AC has a passing test case
  - Review: no open Blocker, Major, Critical or High finding

  `--force-reason` overrides a failed check and records an open issue for the approver.
- **Traceability matrix.** `sdlc_state.py trace` prints AC → task → test case → result, plus every orphan.
- **Work-type lanes:** `feature`, `bugfix`, `hotfix`, `spike` and `chore`, chosen with `init --type` (see `lanes`).
- **Multiple features per project** with `feature new|list|switch`. The first feature keeps its docs in `docs/`; later ones use `docs/features/<slug>/`.
- **Metrics.** `metrics` computes the DORA metrics and per-phase flow metrics, and `record deploy|incident|restore` logs the events behind them.
- **Independent reviewer agents:** `code-reviewer` and `security-reviewer` (sdlc-review) and `test-auditor` (sdlc-qa). The conductor runs reviewers as subagents.
- `/sdlc-core:settings` skill, plus new settings: `test_patterns`, `blocked_commands` and `max_diff_lines`.
- **Practices built into the skills and templates:**
  - Requirements: SLOs and error budgets, WCAG 2.2 AA
  - Design: STRIDE threat model, SLO-driven observability
  - Planning: Definition of Ready/Done
  - Build: Conventional Commits with `Refs` and `AI-Assisted` trailers
  - QA: accessibility and performance tests, mutation-test sampling
  - Review: Semgrep, gitleaks and osv-scanner; OWASP Top 10 for LLM apps
  - Release: SemVer and CHANGELOG, SBOM and SLSA provenance
  - Operate: game days
- **Parallel build.** The conductor can run independent tasks in separate git worktrees.
- **`sdlc-connectors` plugin** (optional): MCP servers for GitHub, Linear and Atlassian.
- **Eval suites** for sdlc-core, sdlc-requirements, sdlc-planning, sdlc-build and sdlc-review.
- **Repository tooling:**
  - `tests/`: unittest suite, 46 tests
  - `tools/check_consistency.py`
  - GitHub Actions CI: tests on Linux, macOS and Windows with Python 3.9 and 3.13, consistency check, strict plugin validation, and evals run on demand

### Changed
- **State schema v2.** `.sdlc/state.json` now holds `features` and `active_feature`. v1 files migrate automatically the first time a v0.2 script reads them.
- **Code lock.** Code paths now unlock when every phase before Build in the feature's lane is approved; for the `feature` lane that's still Planning. The lock now also covers shell and PowerShell writes, not just edit tools.
- **Reopen cascade.** Reopening a phase marks later approved or in-review phases `needs_revalidation`. They used to keep their status.
- **Gate hook scope.** The hook protects everything under `.sdlc/`, not just `state.json`, and also runs on the `PowerShell` tool.
- **Python launcher.** Skills call the state script through `run_py.sh`, as the hooks already did.
- **Requirement.** Python 3.9 or newer is now required.

### Fixed
- Test-file detection no longer matches any path containing "test" or "spec". For example, `latest.py` and `src/contest/` no longer count as tests.
- Compound shell commands like `sdlc_state.py status && echo x > .sdlc/state.json` no longer get past the state-file guard.

### Upgrade notes
- Nothing to do for existing projects. The state file migrates itself, and your `code_paths` and `require_tests_on_commit` settings are kept. The old `test_markers` setting is replaced by the default `test_patterns`. If your tests use another naming convention, add it with `/sdlc-core:settings add-test-pattern <glob>`.
- Approvals must now come from you typing `/sdlc-core:approve`, or from running the script in a terminal. Scripts or automations that called `sdlc_state.py approve` will be refused.
- Moving a phase to review now runs exit checks, so artifacts that don't follow the templates may report gaps. Fix the artifact, or submit with `--force-reason`.

## [0.1.1] — 2026-10-01

### Added
- `sdlc_state.py settings` command to show and change gated code paths and the test-on-commit rule.

### Fixed
- Hooks start Python through `run_py.sh`, which tries `python3`, `python` and `py` and skips the Windows Store stub.
- Shell scripts keep LF line endings on checkout (`.gitattributes`), so `run_py.sh` works under `sh` on Windows.

## [0.1.0] — 2026-10-01

### Added
- First release: the `sdlc-core` conductor, state script and hooks, plus 10 phase plugins from Discovery to Knowledge, with human approval gates, artifact templates, and the `requirements-reviewer` and `design-reviewer` agents.
- HTML reference guide (`docs/guide.html`).

[0.3.1]: https://github.com/rpino/agentic-sdlc-marketplace/compare/b75e946...v0.3.1
[0.2.0]: https://github.com/rpino/agentic-sdlc-marketplace/compare/38003c6...b75e946
[0.1.1]: https://github.com/rpino/agentic-sdlc-marketplace/compare/8a11af2...38003c6
[0.1.0]: https://github.com/rpino/agentic-sdlc-marketplace/commit/8a11af2
