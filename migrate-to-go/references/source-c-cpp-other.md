# C, C++, Fortran, Shell, Or Other To Go

Read during Stage 0 or Stage 1 when the legacy code is C, C++, Fortran, shell, or a language without its own reference file.

## Semantic Traps

| Legacy | Go | Parity risk |
| --- | --- | --- |
| C/C++ signed overflow is undefined behavior | Signed integers wrap | Legacy output may depend on compiler-specific UB; log each case as a latent bug |
| `int`, `long` sizes vary by platform | Explicit `int32`, `int64` | Match the width the baseline binary actually used |
| Implicit integer promotion and unsigned mixing | No implicit conversion | Write each conversion explicitly and check sign handling |
| `x87` or `-ffast-math` float behavior | IEEE-754 double, possible FMA on some architectures | Record the baseline compiler flags; force rounding with `float64(x*y) + z` where needed |
| `rand()` or custom PRNG | `math/rand` uses other algorithms | Port the exact generator |
| Fortran arrays are column-major and 1-based | Slices are row-major and 0-based | Keep a flat slice with an explicit index function; test the index math directly |
| Fortran `COMMON` blocks and `EQUIVALENCE` | No shared aliasing | Turn into an explicit state struct; aliasing tricks are latent bugs |
| Shell word splitting and exit codes | `os/exec` with an argument slice | Never build a command string; match exit codes and stderr text |

## Structural Mapping

- **Manual memory (`malloc`/`free`, `new`/`delete`)**: garbage collection. Keep preallocation for hot loops and reuse buffers. Use `sync.Pool` only when a profile shows allocation pressure.
- **Pointer arithmetic and raw buffers**: slices with bounds checks. Do not use `unsafe` to remove bounds checks. Restructure loops so the compiler can prove bounds instead.
- **RAII and destructors**: `defer` for cleanup, `io.Closer` for resources.
- **Templates**: generics with constraints, or concrete types when only one or two instantiations exist.
- **Macros**: constants, small functions, or generics. Inlining is the compiler's job.
- **Virtual inheritance**: composition plus small interfaces.
- **Error codes and `errno`**: return `error`. Unchecked return codes are latent bugs.
- **pthreads, OpenMP**: goroutines with a bounded worker pool sized by `runtime.GOMAXPROCS(0)`, results gathered in index order for deterministic output.
- **SIMD intrinsics**: Go has no portable SIMD in the standard library. Write simple loops the compiler can optimize, measure, and report the gap honestly. Do not add assembly or cgo without user approval; both count as `unsafe/cgo` usages.
- **Shell pipelines**: one Go binary with explicit steps, or `os/exec` calls with argument slices and checked exit codes.
- **Linked native libraries**: prefer a pure-Go library. Keeping cgo needs user approval and is documented in the blueprint.

## Baseline And Parity Tips

- Build the baseline with the project's release flags (`-O2`/`-O3`, `CMAKE_BUILD_TYPE=Release`) and record them in `--notes`.
- Expect Go to be slower than hand-tuned C/C++ kernels in some cases. Report the measured numbers honestly; the scorecard shows a slowdown as `Slower`.
