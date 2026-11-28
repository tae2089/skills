---
name: migrate-to-go
description: Migrates a legacy codebase (Python, Java/Kotlin, TypeScript/Node, C/C++, or other) from a GitHub URL or local directory to idiomatic, tested, PGO-tuned Go, with measured telemetry and an HTML report. Use when porting a repository, service, CLI, or batch workload to Go. Do not use for unrelated Go refactoring or greenfield Go projects.
---

# Migrate Legacy Codebases To Go

Migrate the legacy codebase into idiomatic, race-free, PGO-tuned Go while recording measured telemetry and a first-person engineering narrative with [`scripts/telemetry.py`](scripts/telemetry.py).

Adapted from Google's `migrate-to-rust` skill in [`google/skills`](https://github.com/google/skills/tree/main/skills/developers/migrate-to-rust) (Apache-2.0). The telemetry script and infographic template are modified copies.

## Execution Contract

1. **Stage 0 external code gate**: after cloning an external repository and reading its build files, present the resolved legacy build command, run command, and working directory. Get user confirmation before compiling or executing cloned code. For local code the user told you to run, or after confirmation, continue directly.
2. **Continuous Stage 1 to Stage 2**: after the Stage 0 baseline, write the blueprint and implement the Go module without pausing at milestones, when the host permits autonomous tool use. For each open question, record the conservative default (standard library, pure Go, no new third-party dependency, no cgo or assembly) and continue with it. Stop for user approval only before a choice the references mark as needing approval, and stop after Stage 1 when the user asked for a blueprint-only plan.
3. **Bounded self-healing**: when tests, lint, race detection, or A/B parity fail, log the failure with `telemetry.py`, fix the root cause, and re-run. Budget: 5 iterations or 15 minutes per phase. When the budget runs out, record the partial state in `migration_telemetry.json` and report the remaining gap. Never loop without a bound.
4. **Never weaken a check to pass it**: do not delete failing tests, widen the parity epsilon without a root cause, or add `//nolint` without a written reason.

## Definition Of Done

- `go build ./...` succeeds. `go vet ./...` and the configured linter (`staticcheck` or `golangci-lint`) report `0` findings, or each exception is documented.
- `go test -race ./...` passes with `0` failures and `0` data races. Statement coverage is `>= 90%`, or the gap is documented.
- The port uses no `unsafe`, cgo, or `//go:linkname`, or each usage is documented with a reason.
- A/B parity passes across `N` deterministic seeds or fixtures within a documented epsilon. Every float, PRNG, ordering, or encoding divergence has a logged root cause.
- All 4 benchmark stages are measured and logged: `legacy_baseline`, `idiomatic_go`, `optimized_go`, `pgo`. Omit a stage only when the toolchain cannot run it, and log why. A stage left pending because workload isolation cannot be verified is a remaining gap, not an omission.
- `migration_infographic.html` is rendered by `telemetry.py render-infographic`. Use `--complete` only after verifying the preceding criteria. Omit it for a progress report.

## Workflow Checklist

Copy this checklist and track progress. Command recipes and specifications are in [references/workflow_and_telemetry_guide.md](references/workflow_and_telemetry_guide.md).

```markdown
- [ ] Stage 0: Acquire repo, init telemetry (`discovery`), scan legacy code, confirm build/run commands, benchmark baseline
- [ ] Stage 1: Audit legacy code (`blueprint`), log opportunities and latent bugs, write the 6-section blueprint
- [ ] Stage 2.1: Scaffold module, parity layer, port packages, benchmark `idiomatic_go` (`rewrite`)
- [ ] Stage 2.2: Verification crucible (`test_heal`, max 5 iterations), log every run
- [ ] Stage 2.3: A/B parity harness (`parity`, max 5 iterations) across N seeds or fixtures
- [ ] Stage 2.4: pprof tuning (`optimized_go`) and Go PGO (`pgo`) (`pgo_bench`)
- [ ] Stage 2.5: Final scan, story, infographic
```

## Source Language Reference

After detecting `{legacy_language}` in Stage 0, read the matching file before Stage 1. Read more than one for mixed codebases.

