#!/usr/bin/env python3
"""Generates the demo statements behind tests/test_vpbank_banking_pdf.py:
tests/fixtures/vpbank-banking-pdf-synthetic-sample.pdf and
tests/fixtures/vpbank-banking-pdf-unnamed-synthetic-sample.pdf.

Every name, number and figure here is invented, so the fixture can live in
git, and so are its Vietnamese labels, written without their accents: the
parser reads the statement's layout, never its labels. The layout follows a
real VPBank account statement's, as a scrambled sample of one showed it
(28 Nov 2026):
  - page 1 opens with the statement's details, "label: value" one after
    another: the period ("01/10/2026 - 31/10/2026"), the account number and
    the holder's name, the account type, the customer number, the balance
    with the currency's code after it, and the available balance with the
    currency's sign and code. Both balances are the account's when the
    statement was made, after the period, so neither is the last row's;
  - every page has the column header, the one line with "Ref#" in it, and
    the same footer, its page number aside;
  - a row is one line: the transaction's date and its value date (a
    weekend's is the Monday after), the kind of transaction, its
    description and the bank's reference, the amount signed + or - behind
    the dong's sign, the balance after it behind the sign too;
  - rows run newest first, and a description may run on to the lines
    below it, across the page break once;
  - two rows alike on one day, told apart by their references;
  - an interest credit and a fee whose descriptions repeat the account's
    own number;
  - VPBank's name only in the descriptions, as on the real statement, whose
    logo is an image.
The second statement is another month of another account, four pages long,
whose descriptions never name VPBank: its text says whose statement it is
only by the column header's shape, and its oldest rows are on a page past
the ones detect() is shown.

The dong's sign is drawn as the glyph named "dong", which Helvetica has no
picture for: a viewer shows nothing there, and pdfplumber reads it as "₫",
as it reads a real statement's.
"""

import os
from decimal import Decimal as D

PAGE_W, PAGE_H, FONT, LEAD = 595, 842, 7, 11
FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures")
OUT = os.path.join(FIXTURES, "vpbank-banking-pdf-synthetic-sample.pdf")
UNNAMED_OUT = os.path.join(FIXTURES, "vpbank-banking-pdf-unnamed-synthetic-sample.pdf")

ACCOUNT = "210987654"
OPENING = D("5000000.00")
CURRENT = D("4955250.00")  # the balance at the top: a later day's
DONG = "\u20ab"  # drawn as code 129, which the font's encoding names "dong"

# Oldest first: (date, value date, type and description lines, reference, amount).
ROWS = [
    ("01/10/2026", "01/10/2026", ["ATM Rut tien mat ATM 0123 PHO HUE HA NOI"], "FT26274000000101\\BNK", D("-500000.00")),
    ("02/10/2026", "02/10/2026", ["Transfer Chuyen tien den", "NGUYEN VAN BINH"], "FT26275000000102\\BNK", D("-1200000.00")),
    ("03/10/2026", "05/10/2026", ["Transfer Thanh toan hoa don dien"], "FT26276000000103", D("-385000.00")),
    ("05/10/2026", "05/10/2026", ["Transfer Nhan luong thang 9", "CONG TY VI DU THINH PHAT"], "FT26278000000104\\HCM", D("15000000.00")),
    ("08/10/2026", "08/10/2026", ["Transfer Ca phe sang"], "FT26281000000105", D("-45000.00")),
    ("08/10/2026", "08/10/2026", ["Transfer Ca phe sang"], "FT26281000000106", D("-45000.00")),
    ("12/10/2026", "12/10/2026", [f"Phi dich vu Phi duy tri tai khoan {ACCOUNT} thang 10"], "PHI2610000123", D("-11000.00")),
    ("15/10/2026", "15/10/2026", ["Transfer Mua sam truc tuyen vpbankonline 0042", "DON HANG 778812", "GIAO HANG NHANH"],
     "FT26288000000108\\BNK", D("-1560000.00")),
    ("18/10/2026", "19/10/2026", ["Transfer Chuyen tien tiet kiem"], "FT26291000000109", D("-5000000.00")),
    ("20/10/2026", "20/10/2026", ["Transfer Hoan tien don hang"], "FT26293000000110", D("250000.00")),
    ("24/10/2026", "26/10/2026", ["Transfer Thanh toan the tin dung", "VPBank"], "FT26297000000111\\BNK", D("-2000000.00")),
    ("28/10/2026", "28/10/2026", ["Transfer Tien nha thang 11"], "FT26301000000112", D("-4500000.00")),
    ("31/10/2026", "01/11/2026", [f"Lai nhap goc Tra lai tai khoan {ACCOUNT}"], "FT26304000000113\\BNK", D("1250.00")),
]
# Printed newest first; the first page holds this many rows, and the last
# of them runs on past the page break.
ON_PAGE_1 = 6

