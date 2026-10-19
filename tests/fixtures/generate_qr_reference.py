#!/usr/bin/env python3
"""Regenerate tests/test_qr_reference.lam from two reference encoders.

segno (https://github.com/heuer/segno, BSD-3-Clause) is a pure-Python
ISO/IEC 18004:2015 encoder; python-qrcode (https://github.com/lincolnloop/
python-qrcode, BSD) is the most widely used one. They are only needed to
regenerate the fixture, not to run the tests:

    pip download segno==1.6.6 qrcode==8.2 --no-deps -d /tmp/qr-wheels
    python3 -c "import zipfile,glob; [zipfile.ZipFile(w).extractall('/tmp/qr-ref') for w in glob.glob('/tmp/qr-wheels/*.whl')]"
    PYTHONPATH=/tmp/qr-ref python3 tests/fixtures/generate_qr_reference.py

Every symbol is encoded in byte mode without ECI, without error-level
boosting and without Micro QR, which is what QrCode.encode produces.

segno supplies the matrices and the automatically chosen masks (its mask
evaluation follows ISO/IEC 18004:2015 section 7.8.3; python-qrcode's
``lost_point`` scores differently, so only segno is used for mask choice).
Every matrix is also encoded with python-qrcode using the same mask and the
two must be identical, otherwise the generator stops.

segno 1.6.6 ``write_padding_bits`` appends eight zero bits when the bit
stream already ends on a codeword boundary (``8 - length % 8`` instead of
``(8 - length % 8) % 8``), i.e. a spurious 0x00 data codeword before the
0xEC/0x11 pad codewords whenever the 4-bit terminator fits. ISO/IEC 18004
section 7.4.10 only pads to the boundary; python-qrcode does so. The patch
below restores the standard behaviour before anything is encoded.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import qrcode
import segno
from qrcode.util import MODE_8BIT_BYTE, QRData
from segno import consts as segno_consts
from segno import encoder as segno_encoder


def _write_padding_bits(buff, version, length):
    if version not in (segno_consts.VERSION_M1, segno_consts.VERSION_M3):
        buff.extend([0] * ((8 - length % 8) % 8))


segno_encoder.write_padding_bits = _write_padding_bits

OUT = Path(__file__).resolve().parents[1] / "test_qr_reference.lam"
LEVELS = "LMQH"
FILLER = (
    "otpauth://totp/ACME%20Co:john.doe@email.com?secret=HXDMVJECJJWSRB3HWIZR4IFUGFTMXBOZ"
    "&issuer=ACME%20Co&algorithm=SHA1&digits=6&period=30&image=https%3A%2F%2Fexample.com%2Flogo.png#"
)
FULL = [
    ("HELLO WORLD", "M", None),
    ("otpauth://totp/ACME%20Co:john.doe@email.com?secret=HXDMVJECJJWSRB3HWIZR4IFUGFTMXBOZ&issuer=ACME%20Co&algorithm=SHA1&digits=6&period=30", "M", None),
    ("Grüße, 世界 — totp", "Q", None),
    ("https://lammergeier-lang.dev/ " * 4, "L", None),
]


def make(text: str, level: str, mask: int | None = None):
    return segno.make(text.encode("utf-8"), error=level.lower(), mode="byte", mask=mask,
                      boost_error=False, micro=False)


def rows(qr) -> list[str]:
    return ["".join(str(b) for b in row) for row in qr.matrix]


PYQR_LEVELS = {
    "L": qrcode.constants.ERROR_CORRECT_L,
    "M": qrcode.constants.ERROR_CORRECT_M,
    "Q": qrcode.constants.ERROR_CORRECT_Q,
    "H": qrcode.constants.ERROR_CORRECT_H,
}


def checked_rows(text: str, level: str, qr) -> list[str]:
    """segno's rows, after checking python-qrcode draws the same symbol."""
    other = qrcode.QRCode(version=qr.version, error_correction=PYQR_LEVELS[level], border=0,
                          mask_pattern=qr.mask)
    other.add_data(QRData(text.encode("utf-8"), mode=MODE_8BIT_BYTE, check_data=False), optimize=0)
    other.make(fit=False)
    theirs = ["".join("1" if dark else "0" for dark in row) for row in other.modules]
    ours = rows(qr)
    if theirs != ours:
        raise SystemExit(f"segno and python-qrcode disagree on {text[:30]!r} {qr.version}-{level} mask {qr.mask}")
    return ours


