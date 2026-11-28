# Python To Go

Read during Stage 0 or Stage 1 when the legacy code is Python.

## Semantic Traps

| Python | Go | Parity risk |
| --- | --- | --- |
| `int` is unbounded | `int64` wraps on overflow | Use `math/big` where values can exceed 2^63, or prove bounds and log them |
| `a // b` floors | `a / b` truncates toward zero | Port a `floorDiv` helper for negative operands |
| `a % b` takes the divisor's sign | `%` takes the dividend's sign | Port a `floorMod` helper |
| `round()` rounds half to even | `math.Round` rounds half away from zero | Use `math.RoundToEven` |
| `str` indexes code points | `string` indexes bytes | Use `[]rune` or `utf8` when indexing or slicing by character |
| `dict` keeps insertion order | `map` order is random | Keep an ordered key slice wherever iteration or serialized output is observable. Sort only where the legacy code sorts or the output contract ignores key order |
| `random` is Mersenne Twister | `math/rand` uses other algorithms | Port MT19937 when outputs depend on draws |
| `json.dumps` keeps insertion order, `", "` separators | `encoding/json` sorts map keys, compact output | Use structs with field order, match separators explicitly |
| `float` repr shortest round-trip | `fmt` `%v` is similar but exponents differ | Compare parsed numbers, not strings, or format explicitly |
| `datetime` naive by default | `time.Time` always has a location | Decide UTC vs local for every field |

## Structural Mapping

- **Exceptions**: return `error`. Map each `except` branch to `errors.Is` or `errors.As` on a sentinel or typed error. A bare `except:` usually hides a latent bug. Log it.
- **Classes**: struct plus methods. Replace inheritance with composition and small consumer-side interfaces. Replace `@dataclass` with a struct and an explicit constructor that validates.
- **Duck typing**: define the interface at the consumer with only the methods it calls.
- **`None`**: use a zero value when it is a valid "absent", or a `(T, bool)` return or pointer when absence must be distinct.
- **Default mutable arguments and module globals**: latent shared-state bugs. Move state into a struct owned by the caller.
- **Decorators**: explicit wrapper functions or middleware (`func(http.Handler) http.Handler`).
- **Generators**: `iter.Seq` (Go 1.23+) or a callback. Use a channel only when the consumer is concurrent.
- **`asyncio`**: goroutines with `errgroup.Group` and `context.Context`. Python's single thread hid races. Run `go test -race`.
- **`threading` with the GIL**: the GIL made some unsynchronized access appear safe. Every shared mutable value needs a mutex or a channel owner in Go.
- **NumPy and pandas**: no direct equivalent. Use plain slices with explicit loops, or `gonum` after user approval. Check float summation order for parity.
- **Dynamic `getattr` and `**kwargs` configuration**: typed config structs plus functional options only when there are many optional settings.

## Baseline And Parity Tips

- Run the baseline with the project's pinned interpreter version and dependency lock.
- `python -X importtime` and `cProfile` show where baseline time goes. Use them to choose the benchmark workload.
- When the program prints floats, compare parsed values within epsilon, not raw text.