# The statement that never names the bank, oldest first as ROWS.
UNNAMED_ACCOUNT = "308642097"
UNNAMED_OPENING = D("12400000.00")
UNNAMED_CURRENT = D("13900000.00")
UNNAMED_ROWS = [
    ("01/04/2026", "01/04/2026", ["Transfer Nhan tien tu", "PHAM QUOC HUY"], "FT26091000000201", D("3000000.00")),
    ("03/04/2026", "03/04/2026", ["Transfer Tien hoc phi"], "FT26093000000202", D("-2750000.00")),
    ("04/04/2026", "06/04/2026", ["Transfer Mua ve xe"], "FT26094000000203", D("-420000.00")),
    ("09/04/2026", "09/04/2026", ["ATM Rut tien mat ATM 0456 LE LOI DA NANG"], "FT26099000000204\\DNG", D("-1000000.00")),
    ("12/04/2026", "12/04/2026", ["Transfer Tien nuoc thang 3"], "FT26102000000205", D("-98000.00")),
    ("15/04/2026", "15/04/2026", ["Transfer Nhan luong thang 3", "CONG TY MAU AN BINH"], "FT26105000000206\\HCM", D("11800000.00")),
    ("18/04/2026", "20/04/2026", ["Transfer Gui tiet kiem ky han"], "FT26108000000207", D("-8000000.00")),
    ("22/04/2026", "22/04/2026", ["Transfer Sieu thi cuoi tuan"], "FT26112000000208", D("-635000.00")),
    ("26/04/2026", "27/04/2026", ["Transfer Thanh toan internet"], "FT26116000000209", D("-250000.00")),
    ("30/04/2026", "01/05/2026", [f"Lai nhap goc Tra lai tai khoan {UNNAMED_ACCOUNT}"], "FT26120000000210\\BNK", D("2480.00")),
]
# Rows on each page, newest first: the oldest two are on page 4.
UNNAMED_PER_PAGE = (3, 3, 2, 2)


def money(x: D) -> str:
    whole, cents = f"{abs(x):.2f}".split(".")
    return f"{int(whole):,}.{cents}"


def esc(s: str) -> bytes:
    s = s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
    return b"".join(b"\x81" if c == DONG else c.encode("cp1252") for c in s)


