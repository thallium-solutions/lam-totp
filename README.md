# @lam/totp

`@lam/totp` adds two-factor authentication with one-time passwords to the
[Lammergeier programming language](https://github.com/thallium-solutions/lammergeier-lang)
([lammergeier-lang.dev](https://lammergeier-lang.dev)): RFC 6238 TOTP and
RFC 4226 HOTP codes compatible with Google Authenticator, Microsoft
Authenticator, 1Password, Authy and other apps, `otpauth://` enrolment
links, the QR code users scan, and one-time recovery codes.

Everything an application needs between "the user turns on MFA" and "the
code is accepted" is here, as pure functions: the package never touches a
database. The application stores the secret (preferably sealed, for example
with [`@lam/keyring`](https://github.com/thallium-solutions/lam-keyring)),
the last accepted time step and the recovery-code hashes in its own tables.
Only the Lammergeier and Go standard libraries are used; the QR encoder is
built in, so enrolment pages need no JavaScript library or external service.

## Why a package?

TOTP looks like twenty lines of HMAC, and those twenty lines are easy to get
subtly wrong: codes compared with `==`, a verification window that accepts
the same code twice, Base32 secrets typed with spaces or in lower case, a
label escaped with `+` that some apps show literally, a QR code that the
phone cannot read. This package implements the RFCs with their test vectors,
compares in constant time, returns the matched time step so the application
can refuse replays, and checks its QR output module by module against two
reference encoders.

## Features

- `Totp(digits=6, period=30, algorithm="SHA1")` and `Hotp(digits=6,
  algorithm="SHA1")`: HMAC-SHA1, HMAC-SHA256 and HMAC-SHA512, 6 to 8
  digits, any period; `codeAt`, `code`, `stepAt`, `remaining`, `validate`.
- `verify(secret, code, nowUnix, lastStep, window)` returns the matched
  time step (or `-1`): steps not newer than `lastStep` are refused (replay
  guard), the earliest matching step wins, every candidate is computed and
  compared in constant time. HOTP verification has a look-ahead for
  counter resynchronisation.
- Base32 secrets (RFC 4648): `Totp.newSecret(bytes=20)` from `crypto/rand`,
  case-insensitive input with spaces and optional padding, unpadded output,
  `OtpSecret.fromHex` for hexadecimal keys.
- `otpauth://totp/...` and `otpauth://hotp/...` links (Key Uri Format) with
  issuer, account, algorithm, digits, period, counter and image, correctly
  percent-encoded; `OtpAuth.parse` reads them back with typed errors.
- `QrCode`: dependency-free ISO/IEC 18004 encoder (byte mode, levels L, M, Q,
  H, versions 1-40, automatic mask selection) rendering SVG, a
  `data:image/svg+xml` URI for `<img src>`, or text for terminals.
- `RecoveryCodes`: grouped random codes (`k7m2q-x9pfd`), SHA-256 or
  HMAC-SHA-256 lookup digests and salted hashes for storage, constant-time
  `matches`/`find`/`consume`.
- A drop-in for the TOTP code of the managed-file-transfer application it
  was extracted from: same secrets, codes, step semantics, replay guard and
  recovery-code hashes (verified by `tests/test_mft_compat.lam`).

## Requirements

- `lamc` 3.0 or newer (`>=3.0, <5`).
- No Go module dependencies.

## Installation

Add the release to `lamlib.toml`:

```toml
[dependencies]
"@lam/totp" = { git = "https://github.com/thallium-solutions/lam-totp.git", ref = "1.0.1" }
```

or install it directly:

```bash
lamc install https://github.com/thallium-solutions/lam-totp.git@1.0.1
lamc install ../lam-totp          # a local checkout
```

Every form installs to `extlibs/@lam/totp`:

```lammergeier
from @lam/totp import Totp, Hotp, OtpSecret, OtpAuth, QrCode, RecoveryCodes
```

## Quick start

Enrolment: create a secret, show the QR code, and turn MFA on once the user
has typed a code from the app (which proves the app has the secret).

```lammergeier
from @lam/totp import Totp, QrCode
from lamerrors import Result

func enrolmentPage(email: str) -> Result[str] {
    secret: str = Totp.newSecret()        # 160 random bits, Base32
    # ... store ``secret`` (sealed) as the account's pending MFA secret ...
    link: str = Totp().uri(secret, "ACME Files", email)
    qr: QrCode = QrCode.encode(link)?     # level M, smallest version
    return Result.Ok(f"<img alt=\"Scan with your authenticator app\" src=\"{qr.toDataUri()}\"><p>Or type the key: <code>{secret}</code></p>")
}
```

Verification: accept a code at most once by storing the step it matched.

```lammergeier
from @lam/totp import Totp

#- ``lastStep`` is the account's last accepted step (0 before the first
   sign-in). Returns the new value to store, or -1 to refuse. -#
func checkCode(secret: str, code: str, nowUnix: int, lastStep: int) -> int {
    return Totp().verify(secret, code, nowUnix, lastStep)
}

func main() {
    secret: str = "JBSWY3DPEHPK3PXP"
    now: int = 1760000000
    code: str = Totp().code(secret, now)   # what the phone shows
    step: int = checkCode(secret, code, now, 0)
    print(step > 0)                                    # true
    print(checkCode(secret, code, now + 5, step))      # -1: replay refused
}
```

Persist the step with a conditional update so two concurrent requests
cannot both use one code, for example
`UPDATE accounts SET mfa_last_step = ? WHERE id = ? AND mfa_last_step < ?`
and treat "0 rows updated" as a refusal.

## API reference

All Lammergeier packages of a program are compiled into one Go package, so
an application must not declare its own top-level `Totp`, `Hotp`,
`OtpSecret`, `OtpAuth`, `QrCode` or `RecoveryCodes`, nor functions named
`newTotp`, `newHotp`, `newOtpSecret`, `newOtpAuth`, `newQrCode` or
`newRecoveryCodes` (the Go constructors of those classes); `lamc` reports
such a clash at build time. The package's raw Go helpers all start with
`totp`.

Codes and secrets are `str`. Methods that can only fail on bad input return
an empty value instead of raising (`codeAt` returns `""`, `verify` returns
`-1`); `validate()` and the `Result`-returning functions explain why.

| Error kind | Raised by | Meaning |
|---|---|---|
| `OtpConfigError` | `validate`, `OtpAuth.parse` | unsupported algorithm, digits outside 6-8, period below 1, negative counter, unknown OTP type |
| `OtpSecretError` | `OtpSecret.decode`, `OtpSecret.fromHex`, `OtpAuth.parse` | the secret is not Base32 (or the key not hexadecimal) |
| `OtpAuthError` | `OtpAuth.parse` | not an `otpauth://` link, missing label, account, secret or HOTP counter, malformed encoding or numbers |
| `QrCodeError` | `QrCode.encode`, `svg`, `dataUri` | data too long for the version range, bad level, version or mask |
| `RecoveryCodeError` | `RecoveryCodes.generate` | invalid count, length, grouping, alphabet or separator |
| `InvalidRecoveryCode` | `RecoveryCodes.consume` | the code does not match any stored hash |

### `Totp`

`Totp(digits=6, period=30, algorithm="SHA1")` — RFC 6238 with T0 = 0. The
algorithm is case-insensitive (`"sha-256"` works) and stored canonically
(`SHA1`, `SHA256`, `SHA512`). Fields: `digits`, `period`, `algorithm`.

| Method | Result |
|---|---|
| `Totp.newSecret(bytes=20)` (static) | `str`: `bytes` random bytes as unpadded Base32 (20 bytes = 32 characters; values below 16 are raised to 16) |
| `validate()` | `Result[bool]`: `Ok(true)` or `OtpConfigError` |
| `stepAt(unix)` | `int`: `floor(unix / period)` |
| `remaining(unix)` | `int`: seconds until the code of `unix` expires (1..`period`) |
| `codeAt(secret, step)` | `str`: the zero-padded code of time step `step` (`""` for a bad secret or configuration or a negative step) |
| `code(secret, unix)` | `str`: the code valid at `unix` |
| `verify(secret, code, nowUnix, lastStep=-1, window=1)` | `int`: the step in `stepAt(nowUnix) ± window` whose code equals `code` and that is greater than `lastStep`, or `-1`. Whitespace in `code` is ignored; anything but exactly `digits` digits is refused |
| `uri(secret, issuer, account, image="")` | `str`: `otpauth://totp/...` link |

Keep `window` small: 1 (the default, ±30 s) covers ordinary clock drift and
the time it takes to type a code.

### `Hotp`

`Hotp(digits=6, algorithm="SHA1")` — RFC 4226 counter-based codes.

| Method | Result |
|---|---|
| `Hotp.newSecret(bytes=20)` (static) | `str`: as `Totp.newSecret` |
| `validate()` | `Result[bool]` |
| `codeAt(secret, counter)` | `str`: the code of `counter` |
| `verify(secret, code, counter, lookAhead=0)` | `int`: the counter in `counter..counter+lookAhead` whose code equals `code`, or `-1`. Store the result + 1 as the next expected counter |
| `uri(secret, issuer, account, counter=0, image="")` | `str`: `otpauth://hotp/...` link |

### `OtpSecret`

Static helpers for RFC 4648 Base32 secrets. Raw key bytes are carried in a
`str`, like `lambase64`.

| Method | Result |
|---|---|
| `OtpSecret.generate(bytes=20)` | `str`: same as `Totp.newSecret` |
| `OtpSecret.normalize(secret)` | `str`: upper case, no whitespace, no padding; `""` when not Base32 |
| `OtpSecret.isValid(secret)` | `bool` |
| `OtpSecret.decode(secret)` | `Result[str]`: the raw key bytes |
| `OtpSecret.encode(raw)` | `str`: unpadded upper-case Base32 of raw bytes |
| `OtpSecret.fromHex(hexKey)` | `Result[str]`: Base32 secret of a hexadecimal key |

### `OtpAuth`

`OtpAuth(secret, issuer="", account="", kind="totp", algorithm="SHA1",
digits=6, period=30, counter=0, image="")` — the settings of a provisioning
link. Fields: `kind`, `secret`, `issuer`, `account`, `algorithm`, `digits`,
`period`, `counter`, `image`.

| Method | Result |
|---|---|
| `OtpAuth.parse(uri)` (static) | `Result[OtpAuth]`: parsed and validated; the secret in canonical form |
| `validate()` | `Result[bool]` |
| `toUri()` | `str` |
| `totp()` / `hotp()` | a `Totp` / `Hotp` with these settings |
| `qrCode(ecc="M")` | `Result[QrCode]` of `toUri()` |

Links are written as
`otpauth://totp/ISSUER:ACCOUNT?secret=...&issuer=ISSUER&algorithm=SHA1&digits=6&period=30[&image=...]`
(`counter` instead of `period` for HOTP). Issuer and account are
percent-encoded separately (UTF-8, RFC 3986 unreserved characters and `@`
kept, spaces as `%20`, a `:` inside them as `%3A`), so apps display them
correctly. `parse` also accepts `%3A` as the separator, spaces before the
account, `+` for spaces in parameters, any case for the scheme, type and
algorithm, and padded or lower-case secrets; the `issuer` parameter wins
over the label prefix.

### `QrCode`

| Method | Result |
|---|---|
| `QrCode.encode(text, ecc="M", minVersion=1, maxVersion=40, mask=-1)` (static) | `Result[QrCode]`: the UTF-8 bytes of `text` in byte mode, smallest version that fits, lowest-penalty mask (or `mask` 0-7) |
| `QrCode.svg(text, ecc="M")` / `QrCode.dataUri(text, ecc="M")` (static) | `Result[str]`: encode and render with the defaults below |
| `toSvg(scale=4, border=4, dark="#000000", light="#ffffff")` | `str`: one `<path>` of dark modules, `border` modules of quiet zone, `scale` pixels per module (`0` omits `width`/`height`), attribute-escaped colours, `light=""` for a transparent background |
| `toDataUri(...)` | `str`: `data:image/svg+xml;base64,...` of `toSvg(...)` |
| `toText(border=2, invert=false)` | `str`: Unicode half blocks, two module rows per line |
| `rows()` | `list[str]`: `1` = dark, `0` = light |
| `isDark(x, y)` | `bool` (`false` outside the symbol) |
| `penalty()` | `int`: ISO/IEC 18004 mask penalty of the symbol |

Fields: `version`, `size` (4 × version + 17), `ecc`, `mask`, `modules`
(row-major `list[bool]`). Inspection helpers (static): `capacity(version,
ecc)`, `formatBits(ecc, mask)`, `versionBits(version)`,
`reedSolomon(data, degree)`, `alignmentPositions(version)`.

An otpauth link of 100-150 characters is a version 6-8 symbol at level M
(41-49 modules); with the default `scale` of 4 and quiet zone of 4 it is
about 200-230 pixels wide. Level M (15 % of the codewords recoverable) is the
usual choice for screens; use `ecc="Q"` or `"H"` for printed material.

### `RecoveryCodes`

| Method | Result |
|---|---|
| `RecoveryCodes.generate(count=10, length=10, groupSize=5, alphabet=defaultAlphabet(), separator="-")` | `Result[list[str]]`: distinct codes such as `k7m2q-x9pfd` |
| `RecoveryCodes.defaultAlphabet()` | `"23456789abcdefghjkmnpqrstuvwxyz"` (31 symbols, no `0 o 1 l i`) |
| `RecoveryCodes.normalize(code)` | `str`: lower case, ASCII letters and digits only |
| `RecoveryCodes.digest(code, key="")` | `str`: lookup digest (hex) |
| `RecoveryCodes.hash(code)` | `str`: salted hash `sha256$<salt hex>$<hash hex>` |
| `RecoveryCodes.matches(code, stored, key="")` | `bool`, constant time |
| `RecoveryCodes.find(code, stored, key="")` | `int`: index of the matching hash, or `-1` (every entry is checked) |
| `RecoveryCodes.consume(code, stored, key="")` | `Result[list[str]]`: `stored` without the matching hash, or `InvalidRecoveryCode` |

**Storage scheme.** Codes are normalised first (`K7M2Q X9PFD`,
`k7m2q-x9pfd` and `k7m2qx9pfd` are the same code). Then either:

- **Lookup digest** — `digest(code, key)`: `hex(HMAC-SHA-256(key,
  normalized))`, or `hex(SHA-256(normalized))` when `key` is `""`.
  Deterministic, so the table can be queried with `WHERE code_hash = ?` and
  a unique index. With a server-side key (kept outside the database) a
  stolen table cannot be brute-forced offline.
- **Salted hash** — `hash(code)`: `sha256$` + 16 random bytes of salt (hex)
  + `$` + `hex(SHA-256(salt || normalized))`. Load the account's unused
  hashes and call `find`/`consume`.

`matches` recognises both forms. The default codes carry about 49.5 bits of
entropy (10 symbols of 31), far beyond what can be guessed online with the
sign-in throttling every MFA endpoint needs.

## Examples

### Reading back a scanned link

```lammergeier
from @lam/totp import OtpAuth
from lamerrors import Result

func describe(link: str) -> Result[str] {
    auth: OtpAuth = OtpAuth.parse(link)?
    code: str = auth.totp().code(auth.secret, 1760000000)
    return Result.Ok(f"{auth.issuer} / {auth.account}: {code} ({auth.digits} digits, {auth.period} s, {auth.algorithm})")
}
```

### HOTP with resynchronisation

```lammergeier
from @lam/totp import Hotp

#- ``expected`` is the stored next counter; returns the new one, or -1. -#
func useToken(secret: str, code: str, expected: int) -> int {
    matched: int = Hotp().verify(secret, code, expected, 10)
    return matched + 1 if matched >= 0 else -1
}
```

### Recovery codes in an application table

```lammergeier
from @lam/totp import RecoveryCodes
from lamerrors import Result

#- Returns the codes to show once and the digests to insert, e.g. into
   mfa_recovery_codes(account_id, code_hash, used_at). -#
func issueRecoveryCodes(pepper: str) -> Result[list[list[str]]] {
    codes: list[str] = RecoveryCodes.generate()?
    digests: list[str] = [RecoveryCodes.digest(code, pepper) for code in codes]
    return Result.Ok([codes, digests])
}

# Sign-in with a recovery code: mark one row used, atomically.
#   UPDATE mfa_recovery_codes SET used_at = now()
#    WHERE account_id = ? AND code_hash = ? AND used_at IS NULL
# with code_hash = RecoveryCodes.digest(input, pepper); 1 row = accepted.
```

Without a database index, keep salted hashes in a list and use
`consume`:

```lammergeier
from @lam/totp import RecoveryCodes
from lamerrors import Result

func redeem(input: str, hashes: list[str]) -> Result[list[str]] {
    left: list[str] = RecoveryCodes.consume(input, hashes)?
    # ... store ``left`` in place of ``hashes`` (compare-and-swap) ...
    return Result.Ok(left)
}
```

### A QR code in a terminal

```lammergeier
from @lam/totp import Totp, QrCode

func main() {
    link: str = Totp().uri(Totp.newSecret(), "ACME CLI", "ada@example.com")
    print(QrCode.encode(link, "L").unwrap().toText())
}
```

### Migrating from managed-file-transfer's `Totp`

| managed-file-transfer (`lib/mft/team.lam`) | `@lam/totp` |
|---|---|
| `Totp.newSecret()` | `Totp.newSecret()` |
| `Totp.codeAt(secret, step)` | `Totp().codeAt(secret, step)` |
| `Totp.matchStep(secret, code, now, lastStep)` (0 = no match) | `Totp().verify(secret, code, now, lastStep)` (-1 = no match; `step > 0` checks keep working) |
| `Totp.uri(secret, issuer, account)` | `Totp().uri(secret, issuer, account)` (same settings; spaces as `%20`, parameters in a fixed order) |
| recovery code generation in `Mfa.enable` | `RecoveryCodes.generate()` |
| `Digest.sha256Hex(clean(code))` for `code_hash` | `RecoveryCodes.digest(code)` (identical for existing rows) |

## Security notes

- **Replay.** A TOTP code stays valid for its whole window (90 s with the
  default window of 1). Always pass the stored `lastStep` and store the
  returned step with a conditional update; otherwise a code observed over a
  shoulder or phished can be reused.
- **Throttle attempts.** A 6-digit code has a one-in-a-million chance per
  guess and three codes are valid at once. Lock the second factor after a
  few failures (per account, not only per IP address).
- **Protect secrets at rest.** The TOTP secret is a password equivalent:
  seal it (for example with `@lam/keyring`) and never log it. Show it only
  during enrolment.
- **Constant time.** Codes and hashes are compared with
  `crypto/subtle`; TOTP verification computes every candidate in the
  window whether or not an earlier one matched. Input length and whether
  the input is well formed are not secret and are checked first.
- **Secret strength.** `newSecret` uses `crypto/rand` and never produces
  less than 128 bits (RFC 4226 section 4); 160 bits is the default.
- **SHA-1 is fine here.** HOTP/TOTP use HMAC-SHA-1, whose security does
  not depend on SHA-1 collision resistance. Many apps ignore the
  `algorithm`, `digits` and `period` parameters, so keep the defaults unless
  you control the authenticator.
- **Recovery codes** are shown once; store only digests or hashes, delete
  the old set when generating a new one, and let a code work exactly once
  (`consume`, or an `UPDATE ... AND used_at IS NULL`).
- **Clocks.** TOTP needs the server clock to be right; run NTP. `nowUnix`
  is a parameter so tests and replays are deterministic.

## Testing

```bash
python3 tests/run_lamtotp_tests.py --verbose
python3 tests/run_lamtotp_tests.py --verbose qrcode otpauth   # a subset
```

The runner uses `lamc` from `PATH` (3.0 or newer), stages this checkout as
`extlibs/@lam/totp` in a temporary directory, compiles each
`tests/test_*.lam` program without caches and compares its output with the
`# expect:` lines. The suites cover the RFC 4226 and RFC 6238 test vectors
for every algorithm, windows and the replay guard, RFC 4648 Base32 vectors,
otpauth building, parsing and round trips, recovery codes with known-answer
digests, managed-file-transfer compatibility (its implementation embedded
and compared on thousands of inputs) and a composed enrolment and sign-in
scenario.

QR codes are checked against published values (the Thonky tutorial's
Reed-Solomon examples, the ISO/IEC 18004 format and version information
tables, alignment positions and capacities) and against reference encoders:
`tests/test_qr_reference.lam` holds full matrices, mask penalties and, for
every version 1-40 and level, the capacity, the chosen mask and a digest of
the matrix produced by [segno](https://github.com/heuer/segno), each matrix
cross-checked with [python-qrcode](https://github.com/lincolnloop/python-qrcode)
when the fixture was generated. Regenerate it with
`tests/fixtures/generate_qr_reference.py` (instructions inside); the
reference encoders are not needed to run the tests.

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) and
[NOTICE](NOTICE) (the QR encoder adapts MIT- and BSD-licensed code). Release
history is recorded in [CHANGELOG.md](CHANGELOG.md).
