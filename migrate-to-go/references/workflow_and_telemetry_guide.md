# Engineering Standards, Blueprint Spec, Telemetry Recipes, PGO Pipeline

`{skill_dir}` is the directory that holds `SKILL.md`. Every command below writes to `{workspace_dir}/migration_telemetry.json`. Log each event when it happens, not after the fact.

## Contents

1. [Engineering and verification standards](#1-engineering-and-verification-standards)
2. [Stage 1 blueprint specification](#2-stage-1-blueprint-specification)
3. [Telemetry lifecycle](#3-telemetry-lifecycle)
4. [Performance stages: pprof and Go PGO](#4-performance-stages-pprof-and-go-pgo)
5. [Final census, story, infographic](#5-final-census-story-infographic)

## 1. Engineering And Verification Standards

### 1.1 Idiomatic, safe Go

- Return `error` values. Wrap with `fmt.Errorf("...: %w", err)`. Do not `panic` in library code except for programmer errors that cannot happen at runtime.
- Pass `context.Context` as the first parameter of every function that does I/O, blocks, or starts goroutines.
- No package-level mutable state. Pass dependencies through constructors. Wire them in `main`.
- Every goroutine has an owner that waits for it (`sync.WaitGroup` or `errgroup.Group`) and a way to stop it (context cancel or channel close).
- Do not use `unsafe`, cgo, or `//go:linkname`. The census counts each usage. Document any unavoidable usage in the blueprint.
- Accept interfaces at consumer boundaries. Return concrete types. Do not create an interface with one implementation and no test double need.

### 1.2 Four benchmark stages

Before starting a state-changing workload, verify that its database, queues, file output, and outbound integrations point to isolated test resources or fixtures. Seed the legacy and Go environments with equivalent data and restore that state before each run. If isolation or reset cannot be verified, skip the affected runs and record the verification gap.

| Stage | Meaning |
| --- | --- |
| `legacy_baseline` | Legacy program in release mode on the fixed workload |
| `idiomatic_go` | First correct Go port, no performance work |
| `optimized_go` | pprof-guided changes: fewer allocations, preallocated slices and maps, no interface boxing or reflection in hot loops, `strings.Builder` or `bytes.Buffer`, bounded worker pools, struct-of-arrays only where a profile shows cache misses |
| `pgo` | `optimized_go` rebuilt with `default.pgo` (Go 1.20+) |

Run every stage on the same machine, same workload, same input. Report the median of at least 5 runs.

### 1.3 Simplicity

Break up legacy call chains with deep nesting, out-parameters, and global state. Prefer early returns, small functions, and typed domain values. Target average function length `<= 40` LOC and nesting depth `<= 4`.

### 1.4 File hygiene

Target `<= 400` LOC per non-test `.go` file. LOC counts non-blank code and comment lines, matching `scan-codebase`. Hard ceiling: `600` LOC. Split by responsibility, not by line count.

### 1.5 Documentation

Every exported identifier has a godoc comment that starts with its name. Document units, invariants, error conditions, and concurrency safety. Add a runnable `Example` function with an `// Output:` block for each core API. The census counts `Example` functions as `doc_tests`.

### 1.6 Verification crucible

| Check | Command | Target |
| --- | --- | --- |
| Build | `go build ./...` | Success |
| Vet | `go vet ./...` | `0` findings |
| Lint | `staticcheck ./...` or `golangci-lint run` | `0` findings |
| Tests, race detector, coverage | `go test -race -count=1 -json -coverprofile=cover.out ./...` then `go tool cover -func=cover.out` | `0` failures, `0` races, `>= 90%` statements |
| Fuzz | `go test -run='^$' -fuzz=FuzzX -fuzztime=30s ./pkg` | No new crashers |

Go reports statement coverage, not branch coverage. Store the statement percentage in `--coverage-pct` and say so in the report.

Count `lint_warnings` as `go vet` findings plus linter findings. Count `race_failures` as the number of `WARNING: DATA RACE` reports.

### 1.7 Parity and determinism

Run the legacy baseline and the Go binary side by side on `N` seeds or fixtures (default `N = 100` for seeded programs, every fixture for fixture-driven programs). Compare within the epsilon documented in the blueprint and the harness configuration. Log the largest absolute difference actually observed with `--max-abs-error` (`0` for an exact match), not the epsilon itself. Common Go divergence sources:

- **Fused multiply-add**: the Go spec lets the compiler fuse `x*y + z` into one rounding, and it does on some architectures such as arm64. Force separate rounding with an explicit conversion: `float64(x*y) + z`.
- **PRNG**: `math/rand` and `math/rand/v2` do not match other languages' generators. Port the legacy algorithm (for example Mersenne Twister or Java's LCG) when outputs depend on random draws.
- **Map iteration order**: Go randomizes it. When legacy output order is observable, reproduce the legacy enumeration order (for example, keep an ordered key slice). Sort keys only when the legacy code sorts or the output contract ignores order.
- **Integer semantics**: division truncates toward zero, `%` takes the sign of the dividend, and fixed-size integers wrap on overflow.
- **Text**: strings are UTF-8 bytes. `len(s)` counts bytes, not characters.
- **Formatting**: `strconv.FormatFloat(f, 'g', -1, 64)` and `fmt` differ from other languages' default float printing. Match the legacy format explicitly.
- **JSON**: `encoding/json` sorts map keys, escapes `<`, `>`, `&` by default, and emits `null` for nil slices.

## 2. Stage 1 Blueprint Specification

Write `{workspace_dir}/blueprint.md` with these 6 sections:

1. **Legacy census and latent bugs**: census numbers from `migration_telemetry.json` (LOC, comment %, max file LOC, nesting depth, hazards). List each latent bug with `file:line`, for example unchecked errors, silent overflow, race-prone shared state, or ordering assumptions.
2. **Target Go module layout and mapping table**: module path, `cmd/` and `internal/` packages, and a table that maps every legacy unit:

   | Legacy file::symbol | Target Go package::type/func | Transformation |
   | --- | --- | --- |
   | `app/engine.py::SimEngine` | `internal/engine/stepper.go::Stepper` | class to struct; exceptions to `error`; `<= 400` LOC |

3. **API and call-site modernization**: before (legacy) and after (Go) code for 2-3 real call sites, including error handling and context propagation.
4. **Test, fuzz, and parity strategy**: table-driven tests, `Example` tests, `Fuzz` targets, race detection, coverage target, and the parity harness with `N`, seed source, and epsilon.
5. **Benchmark and PGO plan**: the fixed workload, how to measure wall time and RSS, and the 4-stage plan.
6. **Phased roadmap and open questions**: package porting order and every decision the user should review (module path, Go version, dependency choices), each with the conservative default used until the user answers.

## 3. Telemetry Lifecycle

Shorthand used below:

```bash
T() { python3 "{skill_dir}/scripts/telemetry.py" "$@"; }  # function, not a variable: zsh does not word-split "$T"
L="{workspace_dir}/migration_telemetry.json"
```

Valid buckets: `discovery`, `blueprint`, `rewrite`, `test_heal`, `parity`, `pgo_bench`. `start-bucket` closes the active bucket automatically.

### Step A: init and scan legacy code (`discovery`)

```bash
T init --telemetry "$L" --project-name "{project_name}" --legacy-lang "{legacy_language}" \
  --source-url "{github_url_or_path}"
T start-bucket --telemetry "$L" --bucket discovery
T scan-codebase --telemetry "$L" --phase before --dir "{legacy_src_dir}"
```

The legacy scan skips test files (`test_*.py`, `*_test.py`, `*.test.*` and `*.spec.*` JS/TS, `*Test.java`, `*Tests.kt`, and `__tests__/`), so both censuses compare production code. Point `--dir` at the production source when tests live elsewhere under other names.

When resuming an interrupted migration, skip `init` and keep the existing file. `init` refuses to overwrite it; `--force` discards all recorded history. If the ledger still has an active bucket from the interrupted session, restart timing with `start-bucket --discard-active --bucket <name>`: it drops the open interval instead of counting the time between sessions. To credit work done in that interval, first run `end-bucket --bucket <active> --minutes <saved total + recovered minutes>`, where the saved total is the bucket's `_bucket_seconds` value in minutes. `--minutes` sets the bucket total and discards the open interval, so pass the sum, not only the recovered minutes. Then run `start-bucket --bucket <name>`.

Measure the baseline. Use the median of at least 5 runs.

| Platform | Command | Peak RSS field |
| --- | --- | --- |
| Linux | `/usr/bin/time -v {cmd}` | `Maximum resident set size (kbytes)`, divide by 1024 |
| macOS | `/usr/bin/time -l {cmd}` | `maximum resident set size` in bytes, divide by 1048576 |

For a long-running service, start it, replay a fixed request set with a load tool or a Go client, record total wall time for that set, and read peak RSS from `VmHWM` in `/proc/<pid>/status` (Linux) after the replay, or start the service under `/usr/bin/time -v` or `-l` and stop it after the replay. `ps -o rss` reports current RSS, not peak. When sampling is the only option, record the sampled maximum and the sampling interval in `--notes`.

```bash
T log-benchmark --telemetry "$L" --stage legacy_baseline \
  --label "1. Legacy {legacy_language} Baseline" \
  --wall-time-ms {legacy_ms} --peak-rss-mb {legacy_rss_mb} \
  --notes "Median of 5 runs on {workload}."
```

### Step B: opportunities and latent bugs (`blueprint`)

```bash
T start-bucket --telemetry "$L" --bucket blueprint
T log-opportunity --telemetry "$L" --category latent_bug \
  --title "Order total silently loses cents" --file "billing/total.py:88" \
  --description "Float accumulation of currency; Go port uses int64 cents."
```

Valid `--category` values: `latent_bug`, `performance`, `safety`, `hygiene`, `architecture`.

### Step C: Go rewrite (`rewrite`)

```bash
T start-bucket --telemetry "$L" --bucket rewrite
```

After the first correct port, benchmark the same workload and log `--stage idiomatic_go`. If test healing or parity fixes later change Go behavior, re-measure and log `--stage idiomatic_go` again; the new entry replaces the earlier one.

### Step D: test runs and self-healing (`test_heal`)

```bash
T start-bucket --telemetry "$L" --bucket test_heal
T log-test-run --telemetry "$L" --iteration 1 \
  --total 42 --passed 34 --failed 8 \
  --coverage-pct 81.5 --lint-warnings 3 --race-failures 1 \
  --failures-summary "19.0% failed (8/42): truncating division in pagination and a race on the shared cache map." \
  --fix-applied "Used floor division helper; guarded cache with sync.RWMutex."
```

Repeat after each fix, up to 5 iterations, targeting `--failed 0`, `--lint-warnings 0`, `--race-failures 0`, and `--coverage-pct >= 90`. Take the counts from the same race-enabled run: add `-json` to it (`go test -race -count=1 -json -coverprofile=cover.out ./...`), count `pass` and `fail` test events, and treat a non-zero exit status with no failed test event (build or package failure) as a failure: for each package with a package-level `fail` event (no `Test` field) but no failed test event, add one to both `--total` and `--failed`, and name the package in `--failures-summary`. If the command exits non-zero before any package `fail` event (for example `-race requires cgo`), add one command-level failure to both `--total` and `--failed`, put the diagnostic in `--failures-summary`, and omit `--coverage-pct` and `--race-failures` because they were not measured. A separate non-race run can include different build-tagged files.

### Step E: A/B parity (`parity`)

```bash
T start-bucket --telemetry "$L" --bucket parity
T log-parity-run --telemetry "$L" --iteration 1 \
  --seeds-tested 100 --seeds-passed 96 --max-abs-error "4.2e-4" \
  --divergence-cause "4 seeds drifted at step 380: arm64 fused x*y+z." \
  --fix-applied "Forced separate rounding with float64(x*y) + z."
```

Log every iteration, including the final clean one (`--divergence-cause "None"`).

## 4. Performance Stages: pprof And Go PGO

```bash
T start-bucket --telemetry "$L" --bucket pgo_bench
```

### 4.1 pprof-guided tuning (`optimized_go`)

1. Write a Go benchmark that runs the representative workload: `func BenchmarkWorkload(b *testing.B)`.
2. Profile:

   ```bash
   go test -run='^$' -bench=BenchmarkWorkload -benchmem -count=10 \
     -cpuprofile=cpu.pprof -memprofile=mem.pprof ./internal/{pkg} | tee before.txt
   go tool pprof -top cpu.pprof
   go tool pprof -sample_index=alloc_space -top mem.pprof
   go build -gcflags=-m=1 ./internal/{pkg} 2>&1 | grep "escapes to heap"
   ```

3. Fix the top hot spots one at a time. Re-run tests, race detector, and parity after each change.
4. Compare with `benchstat before.txt after.txt` when `golang.org/x/perf/cmd/benchstat` is available.
5. Build with `go build -pgo=off -o bin/{binary} ./cmd/{binary}` and measure that binary on the baseline workload, then log `--stage optimized_go`. A `default.pgo` left from an earlier run would otherwise apply PGO to this stage. Build `idiomatic_go` with `-pgo=off` for the same reason. Go releases before 1.20 have no `-pgo` flag and never apply a profile: omit `-pgo=off` there.

### 4.2 Go Profile-Guided Optimization (`pgo`)

Requires Go 1.20 or later (`go version`). Go 1.20 ships PGO as a preview with `-pgo=off` as the default, so pass the profile explicitly there (step 3). If the toolchain is older than 1.20, log `pgo` as omitted in `--notes` of `optimized_go` and report it.

1. Collect a CPU profile of the representative workload from the `optimized_go` binary:
   - Batch or CLI: add a `-cpuprofile` flag that calls `pprof.StartCPUProfile`, or use the benchmark profile from 4.1.
   - Service: import `net/http/pprof` on an internal port and fetch `/debug/pprof/profile?seconds=30` under replayed load.
2. Merge several profiles when you have them, and save the result next to the main package:

   ```bash
   go tool pprof -proto run1.pprof run2.pprof run3.pprof > cmd/{binary}/default.pgo
   ```

3. Rebuild. On Go 1.21 and later, `-pgo=auto` is the default and picks up `default.pgo` in the main package directory. On Go 1.20, add `-pgo=cmd/{binary}/default.pgo` to this command:

   ```bash
   go build -o bin/{binary} ./cmd/{binary}
   ```

4. Re-run tests, race detector, and parity on the PGO build. `-pgo=auto` applies a main package's profile only when building that main package, so test targets for other packages would run without it. Pass the profile explicitly, and use this run as the final test log when the PGO binary is the final benchmarked build:

   ```bash
   go test -pgo=cmd/{binary}/default.pgo -race -count=1 -json -coverprofile=cover.out ./...
   ```
5. Measure the binary on the baseline workload and log:

   ```bash
   T log-benchmark --telemetry "$L" --stage pgo \
     --label "4. Go Profile-Guided Optimization (default.pgo)" \
     --wall-time-ms {pgo_ms} --peak-rss-mb {pgo_rss_mb} \
     --notes "default.pgo merged from 3 workload profiles."
   ```

Commit `default.pgo` with the source so CI builds stay reproducible.

## 5. Final Census, Story, Infographic

1. Scan the Go module. The scanner skips `vendor/` and `testdata/`, counts only non-test `.go` files as code, and counts `Example` functions with an `// Output:` comment in `_test.go` files:

   ```bash
   T scan-codebase --telemetry "$L" --phase after --dir "{go_module_root}" \
     --coverage-pct {final_coverage} --lint-warnings {final_lint_warnings} --race-failures {final_race_failures}
   ```

   Omit `--coverage-pct`, `--lint-warnings`, or `--race-failures` to keep the values from the latest `log-test-run`.

2. Log one before/after code spotlight that shows the clearest improvement:

   ```bash
   T log-spotlight --telemetry "$L" \
     --explanation "Exception-driven retry loop became a context-aware loop with wrapped errors." \
     --legacy-file "{legacy_file}" --legacy-code-file "{legacy_snippet_path}" \
     --go-file "{go_file}" --go-code-file "{go_snippet_path}"
   ```

3. Write first-person chapters from the agent's view ("I found...", "On the first test run, X% failed...", "I fixed..."). Use only numbers that are in the telemetry file:

   ```bash
   T set-story --telemetry "$L" \
     --headline "I inherited a {legacy_language} codebase, found {N} latent bugs, healed through {X}% initial test failures, and shipped a {S}x faster PGO-tuned Go port." \
     --intro "{2-3 sentence summary}" \
     --ch1-narrative "{What I found in the legacy code}" \
     --ch2-narrative "{How I laid out packages, kept files <= 400 LOC, and documented APIs}" \
     --ch3-narrative "{Test crucible: initial failure %, root causes, fixes, races found}" \
     --ch4-narrative "{Proving parity across N seeds or fixtures}" \
     --ch5-narrative "{4-stage speedup from baseline to PGO}"
   ```

4. Render the infographic (`render-infographic` closes whichever time bucket is active):

   ```bash
   T render-infographic --telemetry "$L" \
     --out "{output_dir}/migration_infographic.html" \
     --scope-summary "{short_summary_of_ported_packages}"
   ```

Add `--complete` after checking the Definition of Done. The default renders an in-progress report. `render-infographic` computes the 8-dimension scorecard only from logged values. Any dimension without data shows `Not measured`. Never invent values to fill it.
