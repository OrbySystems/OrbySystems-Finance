"""VPBank account statement (vpbank_banking_pdf).

The demo statements are generated from invented data by
tests/generators/gen-vpbank-banking-pdf-sample.py. The page texts in the
unit tests below are invented too: their shapes follow the statement's
layout, their names and figures come from no statement.
"""

from __future__ import annotations

import pytest

import statement_checks
from institutions import vpbank_banking_pdf as vpbank

DEMO = "vpbank-banking-pdf-synthetic-sample.pdf"
UNNAMED = "vpbank-banking-pdf-unnamed-synthetic-sample.pdf"
HEADER = "Ngay Ngay hieu luc Loai giao dich Mo ta Ref# So tien giao dich So du"
FOOTER = "Sao ke tai khoan dien tu"


def test_demo_statement(run_statement):
    stmt = run_statement(DEMO)
    assert stmt.institution == "VPBank"
    assert stmt.statement_date == "2026-10-31"
    assert stmt.raw["parser"] == {"id": "vpbank_banking_pdf", "tier": "verified", "bundled": True}

    rows = stmt.transactions
    assert len(rows) == 13
    assert {(r["account"], r["accountType"], r["currency_code"]) for r in rows} == {("7654", "Checking", "VND")}
    assert [(r["kind"], r["ok"]) for r in stmt.raw["checkResults"]] == [("running", True)]

    # Printed newest first, read oldest first: each balance follows the one before.
    assert [r["date"] for r in rows] == sorted(r["date"] for r in rows)
    assert rows[0]["amount"] == -500000.00 and rows[0]["balance"] == 4500000.00
    assert rows[-1]["amount"] == 1250.00 and rows[-1]["balance"] == 5005250.00
    # The transaction's own date, not its value date (a Monday after a weekend).
    assert rows[2]["date"] == "2026-10-03"
    # Two rows alike on one day stay two, told apart by their references.
    assert [r["description"] for r in rows if r["date"] == "2026-10-08"] == [
        "Transfer Ca phe sang FT26281000000105", "Transfer Ca phe sang FT26281000000106"]
    # A description runs on to the next line, and past the page break; the footer is nobody's.
    assert rows[7]["description"] == ("Transfer Mua sam truc tuyen vpbankonline 0042 FT26288000000108\\BNK "
                                      "DON HANG 778812 GIAO HANG NHANH")
    assert not any("Trang" in r["description"] for r in rows)
    # The account's own number, wherever a description repeats it, down to its last four digits.
    assert rows[-1]["description"] == "Lai nhap goc Tra lai tai khoan *****7654 FT26304000000113\\BNK"
    assert not any("210987654" in r["description"] for r in rows)


def test_a_statement_that_never_names_the_bank(run_statement, dump_pages):
    # The logo is an image and no description names VPBank: the column
    # header's shape says whose statement it is.
    assert not any("vpbank" in page.lower() for page in dump_pages(UNNAMED))
    stmt = run_statement(UNNAMED)
    assert stmt.institution == "VPBank"
    assert stmt.statement_date == "2026-04-30"
    rows = stmt.transactions
    assert len(rows) == 10
    assert {(r["account"], r["currency_code"]) for r in rows} == {("2097", "VND")}
    assert [(r["kind"], r["ok"]) for r in stmt.raw["checkResults"]] == [("running", True)]
    # The oldest rows are on page 4, past the pages detect() is shown.
    assert (rows[0]["date"], rows[0]["amount"], rows[0]["balance"]) == ("2026-04-01", 3000000.00, 15400000.00)
    assert (rows[-1]["date"], rows[-1]["balance"]) == ("2026-04-30", 14049480.00)


def _page(rows: list[str], code: str = "VND", sign: str = "₫", footer: str = FOOTER) -> str:
    return "\n".join([
        "SAO KE TAI KHOAN",
        "Ky sao ke: 01/03/2026 - 31/03/2026",
        "So tai khoan: 1122334455 Ho va ten khach hang: LE VAN AN",
        "Loai tai khoan: Example Account Ma khach hang: 7000001",
        f"So du: 3,000.00 {code}".rstrip(),
        f"So tien co the su dung: 3,000.00 {sign} {code}".rstrip(),
        HEADER,
        *rows,
        footer,
    ])


def _rows(sign: str = "₫") -> list[str]:
    # Newest first: 1,000.00 opening, +2,500.00, -500.00.
    return [
        f"20/03/2026 20/03/2026 Transfer Tien dien EX0000000002 -{sign}500.00 {sign}3,000.00",
        f"10/03/2026 10/03/2026 Transfer Nhan tien VPBank EX0000000001 +{sign}2,500.00 {sign}3,500.00",
    ]


def _checks(out: dict) -> list[tuple[str, bool]]:
    results = statement_checks.evaluate(out["checks"], {"cash_transactions": out["transactions"]}, out["statementDate"])
    return [(r["kind"], r["ok"]) for r in results]


