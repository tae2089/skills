# Engineering Standards, Blueprint Spec, Go PGO Pipeline & Telemetry Reference

This reference provides the core Go engineering standards, 6-section
Architectural Blueprint specification, exact command recipes for recording
continuous migration telemetry via [`scripts/telemetry.py`](../scripts/telemetry.py),
and the Go `pprof` Profile-Guided Optimization (`default.pgo`) pipeline.

## Table of Contents

-   [1. Core Engineering & Verification Standards](#1-core-engineering--verification-standards):
    Lines 33-159
-   [2. Stage 1 Architectural Blueprint Specification (6 Sections)](#2-stage-1-architectural-blueprint-specification-6-sections):
    Lines 162-202
-   [3. Continuous Telemetry Lifecycle (`scripts/telemetry.py`)](#3-continuous-telemetry-lifecycle-scriptstelemetrypy):
    Lines 205-352
    -   [Step A: Initialize Telemetry & Scan Legacy Codebase (`discovery` Bucket)](#step-a-initialize-telemetry--scan-legacy-codebase-discovery-bucket):
        Lines 212-247
    -   [Step B: Log Opportunities & Latent Legacy Bugs (`blueprint` Bucket)](#step-b-log-opportunities--latent-legacy-bugs-blueprint-bucket):
        Lines 248-272
    -   [Step C: Pure Go Rewrite & Modularization (`rewrite` Bucket)](#step-c-pure-go-rewrite--modularization-rewrite-bucket):
        Lines 273-290
    -   [Step D: Log Every Test Run & Self-Healing Fix (`test_heal` Bucket)](#step-d-log-every-test-run--self-healing-fix-test_heal-bucket):
        Lines 291-323
    -   [Step E: Log A/B Differential Parity Iterations (`parity` Bucket)](#step-e-log-ab-differential-parity-iterations-parity-bucket):
        Lines 324-352
-   [4. Profile-Guided Optimization (PGO) Workflow (`pgo_bench` Bucket)](#4-profile-guided-optimization-pgo-workflow-pgo_bench-bucket):
    Lines 355-457
-   [5. Final Census, First-Person Story & Infographic Generation](#5-final-census-first-person-story--infographic-generation):
    Lines 460-512

--------------------------------------------------------------------------------

## 1. Core Engineering & Verification Standards

Every architectural decision in Stage 1 and every package implemented in Stage 2
should follow these seven engineering objectives:

### 1.1 100% Memory & FFI Safety (`CGO_ENABLED=0`, Zero `unsafe`)

-   Enforce **100% Pure Go** across the entire module:
    -   `0` `import "unsafe"` or `unsafe.*` operations.
    -   `0` `import "C"` (`cgo` FFI bindings), `0` `//go:linkname` or
        `//go:noescape` compiler-directive escapes, and `0` hand-rolled `.s`
        assembly files.
    -   Compile and test production artifacts with `CGO_ENABLED=0`, and verify
        goroutine/shared-state safety under Go's data race detector (`go test
        -race ./...`).
-   Replace legacy raw pointers, manual `malloc`/`new`/`free` calls, unchecked
    array indexing, and mutable globals with bounds-checked Go slices, explicit
    struct value ownership, constructor-injected state, and `context.Context`
    cancellation where I/O or concurrency is present.
-   Verify Pure Go import hygiene programmatically:

    ```bash
    CGO_ENABLED=0 go list -f '{{.ImportPath}}: {{join .Imports ","}}' ./...
    ```

### 1.2 4-Stage Performance Staircase & Go PGO

-   Track and benchmark performance across four explicit checkpoints so the
    contribution of each optimization technique is isolated and quantified:
    1.  **Legacy Baseline (`legacy_baseline`)**: Original implementation
        (`1.0x`).
    2.  **Initial Pure Go (`pure_go`)**: Idiomatic `CGO_ENABLED=0`, zero-`unsafe`
        port with clean slice/struct ownership and no unnecessary inner-loop
        allocations.
    3.  **Data-Oriented SoA & Zero-Alloc (`soa_zero_alloc`)**: Struct-of-Arrays
        contiguous slice layouts, pre-allocated workspace structs/buffers (`0
        allocs/op` in hot loops verified with `go test -bench=. -benchmem` and
        `-gcflags="all=-m"` escape analysis), bounds-check elimination (BCE)
        reslicing hints (`_ = buf[n-1]`), and `sync.Pool` reuse where concurrent
        workers allocate scratch buffers.
    4.  **Profile-Guided Optimization (`pgo_build`)**: Representative CPU
        profiles collected via `runtime/pprof` (`-cpuprofile`), merged via `go
        tool pprof -proto` into `default.pgo`, and compiled with `CGO_ENABLED=0
        go build -pgo=auto -trimpath -ldflags="-s -w"` (unlocking hot-path
        function inlining, devirtualization of interface calls, and tight static
        binaries, optionally paired with `GOAMD64=v3` or `GOARM64=v8.2` on
        matching host hardware).

### 1.3 API, Call-Site & Cognitive Simplification

-   Audit legacy convoluted call trees, deep nesting, out-parameters, implicit
    exceptions/errnos, and global mutable state.
-   Keep `cmd/{binary_name}/main.go` thin (CLI flag parsing, optional
    `-cpuprofile` hook, and exit-code translation only); place domain logic in
    cohesive `internal/` packages (or top-level packages when porting a reusable
    library) with clear names that avoid package stutter (`engine.Stepper`, not
    `engine.EngineStepper`).
-   Reduce average function length and maximum nesting depth using early-return
    guard clauses, explicit `(T, error)` returns wrapped with `fmt.Errorf("...:
    %w", err)`, concrete types internally, and small consumer-owned interfaces
    only where behavior genuinely varies.
-   Do not introduce goroutines unless there is a measured latency, throughput,
    or isolation gain; every goroutine must have a bounded lifetime, explicit
    ownership, and deterministic aggregation order so seed parity never depends
    on scheduler timing.

### 1.4 Modular Rebalancing & File Hygiene (`<= 400` LOC)

-   Format every file with `gofmt`.
-   Keep individual `.go` files (including `*_test.go`, `*_fuzz_test.go`, and
    `example_test.go`) focused and readable: target **<= 400 lines of code
    (LOC)** per file (hard ceiling: **600 LOC**) by decomposing monolithic
    legacy files into cohesive, single-responsibility packages and files.

### 1.5 Comprehensive Documentation & Comment Expansion (`+X%` Docs)

-   Document every package (`// Package <name> ...` in `doc.go` or primary
    package file) and every exported type, constant, method, and function (`//
    SymbolName ...`) following `go doc` / `pkgsite` conventions: purpose,
    invariants, units/coordinate frames, error semantics, and governing
    equations.
-   Provide runnable `Example*` tests (`func Example...()` ending with `//
    Output:` assertions in `example_test.go` or `*_test.go`) so `go test ./...`
    compiles and verifies documentation examples on every run.

### 1.6 Bounded Verification Crucible & Self-Healing Telemetry

-   Target **>= 95% statement coverage** (`go test -coverprofile=coverage.out
    ./...` and `go tool cover -func=coverage.out`) using:
    -   Table-driven unit tests (`t.Run`, `t.Helper()`, `t.TempDir()`).
    -   Integration and golden-path CLI/package tests.
    -   Runnable `Example*` documentation tests (`// Output:`).
    -   Property-based invariant checks (`testing/quick`) and native Go fuzz
        targets (`func Fuzz...(f *testing.F)` verified both across deterministic
        seed corpora via `go test ./...` and bounded fuzzing via `go test
        -fuzz=^FuzzTarget$ -fuzztime=5s ./path/to/pkg`).
    -   Concurrency and static checks: `go test -race ./...` and `CGO_ENABLED=0
        go vet ./...` (plus `staticcheck ./...` when installed).
-   **Log every test run transparently (up to 5 self-healing iterations)**: when
    initial test runs fail (`X%` failed), record the failure count, root cause,
    and self-healing fix via `scripts/telemetry.py log-test-run` before
    rebuilding and re-testing. Never game tests by deleting assertions, adding
    `t.Skip`, or branching production code for tests. If any failures remain
    after 5 iterations, document the remaining failures honestly in telemetry
    rather than looping indefinitely.

### 1.7 Numerical / Epsilon Parity & Determinism

-   Execute both the legacy baseline and the Go binary side-by-side across `N`
    deterministic seeds.
-   Guard against Go-specific determinism pitfalls when matching legacy outputs:
    -   **PRNG Equivalence**: Go's `math/rand/v2` (`PCG` / `ChaCha8`) and legacy
        `math/rand` will not match C++ `std::mt19937`, `minstd_rand`, `rand()`,
        Python `MersenneTwister`, or Fortran `RANDOM_NUMBER`. Implement an exact
        bit-compatible PRNG struct in Pure Go when seed-by-seed parity requires
        identical random streams.
    -   **Map Iteration Order**: Go intentionally randomizes `map` iteration
        order on every run. Never accumulate floating-point sums or emit outputs
        in map iteration order; use index-addressed slices or explicitly sorted
        keys (`slices.Sort`).
    -   **Floating-Point & FMA Precision**: Go on `arm64`/`amd64` may fuse
        floating-point multiply-add expressions (`a*b + c`) unless explicitly
        converted (`float64(a*b) + c`) or matched via `math.FMA(a, b, c)`.
-   Log every parity check (`scripts/telemetry.py log-parity-run`), bisect and
    repair any algorithmic or PRNG discrepancy, and verify parity within a
    documented epsilon tolerance (`--max-abs-error`).

--------------------------------------------------------------------------------

## 2. Stage 1 Architectural Blueprint Specification (6 Sections)

Structure the Stage 1 Markdown blueprint into these six sections:

1.  **Codebase Audit, Legacy Census & Latent Bugs Discovered**:
    -   Present the automated baseline census from `migration_telemetry.json`
        (total LOC, comment %, max file LOC, nesting depth, memory/state
        hazards).
    -   Highlight **Latent Bugs & Undefined Behaviors** uncovered in the
        original code (e.g., uninitialized memory, unchecked division by zero,
        data races, float precision loss, off-by-one boundary reads) with exact
        file and line references.
2.  **Target Pure Go Architecture & Package Graph**:
    -   Proposed Go module layout (`go.mod`, `cmd/{app}/main.go`,
        `internal/...`, `CGO_ENABLED=0`, `0` `unsafe`, every `.go` file `<= 400`
        LOC target).
    -   **Mapping Table** showing where legacy files, classes, and functions
        relocate:

        Legacy File & Symbol (`{legacy_language}`) | Target Go Package, File & Type/Func           | Transformation & LOC Target
        :----------------------------------------- | :-------------------------------------------- | :--------------------------
        `path/to/legacy.cpp::SimEngine`            | `internal/engine/stepper.go::Stepper`         | AoS to SoA slices; `CGO_ENABLED=0`, `0` `unsafe`; `<= 400` LOC
3.  **API Ergonomics & Call-Site Modernization**:
    -   Concrete **Before (`{legacy_language}`) / After (Go)** code examples
        from actual repository call sites showing how legacy out-params, raw
        pointers, or global state become clean, value-oriented Go APIs with
        explicit `(T, error)` returns.
4.  **Test Harness, Fuzz/Property Testing & Parity Strategy**:
    -   Plan for table-driven unit tests, runnable `Example*` doc-tests,
        `testing/quick` & `testing.F` fuzzing, `-race` verification (`>= 95%`
        coverage target), and golden output comparison across `N` deterministic
        seeds within a documented epsilon tolerance.
5.  **4-Stage Benchmarking & Go PGO Pipeline Plan**:
    -   Strategy for measuring the 4-stage speedup staircase (`legacy_baseline`
        -> `pure_go` -> `soa_zero_alloc` -> `pgo_build` via `default.pgo`) plus
        `go test -bench=. -benchmem` allocation verification (`0 allocs/op` on
        inner kernels).
6.  **Phased Execution Roadmap**:
    -   Step-by-step milestones for Stage 2 execution plus any **Open
        Questions**.

--------------------------------------------------------------------------------

## 3. Continuous Telemetry Lifecycle (`scripts/telemetry.py`)

Resolve `{skill_dir}` as the directory containing the `SKILL.md` file you
loaded. Invoke `python3 {skill_dir}/scripts/telemetry.py` at each stage
transition so every metric is grounded in real measurements rather than post-hoc
estimates.

### Step A: Initialize Telemetry & Scan Legacy Codebase (`discovery` Bucket)

Immediately after cloning or locating the legacy repository:

```bash
python3 "{skill_dir}/scripts/telemetry.py" init \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --project-name "{project_name}" \
  --legacy-lang "{legacy_language}"

python3 "{skill_dir}/scripts/telemetry.py" start-bucket \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --bucket discovery

python3 "{skill_dir}/scripts/telemetry.py" scan-codebase \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --phase before \
  --dir "{legacy_src_dir}"
```

After confirming and running the legacy baseline binary
(`{baseline_run_command}`) under `/usr/bin/time -l` (macOS), `/usr/bin/time -v`
(Linux), or a Python `subprocess`/`resource`/`time` measurement harness (note:
macOS `ru_maxrss` is reported in bytes while Linux reports kilobytes — convert
accurately to MB), log the baseline benchmark:

```bash
python3 "{skill_dir}/scripts/telemetry.py" log-benchmark \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --stage legacy_baseline \
  --label "1. Legacy {legacy_language} Baseline" \
  --wall-time-ms {legacy_ms} \
  --peak-rss-mb {legacy_rss_mb} \
  --notes "Original legacy implementation baseline."
```

### Step B: Log Opportunities & Latent Legacy Bugs (`blueprint` Bucket)

When transitioning to Stage 1 (Architectural Blueprint):

```bash
python3 "{skill_dir}/scripts/telemetry.py" start-bucket \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --bucket blueprint
```

For each architectural opportunity, performance bottleneck, memory hazard, or
**latent bug in the original code** discovered during the audit, log it:

```bash
python3 "{skill_dir}/scripts/telemetry.py" log-opportunity \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --category latent_bug \
  --title "Uninitialized boundary state on tick 0" \
  --file "src/solver.cpp:142" \
  --description "Edge cells read uninitialized memory when periodic wrapping is disabled."
```

Valid `--category` values: `latent_bug`, `performance`, `safety`, `hygiene`,
`architecture`.

### Step C: Pure Go Rewrite & Modularization (`rewrite` Bucket)

At the start of Stage 2 implementation:

```bash
python3 "{skill_dir}/scripts/telemetry.py" start-bucket \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --bucket rewrite
```

-   Build all packages with `CGO_ENABLED=0` and zero `unsafe` imports.
-   Check escape analysis (`go build -gcflags="all=-m" ./...`) and microbench
    allocations (`go test -bench=. -benchmem ./...`) when moving from Stage 2
    (`pure_go`) to Stage 3 (`soa_zero_alloc`).
-   Benchmark both the initial idiomatic Pure Go port (`pure_go`) and the
    Struct-of-Arrays / zero-allocation refactor (`soa_zero_alloc`) on the full
    end-to-end baseline workload using `log-benchmark`.

### Step D: Log Every Test Run & Self-Healing Fix (`test_heal` Bucket)

Initial test failures form the core of Chapter 3 ("The Verification Crucible").
Start the `test_heal` bucket and log **every** test execution iteration,
including Iteration 1 where `X%` of tests fail, what caused the failures, and
how you fixed them:

```bash
python3 "{skill_dir}/scripts/telemetry.py" start-bucket \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --bucket test_heal

CGO_ENABLED=0 go test -v -coverprofile=coverage.out ./...
go tool cover -func=coverage.out
go test -race ./...
CGO_ENABLED=0 go vet ./...

python3 "{skill_dir}/scripts/telemetry.py" log-test-run \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --iteration 1 \
  --total 42 \
  --passed 34 \
  --failed 8 \
  --coverage-pct 83.5 \
  --vet-warnings 2 \
  --failures-summary "19.0% failed (8/42): boundary reflection off-by-one and extreme seed NaN handling." \
  --fix-applied "Corrected opposite-direction index LUT and added domain input validation."
```

Repeat `log-test-run` for each rebuild/re-test cycle (up to 5 iterations)
targeting `--failed 0`, `--vet-warnings 0`, `go test -race` clean, and
`--coverage-pct >= 95.0`.

### Step E: Log A/B Differential Parity Iterations (`parity` Bucket)

Start the `parity` bucket and record each side-by-side comparison run across `N`
seeds, including any initial seed divergence and the fix applied:

```bash
python3 "{skill_dir}/scripts/telemetry.py" start-bucket \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --bucket parity

python3 "{skill_dir}/scripts/telemetry.py" log-parity-run \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --iteration 1 \
  --seeds-tested 100 \
  --seeds-passed 96 \
  --max-abs-error "4.2e-4" \
  --divergence-cause "4 seeds drifted beyond 1e-12 epsilon at step 380 due to float32 accumulator rounding and arm64 fused multiply-add." \
  --fix-applied "Promoted reduction accumulator to float64 and forced unfused float64(a*b)+c rounding to match legacy reference precision."

python3 "{skill_dir}/scripts/telemetry.py" log-parity-run \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --iteration 2 \
  --seeds-tested 100 \
  --seeds-passed 100 \
  --max-abs-error "2.1e-14 (<= 1e-12 epsilon)" \
  --divergence-cause "None — 100/100 seeds matched within 1e-12 epsilon." \
  --fix-applied "Verified equivalence across all 100 deterministic seeds."
```

--------------------------------------------------------------------------------

## 4. Profile-Guided Optimization (PGO) Workflow (`pgo_bench` Bucket)

Go's native Profile-Guided Optimization (`-pgo=auto` / `default.pgo`) uses
standard `runtime/pprof` CPU profiles directly with the stock `go` toolchain —
no external LLVM utilities required. After completing test and parity
verification, start the `pgo_bench` bucket:

```bash
python3 "{skill_dir}/scripts/telemetry.py" start-bucket \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --bucket pgo_bench
```

### Step 1: Verify Go Toolchain & CPU Profile Hook

Confirm `go version` (Go 1.21+ enables `-pgo=auto` by default) and ensure
`cmd/{binary_name}/main.go` exposes an opt-in `-cpuprofile` flag wired to
`runtime/pprof.StartCPUProfile` / `defer pprof.StopCPUProfile()` (or profile
representative end-to-end benchmarks via `go test -bench=BenchmarkEndToEnd
-cpuprofile=./pgo-data/bench.pprof`):

```go
if *cpuProfile != "" {
    f, err := os.Create(*cpuProfile)
    if err != nil {
        return fmt.Errorf("create cpu profile: %w", err)
    }
    defer f.Close()
    if err := pprof.StartCPUProfile(f); err != nil {
        return fmt.Errorf("start cpu profile: %w", err)
    }
    defer pprof.StopCPUProfile()
}
```

### Step 2: Build Pre-PGO Release Binary

```bash
mkdir -p ./pgo-data ./bin
CGO_ENABLED=0 go build -pgo=off -trimpath -ldflags="-s -w" \
  -o ./bin/{binary_name}_prepgo ./cmd/{binary_name}
```

### Step 3: Execute Representative Profiling Workloads

Run 3–5 representative seeds or workloads long enough for Go's 100 Hz CPU
profiler to collect meaningful hot-path samples (typically `>= 1–3s` per
profile, repeating iterations inside the workload or benchmark if a single run
takes `< 100ms`):

```bash
./bin/{binary_name}_prepgo -cpuprofile=./pgo-data/seed1.pprof {workload_args_1}
./bin/{binary_name}_prepgo -cpuprofile=./pgo-data/seed2.pprof {workload_args_2}
./bin/{binary_name}_prepgo -cpuprofile=./pgo-data/seed3.pprof {workload_args_3}
```

### Step 4: Merge Profiles into `default.pgo` & Build PGO Binary

Merge the collected `.pprof` profiles using `go tool pprof -proto` into
`default.pgo` inside the `main` package directory (`./cmd/{binary_name}/default.pgo`,
or `./default.pgo` if `package main` is at the module root), then compile with
`-pgo=auto`:

```bash
go tool pprof -proto ./pgo-data/*.pprof > ./cmd/{binary_name}/default.pgo

CGO_ENABLED=0 go build -pgo=auto -trimpath -ldflags="-s -w" \
  -o ./bin/{binary_name} ./cmd/{binary_name}
```

Confirm PGO was embedded in the binary metadata (look for `-pgo=...default.pgo`
in `build` settings):

```bash
go version -m ./bin/{binary_name}
```

> **Optional Host Architecture Tuning & Short-Workload Note**: On `amd64` or
> `arm64` hosts supporting modern SIMD/ISA levels, you may combine PGO with
> `GOAMD64=v3` or `GOARM64=v8.2` (documenting the setting in `--notes` and
> re-verifying epsilon parity, as ISA changes can enable hardware FMA). If the
> CLI workload completes in a few milliseconds and cannot loop internally,
> capture the PGO profile via `go test -run=^$ -bench=BenchmarkRepresentative
> -benchtime=2s -cpuprofile=./pgo-data/bench.pprof ./internal/...` so the
> sampler captures rich call-graph weights, then merge into
> `./cmd/{binary_name}/default.pgo`.

### Step 5: Benchmark Final PGO Binary & Log Stage 4

Re-verify A/B parity on `./bin/{binary_name}`, measure wall-clock time and peak
RSS on the exact baseline workload (without `-cpuprofile` enabled!), and log
`pgo_build`:

```bash
python3 "{skill_dir}/scripts/telemetry.py" log-benchmark \
  --telemetry "{workspace_dir}/migration_telemetry.json" \
  --stage pgo_build \
  --label "4. Profile-Guided Optimization (default.pgo) + Stripped Pure Go" \
  --wall-time-ms {pgo_ms} \
  --peak-rss-mb {pgo_rss_mb} \
  --notes "Profiled via runtime/pprof, merged into default.pgo, and built with CGO_ENABLED=0 -pgo=auto -trimpath -ldflags='-s -w'."
```

--------------------------------------------------------------------------------

## 5. Final Census, First-Person Story & Infographic Generation

Once PGO benchmarking is complete:

1.  **Scan the final Go codebase**:

    ```bash
    python3 "{skill_dir}/scripts/telemetry.py" scan-codebase \
      --telemetry "{workspace_dir}/migration_telemetry.json" \
      --phase after \
      --dir "{go_module_dir}" \
      --coverage-pct {final_coverage_pct} \
      --vet-warnings 0
    ```
2.  **Record a Before/After Code Transformation Spotlight**:

    ```bash
    python3 "{skill_dir}/scripts/telemetry.py" log-spotlight \
      --telemetry "{workspace_dir}/migration_telemetry.json" \
      --explanation "How the legacy hot loop was transformed into a documented, zero-allocation Pure Go SoA kernel." \
      --legacy-file "{legacy_file_path}" \
      --legacy-code "{legacy_snippet}" \
      --go-file "{go_file_path}" \
      --go-code "{go_snippet}"
    ```
3.  **Write the First-Person AI Narrative Chapters**: Write from the AI's
    first-person perspective (`"I found..."`, `"I analyzed..."`, `"On my first
    test run, X% of tests failed..."`, `"I fixed..."`, `"At the end I ran Go
    PGO..."`):

    ```bash
    python3 "{skill_dir}/scripts/telemetry.py" set-story \
      --telemetry "{workspace_dir}/migration_telemetry.json" \
      --headline "“I inherited a {legacy_lang} codebase, uncovered {N} latent bugs, self-healed through {X}% initial test failures, and delivered a {S}x faster PGO-tuned Pure Go port.”" \
      --intro "{2-3 sentence executive summary from AI POV}" \
      --ch1-narrative "{Chapter 1: What I found in the legacy codebase & opportunities/bugs discovered}" \
      --ch2-narrative "{Chapter 2: How I reorganized the package architecture, capped files <=400 LOC, and added +X% godoc & runnable Examples}" \
      --ch3-narrative "{Chapter 3: The test crucible — initial failure %, race/fuzz/vet checks, root causes diagnosed, and self-healing fixes}" \
      --ch4-narrative "{Chapter 4: Proving output parity across N seeds (PRNG, deterministic ordering, float precision)}" \
      --ch5-narrative "{Chapter 5: The 4-stage speedup staircase culminating in default.pgo Profile-Guided Optimization}"
    ```
4.  **End the final timer bucket and render the HTML Infographic**:

    ```bash
    python3 "{skill_dir}/scripts/telemetry.py" end-bucket \
      --telemetry "{workspace_dir}/migration_telemetry.json" \
      --bucket pgo_bench

    python3 "{skill_dir}/scripts/telemetry.py" render-infographic \
      --telemetry "{workspace_dir}/migration_telemetry.json" \
      --out "{output_dir}/migration_infographic.html" \
      --scope-summary "{short_summary_of_ported_scope}"
    ```
