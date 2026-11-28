# TypeScript Or JavaScript (Node) To Go

Read during Stage 0 or Stage 1 when the legacy code is TypeScript or JavaScript on Node.js.

## Semantic Traps

| Node | Go | Parity risk |
| --- | --- | --- |
| `number` is IEEE-754 double | Distinct `int64` and `float64` | Integers above 2^53 already lost precision in the legacy code; decide whether to reproduce or fix, and log it |
| Bitwise ops truncate to signed 32-bit | Operate on the declared type | Use `int32` or `uint32` where legacy code uses `| 0` or `>>> 0` |
| `Math.round` rounds half toward +Infinity | `math.Round` rounds half away from zero | Differs for negative halves; port the exact rule |
| `string` is UTF-16, `.length` counts units | `string` is UTF-8 bytes | Match index semantics when they reach output |
| `undefined` vs `null` vs missing key | One zero value | Use pointers or `(T, bool)` only where the difference changes behavior |
| Object keys enumerate array-index keys in ascending numeric order, then other string keys in insertion order | `map` order is random | Use structs; for dynamic objects whose iteration or serialized order is observable, reproduce that ordering |
| `JSON.stringify` keeps key order, no HTML escaping | `encoding/json` sorts map keys, escapes `<>&` | Use structs, and `SetEscapeHTML(false)` when matching output |
| `Date` holds a UTC millisecond epoch; getters and `toString` use local time | `time.Time` with nanoseconds and a location | Truncate to milliseconds and fix the location for parity |
| `Math.random` is unseeded | Seeded generator | Inject randomness so parity runs can pin it |

## Structural Mapping

- **`try`/`catch` and rejected promises**: return `error`. An unhandled rejection or a `catch` that swallows errors is a latent bug. Log it.
- **`async`/`await` and `Promise.all`**: plain sequential code for sequential awaits. `Promise.all` rejects on the first error while sibling operations keep running; `errgroup.Group` waits for every task, and `errgroup.WithContext` cancels siblings. Use `errgroup` only where that matches the legacy contract; otherwise return the first error through a channel. Every call that does I/O takes `context.Context`.
- **Single-threaded event loop**: Node code never had data races. Go handlers run concurrently. Find every module-level variable, cache, or counter and guard it, then run `go test -race`.
- **Union types and discriminated unions**: interface with an unexported marker method plus a type switch, or a struct with a kind field when the variants share most fields.
- **Optional fields (`?:`)**: zero value when it means absent; pointer only when absent and zero are different.
- **Classes and decorators**: structs plus methods. Decorators (NestJS, TypeORM) become explicit middleware or explicit calls. List every decorator in the blueprint.
- **Express, Fastify, NestJS**: `net/http` with `http.ServeMux` (Go 1.22+ method and path patterns) and middleware functions. Match status codes, error body shape, and header casing.
- **`zod` or `class-validator`**: explicit validation functions on decode, returning field-level errors.
- **`process.env` read everywhere**: one config struct loaded in `main` and passed down.
- **`npm` dependencies**: prefer the standard library. List every third-party Go dependency in the blueprint open questions for user approval.

## Baseline And Parity Tips

- Record the Node version and flags (`--max-old-space-size`). V8 JIT warm-up affects short runs. Say how the baseline handled it in `--notes`.
- For HTTP services, replay the same request set against both versions and diff status codes and JSON bodies with sorted keys.
