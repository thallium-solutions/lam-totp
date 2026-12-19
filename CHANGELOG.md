# Changelog

All notable changes to `@lam/totp` are documented in this file.

## [1.1.0] - 2026-12-19

### Changed

- Requires `lamc` 5.0 (`[compatibility] lamc = ">=5.0, <6"`): the compiler
  written in Lammergeier. No API change. The test runner checks the same
  range.

## [1.0.3] - 2026-11-14

### Tests

- `tests/test_totp_bytes_concurrency.lam`: byte-level boundaries (300 random
  secrets decode to exactly 20 bytes and re-encode to themselves, non-UTF-8
  keys, keys hashed as bytes), the QR byte capacity with two- and four-byte
  characters, non-ASCII input (full-width digits and letters, non-ASCII
  separators and punctuation, emoji issuer and accented account through
  `OtpAuth` and its QR code), a `Totp` and `RecoveryCodes` shared by 48 async
  tasks, and an enrolment service class composing `OtpAuth`, `Totp`, recovery
  codes, `?`, `do/catch` and comprehensions across concurrently enrolled
  users.
- `tests/test_secret.lam` counts the decoded key in bytes
  (`len(bytes(raw))`): `len(raw)` counts characters since lamc 4.14, so the
  test failed whenever random key bytes formed a multi-byte UTF-8 sequence.

## [1.0.2] - 2026-11-03

### Changed

- Compatible with `lamc` 4.x: `compatibility.lamc = ">=3.0, <5"` (test runner too).

## [1.0.1] - 2026-10-21

### Changed

- Requires `lamc` 3.0 (`>=3.0, <4`); tests no longer work around lamc 2.1 limitations.

## [1.0.0] - 2026-10-19

First release, extracted from the `Totp` class and the recovery codes of
`Mfa` in the managed-file-transfer application and extended.

### Added

- `Totp(digits=6, period=30, algorithm="SHA1")`: RFC 6238 time-based codes
  with HMAC-SHA1/SHA256/SHA512 and 6-8 digits; `newSecret(bytes=20)`,
  `validate`, `stepAt`, `remaining`, `codeAt`, `code`, `uri`, and
  `verify(secret, code, nowUnix, lastStep=-1, window=1)` returning the
  matched step (earliest wins, steps not newer than `lastStep` refused,
  constant-time comparisons of every candidate).
- `Hotp(digits=6, algorithm="SHA1")`: RFC 4226 counter-based codes with
  `codeAt`, `verify(secret, code, counter, lookAhead=0)`, `validate`, `uri`.
- `OtpSecret`: RFC 4648 Base32 secrets — `generate`, `normalize`,
  `isValid`, `decode`, `encode`, `fromHex`; case-insensitive input with
  whitespace and optional padding, unpadded upper-case output.
- `OtpAuth`: `otpauth://totp` and `otpauth://hotp` provisioning links with
  issuer, account, algorithm, digits, period, counter and image; `toUri`
  with separate percent-encoding of issuer and account, lenient `parse`
  with typed errors (`OtpAuthError`, `OtpSecretError`, `OtpConfigError`),
  `totp()`, `hotp()`, `qrCode()`.
- `QrCode`: dependency-free ISO/IEC 18004 encoder (byte mode, levels
  L/M/Q/H, versions 1-40, automatic or forced mask) with `toSvg`,
  `toDataUri`, `toText`, `rows`, `isDark`, `penalty` and the static
  helpers `svg`, `dataUri`, `capacity`, `formatBits`, `versionBits`,
  `reedSolomon`, `alignmentPositions`.
- `RecoveryCodes`: `generate` (grouped codes from an unambiguous alphabet,
  configurable), `normalize`, lookup `digest` (SHA-256 or HMAC-SHA-256),
  salted `hash`, constant-time `matches`, `find`, `consume`.

### Compatibility

- Drop-in for managed-file-transfer's `Totp`: same Base32 secrets, codes
  and step semantics, same window (current step ± 1) and replay guard
  (`matchStep`'s 0 for "no match" is `-1` here), equivalent otpauth links,
  and `RecoveryCodes.digest(code)` equals the `code_hash` it stores.
- Requires `lamc` `>=2.1, <4`; no Go module dependencies.

### Testing

- `tests/run_lamtotp_tests.py` compiles every `tests/test_*.lam` through
  the installed-package boundary: RFC 4226/6238 vectors, verification
  windows and replay, RFC 4648 Base32, otpauth links, QR codes against
  published values (Thonky Reed-Solomon examples, format/version tables)
  and against segno and python-qrcode (`tests/test_qr_reference.lam`),
  recovery codes, managed-file-transfer compatibility and a composed
  enrolment and sign-in scenario.