def payload(capacity: int) -> str:
    text = FILLER * (capacity // len(FILLER) + 1)
    return text[:capacity]


def mask_scores(text: str, level: str) -> list[int]:
    """segno's ISO/IEC 18004 penalty of each of the eight masks (evaluated
    before format/version information is drawn, as during mask selection)."""
    scores: list[int] = []
    original = segno_encoder.evaluate_mask

    def recording(matrix, width, height):
        score = original(matrix, width, height)
        scores.append(score)
        return score

    segno_encoder.evaluate_mask = recording
    try:
        make(text, level)
    finally:
        segno_encoder.evaluate_mask = original
    assert len(scores) == 8, scores
    return scores


def lam_str(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main() -> None:
    full_entries = []
    for text, level, mask in FULL:
        qr = make(text, level, mask)
        full_entries.append((text, level, qr.version, qr.mask, checked_rows(text, level, qr)))

    penalties = []
    for text, level, _ in FULL:
        penalties.append((text, level, mask_scores(text, level)))

    masks = []
    for mask in range(8):
        qr = make("HELLO WORLD", "M", mask)
        masks.append(hashlib.sha256("\n".join(checked_rows("HELLO WORLD", "M", qr)).encode()).hexdigest())

    table = []
    for version in range(1, 41):
        for level in LEVELS:
            # The largest byte payload of ``version``: the encoder must pick it.
            # (binary search; the version chosen grows with the length).
            lo, hi = 1, 3000
            while lo < hi:
                mid = (lo + hi + 1) // 2
                try:
                    fits = make(payload(mid), level).version <= version
                except segno.DataOverflowError:
                    fits = False
                if fits:
                    lo = mid
                else:
                    hi = mid - 1
            capacity = lo
            qr = make(payload(capacity), level)
            assert qr.version == version, (version, level, qr.version)
            digest = hashlib.sha256("\n".join(checked_rows(payload(capacity), level, qr)).encode()).hexdigest()
            table.append(f"{version} {level} {capacity} {qr.mask} {digest}")

    lines = [
        "# GENERATED by tests/fixtures/generate_qr_reference.py from segno "
        f"{segno.__version__} (padding fix) and python-qrcode — do not edit.",
        "# Test: QrCode output equals the reference encoders (byte mode, no ECI):",
        "# full matrices, all eight forced masks of HELLO WORLD 1-M, the penalty",
        "# score of every mask of the full-matrix samples, and for each",
        "# version 1-40 and level L/M/Q/H the byte capacity, the automatically",
        "# chosen mask and the SHA-256 of the matrix rows.",
        "#",
        f"# expect: full matrices: {len(full_entries)}/{len(full_entries)}",
        "# expect: forced masks: 8/8",
        f"# expect: mask penalties: {8 * len(FULL)}/{8 * len(FULL)}",
        f"# expect: capacities: {len(table)}/{len(table)}",
        f"# expect: versions: {len(table)}/{len(table)}",
        f"# expect: automatic masks: {len(table)}/{len(table)}",
        f"# expect: matrices: {len(table)}/{len(table)}",
        "",
        "from @lam/totp import QrCode",
        "from lamerrors import Result",
        "from lamhash import Hash",
        "",
        "func filler(n: int) -> str {",
        f"    unit: str = {lam_str(FILLER)}",
        "    # A named count: lamc 2.1.1 mis-compiles ``str * (int / int)``.",
        "    count: int = n / len(unit) + 1",
        "    text: str = unit * count",
        "    return text[:n]",
        "}",
        "",
        "func digest(qr: QrCode) -> str {",
        '    return Hash.sha256("\\n".join(qr.rows()))',
        "}",
        "",
        "func checkFull(text: str, level: str, version: int, mask: int, expected: list[str]) -> bool {",
        "    r: Result[QrCode] = QrCode.encode(text, level)",
        "    if not r.ok() {",
        '        print(f"encode failed: {r.error}")',
        "        return false",
        "    }",
        "    qr: QrCode = r.unwrap()",
        "    got: list[str] = qr.rows()",
        "    same: bool = qr.version == version and qr.mask == mask and len(got) == len(expected)",
        "    if same {",
        "        for i in range(len(got)) {",
        "            if got[i] != expected[i] {",
        "                same = false",
        "            }",
        "        }",
        "    }",
        "    if not same {",
        '        print(f"full matrix mismatch for level {level}: version {qr.version}/{version}, mask {qr.mask}/{mask}")',
        "    }",
        "    return same",
        "}",
        "",
        "func main() {",
        "    full: int = 0",
    ]
    for text, level, version, mask, matrix in full_entries:
        lines.append("    expected: list[str] = [")
        for i, row in enumerate(matrix):
            lines.append(f'        "{row}"' + ("," if i + 1 < len(matrix) else ""))
        lines.append("    ]")
        lines.append(f"    if checkFull({lam_str(text)}, {lam_str(level)}, {version}, {mask}, expected) {{")
        lines.append("        full++")
        lines.append("    }")
    lines.append(f'    print(f"full matrices: {{full}}/{len(full_entries)}")')
    lines.append("")
    lines.append("    maskDigests: list[str] = [")
    for i, digest in enumerate(masks):
        lines.append(f'        "{digest}"' + ("," if i + 1 < len(masks) else ""))
    lines.append("    ]")
    lines += [
        "    forced: int = 0",
        "    for m in range(8) {",
        '        qr: QrCode = QrCode.encode("HELLO WORLD", "M", mask = m).unwrap()',
        "        if qr.mask == m and digest(qr) == maskDigests[m] {",
        "            forced++",
        "        } else {",
        '            print(f"forced mask {m} differs")',
        "        }",
        "    }",
        '    print(f"forced masks: {forced}/8")',
        "",
        "    penalties: int = 0",
    ]
    for text, level, scores in penalties:
        lines.append(f"    scores: list[int] = {scores}")
        lines += [
            "    for m in range(8) {",
            f"        scored: QrCode = QrCode.encode({lam_str(text)}, {lam_str(level)}, mask = m).unwrap()",
            "        if scored.penalty() == scores[m] {",
            "            penalties++",
            "        } else {",
            f'            print(f"penalty of mask {{m}} ({level}): {{scored.penalty()}} != {{scores[m]}}")',
            "        }",
            "    }",
        ]
    lines += [
        f'    print(f"mask penalties: {{penalties}}/{8 * len(FULL)}")',
        "",
        "    table: list[str] = [",
    ]
    for i, entry in enumerate(table):
        lines.append(f'        "{entry}"' + ("," if i + 1 < len(table) else ""))
    lines += [
        "    ]",
        "    capacities: int = 0",
        "    versions: int = 0",
        "    masks: int = 0",
        "    matrices: int = 0",
        "    for entry in table {",
        '        parts: list[str] = entry.split(" ")',
        "        version: int = int(parts[0])",
        "        level: str = parts[1]",
        "        capacity: int = int(parts[2])",
        "        mask: int = int(parts[3])",
        "        if QrCode.capacity(version, level) == capacity {",
        "            capacities++",
        "        } else {",
        '            print(f"capacity {version}-{level}: {QrCode.capacity(version, level)} != {capacity}")',
        "        }",
        "        qr: QrCode = QrCode.encode(filler(capacity), level).unwrap()",
        "        if qr.version == version {",
        "            versions++",
        "        } else {",
        '            print(f"version {version}-{level}: chose {qr.version}")',
        "        }",
        "        if qr.mask == mask {",
        "            masks++",
        "        } else {",
        '            print(f"mask {version}-{level}: chose {qr.mask}, reference {mask}")',
        "        }",
        "        forcedQr: QrCode = QrCode.encode(filler(capacity), level, mask = mask).unwrap()",
        "        if digest(forcedQr) == parts[4] {",
        "            matrices++",
        "        } else {",
        '            print(f"matrix {version}-{level} (mask {mask}) differs")',
        "        }",
        "    }",
        f'    print(f"capacities: {{capacities}}/{len(table)}")',
        f'    print(f"versions: {{versions}}/{len(table)}")',
        f'    print(f"automatic masks: {{masks}}/{len(table)}")',
        f'    print(f"matrices: {{matrices}}/{len(table)}")',
        "}",
        "",
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
