"""Convert a new_scan text log into an Excel workbook (one sheet per error type).

Usage: python scan_log_to_excel.py <path-to-scan_output.txt>
The workbook is written next to the text file with the same base name.
"""
import re
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font

HEADERS = ["AN", "MID", "DTFORMAT", "ERROR_TYPE"]

SECTION_RE = re.compile(r"^\*---\s*Scanning for instances of <(\w+)>")
BULLET_RE = re.compile(r"^\s*-\s+(.*\S)\s*$")
AN_RE = re.compile(r"\b(\d{6,})\b")                       # e.g. 199122886
MID_DATE_RE = re.compile(r"\b([0-9A-Za-z]{2,5})\s*(?:\||-|\()\s*\(?(\d{4}-\d{2}-\d{2})")  # 1GF|2026-09-01, 1GF (2026-09-01)
MID_RE = re.compile(r"^[0-9A-Za-z]{2,5}$")


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig")
    return raw.decode("utf-8", errors="replace")


def parse_item(item: str):
    """Return (an, mid, date) from one bullet's text."""
    an = mid = date = ""
    m = AN_RE.match(item)
    if m:
        an = m.group(1)
        rest = item[m.end():]
        m2 = re.match(r"\s*-\s+([0-9A-Za-z]+)\s*\((\d{4}-\d{2}-\d{2})\)", rest)
        if m2:
            mid, date = m2.group(1), m2.group(2)
    else:
        m2 = re.match(r"([0-9A-Za-z]+)\|(\d{4}-\d{2}-\d{2})", item)
        if m2:
            mid, date = m2.group(1), m2.group(2)
    return an, mid, date


def parse(text: str) -> dict:
    sections: dict[str, list] = {}
    current = None
    for line in text.splitlines():
        m = SECTION_RE.match(line.strip())
        if m:
            current = m.group(1)
            continue
        if current is None:
            continue
        b = BULLET_RE.match(line)
        if b:
            an, mid, date = parse_item(b.group(1))
            if an or mid:
                sections.setdefault(current, []).append((an, mid, date, current))
    return sections


def write_workbook(sections: dict, out: Path) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    if not sections:
        ws = wb.create_sheet("NO_ERRORS")
        ws.append(HEADERS)
    for name, rows in sections.items():
        ws = wb.create_sheet(name[:31])
        ws.append(HEADERS)
        for c in ws[1]:
            c.font = Font(bold=True)
        for r in rows:
            ws.append(list(r))
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col, w in zip("ABCD", (14, 10, 12, 26)):
            ws.column_dimensions[col].width = w
    wb.save(out)


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    out = src.with_suffix(".xlsx")
    sections = parse(read_text(src))
    write_workbook(sections, out)
    print(f"Excel saved to {out} ({len(sections)} error-type sheet(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