| Legacy language | Read |
| --- | --- |
| Python | [references/source-python.md](references/source-python.md) |
| Java or Kotlin | [references/source-java-kotlin.md](references/source-java-kotlin.md) |
| TypeScript or JavaScript (Node) | [references/source-typescript.md](references/source-typescript.md) |
| C, C++, Fortran, shell, or other | [references/source-c-cpp-other.md](references/source-c-cpp-other.md) |

## Stage 0: Acquisition, Telemetry Init, Legacy Baseline

Resolve these parameters:

| Parameter | Placeholder | Resolution |
| --- | --- | --- |
| Source input | `{codebase_path}` or `{github_url}` | GitHub URL or local path |
| Legacy language | `{legacy_language}` | Extensions and build files (`pyproject.toml`, `requirements.txt`, `pom.xml`, `build.gradle(.kts)`, `package.json`, `tsconfig.json`, `CMakeLists.txt`, `Makefile`) |
| Baseline command | `{baseline_run_command}` | `README.md`, CI workflows, `Makefile`, package scripts |
| Skill directory | `{skill_dir}` | Directory that holds this `SKILL.md` |
| Workspace | `{workspace_dir}` | `migration/` in the target module/project root (or repository root for single-project repos) unless the user names one; holds `migration_telemetry.json` and `blueprint.md` |
| Go module root | `{go_module_root}` | Directory with `go.mod`; `go/` in the target module/project root (or repository root for single-project repos) unless the user names one |
| Report output | `{output_dir}` | Same as `{workspace_dir}` unless the user names one |

1. **Clone** (GitHub URL only): `git clone {github_url} ./{repo_name}` inside the current working directory, or another location the user names.
2. **Init and scan**: run `telemetry.py init`, or reuse the existing telemetry file when resuming (`init` refuses to overwrite it), start the `discovery` bucket (on resume, use `start-bucket --discard-active` so time between sessions is not counted), and run `telemetry.py scan-codebase --phase before` on the legacy source directory.
3. **Confirm and benchmark**: show the build command, `{baseline_run_command}`, and working directory. Wait for confirmation when Execution Contract item 1 requires it; run `end-bucket --bucket discovery` before asking and `start-bucket --bucket discovery` after approval, so the wait is not counted as agent time. Build in release mode, run a fixed representative workload, capture wall-clock time and peak RSS (MB), and log `--stage legacy_baseline`. For a long-running service, replay a fixed request set instead (see the guide).

Before running the workload, verify its targets and side effects. Run state-changing workloads only against isolated test resources, with equivalent starting state restored before every baseline, parity, profiling, and benchmark run. If isolation cannot be verified, record the affected measurements as pending.

Done when: telemetry file exists, `census.before.scanned` is `true`, and `legacy_baseline` is logged. The scanner reads C/C++, Fortran, Python, Java/Kotlin, shell, R, and JS/TS files only. For another legacy language, `scanned` stays `false`: record the before-census as unsupported in blueprint section 6 and in the final report, then continue; the report shows the before census as not measured. For a blueprint-only request, skip the build and run; Stage 0 is done when the scan is recorded, and the blueprint lists the baseline as pending. For a full migration where isolation cannot be verified, Stage 0 is done when the scan is recorded and the unverified resource is identified. `telemetry.py` has no pending field: list each pending run and its unverified resource in blueprint section 6 and in the final report. Continue to Stage 1 and Stage 2, keep every run that needs the same workload pending, and report the gaps. Omit `--complete` while any such run is pending.

## Stage 1: Audit And Architectural Blueprint

1. Start the `blueprint` bucket; this ends `discovery` automatically.
2. Audit for latent legacy bugs (unchecked errors, silent overflow, shared mutable state, ordering assumptions, encoding bugs) and Go opportunities. Log each with `telemetry.py log-opportunity`.
3. Write the 6-section blueprint defined in the guide to `{workspace_dir}/blueprint.md`.

Done when: every latent bug has a `file:line` reference, and every legacy module appears in the mapping table.

## Stage 2: Go Implementation, Verification, Performance, Report

Follow the recipes in [references/workflow_and_telemetry_guide.md](references/workflow_and_telemetry_guide.md).

### Stage 2.1: Scaffold and port (`rewrite`)