def build_pdf(pages, path):
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}

    def obj(n, body):
        offsets[n] = len(out)
        out.extend(f"{n} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")

    nums = [4 + 2 * i for i in range(len(pages))]
    obj(1, b"<< /Type /Catalog /Pages 2 0 R >>")
    obj(2, f"<< /Type /Pages /Kids [{' '.join(f'{n} 0 R' for n in nums)}] /Count {len(pages)} >>".encode())
    obj(3, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding << /Type /Encoding "
           b"/BaseEncoding /WinAnsiEncoding /Differences [129 /dong] >> >>")
    for i, lines in enumerate(pages):
        stream = bytearray()
        y = PAGE_H - 36
        for s in lines:
            if s:
                stream.extend(f"BT /F1 {FONT} Tf 1 0 0 1 30 {y} Tm (".encode())
                stream.extend(esc(s))
                stream.extend(b") Tj ET\n")
            y -= LEAD
        obj(nums[i], (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                      f"/Resources << /Font << /F1 3 0 R >> >> /Contents {nums[i] + 1} 0 R >>").encode())
        obj(nums[i] + 1, b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + bytes(stream) + b"endstream")
    xref = len(out)
    count = max(offsets) + 1
    out.extend(f"xref\n0 {count}\n0000000000 65535 f \n".encode())
    for n in range(1, count):
        out.extend(f"{offsets[n]:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    with open(path, "wb") as f:
        f.write(bytes(out))


HEADER = "Ngay Ngay hieu luc Loai giao dich Mo ta Ref# So tien giao dich So du"


def footer(page: int, pages: int) -> str:
    return f"Sao ke tai khoan dien tu - Trang {page}/{pages}"


def printed_rows(rows=ROWS, opening=OPENING):
    """Each row's lines, newest first, with the balance after it."""
    balance, out = opening, []
    for day, value_day, text, ref, amount in rows:
        balance += amount
        sign = "+" if amount > 0 else "-"
        first = f"{day} {value_day} {text[0]} {ref} {sign}{DONG}{money(amount)} {DONG}{money(balance)}"
        out.append([first] + text[1:])
    return out[::-1], balance


def build_pages():
    rows, _ = printed_rows()
    page1 = [
        "SAO KE TAI KHOAN",
        "Ky sao ke: 01/10/2026 - 31/10/2026",
        f"So tai khoan: {ACCOUNT} Ho va ten khach hang: TRAN THI MAI",
        "Loai tai khoan: Example Payment Account Plus Ma khach hang: 5550123",
        f"So du: {money(CURRENT)} VND Trang thai: Hoat dong",
        f"So tien co the su dung: {money(CURRENT)} {DONG} VND",
        HEADER,
    ]
    for lines in rows[:ON_PAGE_1 - 1]:
        page1 += lines
    carried = rows[ON_PAGE_1 - 1]
    page1 += carried[:1]
    page2 = [HEADER] + carried[1:]
    for lines in rows[ON_PAGE_1:]:
        page2 += lines
    return [page1 + [footer(1, 2)], page2 + [footer(2, 2)]]


def build_unnamed_pages():
    rows, _ = printed_rows(UNNAMED_ROWS, UNNAMED_OPENING)
    pages, at = [], 0
    for n, count in enumerate(UNNAMED_PER_PAGE, 1):
        lines = [HEADER]
        if n == 1:
            lines = [
                "SAO KE TAI KHOAN",
                "Ky sao ke: 01/04/2026 - 30/04/2026",
                f"So tai khoan: {UNNAMED_ACCOUNT} Ho va ten khach hang: VO MINH KHOA",
                "Loai tai khoan: Example Payment Account Ma khach hang: 5550456",
                f"So du: {money(UNNAMED_CURRENT)} VND Trang thai: Hoat dong",
                f"So tien co the su dung: {money(UNNAMED_CURRENT)} {DONG} VND",
                HEADER,
            ]
        for row in rows[at:at + count]:
            lines += row
        at += count
        pages.append(lines + [footer(n, len(UNNAMED_PER_PAGE))])
    assert at == len(rows)
    return pages


def main():
    build_pdf(build_pages(), OUT)
    _, closing = printed_rows()
    print(f"wrote {OUT}")
    print(f"  {len(ROWS)} rows, opening {OPENING}, closing {closing}")
    build_pdf(build_unnamed_pages(), UNNAMED_OUT)
    _, closing = printed_rows(UNNAMED_ROWS, UNNAMED_OPENING)
    print(f"wrote {UNNAMED_OUT}")
    print(f"  {len(UNNAMED_ROWS)} rows, opening {UNNAMED_OPENING}, closing {closing}")


if __name__ == "__main__":
    main()