@pytest.mark.parametrize("code, sign, kept", [
    ("VND", "₫", "VND"),
    ("EUR", "?", "EUR"),
    # US dollars, and three letters that are no currency's code: no currency_code.
    ("USD", "?", None),
    ("QQZ", "?", None),
    # No code printed: the dong's sign says VND; another sign says nothing.
    ("", "₫", "VND"),
    ("", "?", None),
])
def test_the_currency_is_the_code_printed_at_the_top(code, sign, kept):
    out = vpbank.parse([_page(_rows(sign), code, sign)], "statement.pdf")
    assert {t.get("currency_code") for t in out["transactions"]} == {kept}


@pytest.mark.parametrize("sign", ["₫", "?", "(cid:12)", ""])
def test_the_currencys_sign_is_read_however_the_pdf_gives_it(sign):
    out = vpbank.parse([_page(_rows(sign), sign=sign)], "statement.pdf")
    assert [(t["date"], t["amount"], t["balance"]) for t in out["transactions"]] == [
        ("2026-03-10", 2500.00, 3500.00), ("2026-03-20", -500.00, 3000.00)]
    assert _checks(out) == [("running", True)]


def test_a_balance_that_does_not_follow_is_said_so():
    rows = _rows()
    rows.insert(0, "25/03/2026 25/03/2026 Transfer Mua hang EX0000000003 -₫100.00 ₫2,950.00")
    out = vpbank.parse([_page(rows)], "statement.pdf")
    assert _checks(out) == [("running", False)]


def test_an_overdrawn_balance_keeps_its_sign():
    rows = ["21/03/2026 21/03/2026 Transfer Rut tien EX0000000003 -₫3,200.00 -₫200.00"] + _rows()
    out = vpbank.parse([_page(rows)], "statement.pdf")
    assert out["transactions"][-1]["balance"] == -200.00
    assert _checks(out) == [("running", True)]


def test_a_dated_line_it_cannot_read_is_listed():
    rows = _rows()
    rows.insert(1, "15/03/2026 15/03/2026 Transfer Cho xu ly")
    out = vpbank.parse([_page(rows)], "statement.pdf")
    unread = next(c for c in out["checks"] if c["kind"] == "unread")
    assert [u["text"] for u in unread["lines"]] == ["15/03/2026 15/03/2026 Transfer Cho xu ly"]
    assert len(out["transactions"]) == 2


def test_the_footer_on_every_page_is_left_out_and_a_description_carries_over():
    first = _page([_rows()[0], "NGUYEN VAN"], footer=FOOTER + " - Trang 1/2")
    second = "\n".join([HEADER, "BINH", _rows()[1], FOOTER + " - Trang 2/2"])
    out = vpbank.parse([first, second], "statement.pdf")
    assert [t["description"] for t in out["transactions"]] == [
        "Transfer Nhan tien VPBank EX0000000001", "Transfer Tien dien EX0000000002 NGUYEN VAN BINH"]


def test_the_account_and_its_number_in_descriptions():
    rows = ["30/03/2026 31/03/2026 Lai nhap goc Tra lai 1122334455 EX0000000003 +₫1.25 ₫3,001.25"] + _rows()
    out = vpbank.parse([_page(rows)], "statement.pdf")
    assert {(t["account"], t["accountType"]) for t in out["transactions"]} == {("4455", "Checking")}
    assert out["transactions"][-1]["description"] == "Lai nhap goc Tra lai ******4455 EX0000000003"
    assert out["statementDate"] == "2026-03-31"


OTHER_HEADER = "Date Value date Type Description Ref# Amount Balance"


def test_detect():
    assert vpbank.detect(_page(_rows()))[0]
    assert not vpbank.detect("ICICI BANK LTD.\nDATE MODE** PARTICULARS DEPOSITS WITHDRAWALS BALANCE\n"
                             "07-08-2026 B/F 1,000.00")[0]
    # With VPBank named, the Ref# header may be worded any way.
    assert vpbank.detect(_page(_rows()).replace(HEADER, OTHER_HEADER))[0]


def test_detect_needs_no_bank_name_on_the_pages_it_is_shown():
    # The statement's logo is an image. Its text names VPBank only where a
    # transfer's description does, and a month may have none on the first
    # pages, the ones detect() is shown. The column header's own shape says
    # whose statement it is then.
    unnamed = _page(_rows()).replace("VPBank", "Bank")
    assert "vpbank" not in unnamed.lower()
    assert vpbank.detect(unnamed)[0]
    # The shape, whatever the words: a scrambled sample has them faked.
    assert vpbank.detect(unnamed.replace(HEADER, "Kolo Kolo rimu tas Vane dipo sulu Hem bora Ref# Qi pamu dipo sulu Qi ze"))[0]
    # Without the name, a Ref# header of another shape over the same rows is not VPBank's.
    assert not vpbank.detect(unnamed.replace(HEADER, OTHER_HEADER))[0]
    # Nor one that only starts alike, or only repeats a column's words.
    assert not vpbank.detect(unnamed.replace(HEADER, "Ngay Ngay hieu luc Loai Mo ta Ref# So tien So du"))[0]
    assert not vpbank.detect(unnamed.replace(HEADER, "Ngay hieu luc Loai giao dich Mo ta Ref# So tien giao dich So du"))[0]