1. Start the `rewrite` bucket. Run `go mod init` with the agreed module path. Use `cmd/<binary>/main.go` for entry points and `internal/` for non-public packages.
2. Build the deterministic parity layer first: a port of the legacy PRNG or a seeded fixture loader, plus stable output ordering and formatting.
3. Port packages in dependency order. Keep files at `<= 400` LOC. Write godoc for every exported identifier and runnable `Example` functions for core APIs.
4. Build with `-pgo=off` (omit the flag on Go before 1.20, which has no PGO), benchmark the same workload, and log `--stage idiomatic_go`.

### Stage 2.2: Verification crucible (`test_heal`)

1. Start the `test_heal` bucket. Write table-driven unit tests, `Example` tests, and `Fuzz` targets for parsers and boundary math.
2. Run `go vet ./...`, the linter, `go test -race -count=1 -json -coverprofile=cover.out ./...`, and `go tool cover -func=cover.out`.
3. Log every run with `telemetry.py log-test-run`, including lint warnings and race failures. Iterate to `0` failures, `0` lint findings, and `0` races, within the 5-iteration budget.

### Stage 2.3: A/B parity (`parity`)

1. Start the `parity` bucket. Rebuild the Go binary from the current source first (`go test` does not replace it). Run the legacy command and the Go binary on the same `N` seeds or fixtures and diff outputs within the documented epsilon.
2. Log each iteration with `telemetry.py log-parity-run`. When a seed diverges, bisect to the first diverging step, fix the root cause, rebuild the Go binary, and re-run.
3. If Stage 2.2 or 2.3 changed Go behavior, rebuild with `-pgo=off` (no flag on Go before 1.20) and re-log `--stage idiomatic_go`; the new entry replaces the earlier one.

### Stage 2.4: Performance stages (`pgo_bench`)

1. Start the `pgo_bench` bucket. Profile with `pprof` (CPU and alloc), fix the top hot spots, verify tests and parity still pass, and log `--stage optimized_go`.
   Build `idiomatic_go` and `optimized_go` with `-pgo=off` (no flag on Go before 1.20) so a leftover `default.pgo` does not skew them.
2. Collect a CPU profile from the representative workload, save it as `default.pgo` in the main package directory, rebuild, verify tests and parity, and log `--stage pgo`.

### Stage 2.5: Census, story, infographic

1. Re-run Stage 2.2 step 2 on the final source and log it with `log-test-run` using the next unused `--iteration` (reusing a number overwrites that run), so results reflect code changed in Stage 2.3 and 2.4. When the final benchmarked binary is the `pgo` build, run the guide's explicit-profile command (`go test -pgo=cmd/{binary}/default.pgo -race -count=1 -json -coverprofile=cover.out ./...`) instead. Re-run A/B parity on the final benchmarked binary and log it with `log-parity-run` using the next unused `--iteration`. If either re-run leads to a source change, rebuild the final benchmark stage with the same PGO setting, re-log that stage, and repeat both re-runs on the rebuilt binary. Then run `telemetry.py scan-codebase --phase after` on the Go module root with `--coverage-pct`, `--lint-warnings`, and `--race-failures`.
2. Log a before/after code spotlight with `log-spotlight`. Write first-person chapters with `set-story`.
3. Render the report (this closes the active time bucket automatically):

   ```bash
   python3 "{skill_dir}/scripts/telemetry.py" render-infographic \
     --telemetry "{workspace_dir}/migration_telemetry.json" \
     --out "{output_dir}/migration_infographic.html" \
     --scope-summary "{short_summary_of_ported_packages}"
   ```

   Add `--complete` only after the Definition of Done is verified.

4. Report: path to `migration_infographic.html`, the 4 benchmark numbers, test/lint/race/parity results, and every documented exception or remaining gap.

## Bundled Resources

- [`scripts/telemetry.py`](scripts/telemetry.py): telemetry and infographic CLI. Python 3.10+, standard library only.
- [references/workflow_and_telemetry_guide.md](references/workflow_and_telemetry_guide.md): engineering standards, blueprint spec, telemetry recipes, pprof and PGO pipeline.
- [references/infographic_template.html](references/infographic_template.html): HTML template that `render-infographic` fills. Do not read it; the script injects the data.
- [`LICENSE`](LICENSE): Apache-2.0 license for the adapted upstream files.
- Source language files listed in [Source Language Reference](#source-language-reference).
