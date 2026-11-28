# Java Or Kotlin To Go

Read during Stage 0 or Stage 1 when the legacy code is Java or Kotlin on the JVM.

## Semantic Traps

| JVM | Go | Parity risk |
| --- | --- | --- |
| `int` is 32-bit, `long` 64-bit, both wrap | `int` is 64-bit on 64-bit platforms | Use `int32` where the legacy code relies on 32-bit wrap or hashing |
| `>>>` unsigned shift | No `>>>` | Convert to `uint32` or `uint64` before `>>`, and mask the distance like the JVM: `int32(uint32(x) >> (n & 31))`, `int64(uint64(x) >> (n & 63))`. Go does not mask, so `uint32(1) >> 32` is `0` where Java `1 >>> 32` is `1`. The JVM masks `<<` and `>>` distances the same way |
| `char` is UTF-16 code unit, `String.length()` counts units | `string` is UTF-8 bytes | Match surrogate-pair behavior when indexes are exposed in output |
| `Math.round` is `floor(x + 0.5)`, so halves round toward +Infinity | `math.Round` rounds half away from zero | Differs for negative halves (`-2.5` gives `-2` vs `-3`); port the exact rule |
| `BigDecimal` | No built-in decimal | Use `int64` minor units or `math/big`; never `float64` for money |
| `HashMap` order is unspecified but stable per run | `map` order is random per iteration | Reproduce the legacy output order when it is observable; sort only when the legacy code sorts or the contract ignores order |
| `java.util.Random` LCG | `math/rand` uses other algorithms | Port the 48-bit LCG when outputs depend on draws |
| `Instant`, `ZonedDateTime` | `time.Time` | Map time zones and truncation explicitly |
| `String.format("%.2f")` uses `HALF_UP` | `fmt` uses round-half-even on the binary value | Compare within epsilon, or port decimal formatting |

## Structural Mapping

- **Checked and unchecked exceptions**: return `error`. Typed exceptions become sentinel or typed errors checked with `errors.Is` or `errors.As`. `catch (Exception e)` that only logs is a latent bug. Log it.
- **Class hierarchies**: composition plus small consumer-side interfaces. An abstract base class with a template method becomes a struct that takes a function or small interface.
- **Spring or Guice DI**: constructors with explicit dependencies, wired in `main`. Do not add a DI container.
- **Annotations** (`@Transactional`, `@Cacheable`, `@Scheduled`): make the behavior explicit at the call site or in middleware. Each annotation hides control flow. List them all in the blueprint.
- **`Optional<T>` and Kotlin nullable `T?`**: `(T, bool)`, a pointer, or a meaningful zero value. Do not wrap everything in pointers.
- **Kotlin `data class`**: struct with value semantics. `copy()` becomes a value copy plus field changes.
- **Kotlin `sealed class` or `when`**: interface with an unexported marker method plus a type switch. Add a default case that returns an error.
- **`synchronized`, `ReentrantLock`, `ConcurrentHashMap`**: `sync.Mutex`, `sync.RWMutex`, or a single goroutine that owns the state. `sync.Map` only for its documented use cases.
- **`ExecutorService`, `CompletableFuture`, Kotlin coroutines**: goroutines with `errgroup.Group` and `context.Context`, with a bounded worker count.
- **JPA or Hibernate**: `database/sql` with explicit queries, or a query builder after user approval. Lazy loading and dirty checking disappear. Map every implicit query and transaction boundary.
- **Jackson**: struct tags. Check null vs absent fields, unknown-field handling, and date formats.

## Baseline And Parity Tips

- JIT warm-up dominates short runs. Measure the baseline after warm-up, or run long enough that warm-up is under 5% of wall time, and state which in `--notes`.
- Record JVM flags (`-Xmx`, GC) used for the baseline. Peak RSS of a JVM depends heavily on `-Xmx`.
- For HTTP services, replay the same request set against both versions and diff status, headers that matter, and JSON bodies with sorted keys.
