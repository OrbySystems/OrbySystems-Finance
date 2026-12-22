"""VPBank account statement parser.

Format: the PDF account statement VPBank (Vietnam Prosperity Bank) issues
for a period, its labels in Vietnamese. Page 1 opens with the statement's
details, one "label: value" after another; then every page has the column
header, the one line with "Ref#" in it, and the rows under it:

    <title>
    <period>: 01/10/2026 - 31/10/2026
    <account number>: 123456789 <customer>: <name>
    <account type>: <product> Account <...> <customer code>: <number>
    <balance>: 2,000,000.00 VND ...
    <available balance>: 2,000,000.00 <sign> VND ...
    <date> <value date> <type> <description> Ref# <amount> <balance>
    31/10/2026 01/11/2026 <type> <description> <ref> +<sign>83.00 <sign>2,000,083.00
    <description, continued>
    30/10/2026 30/10/2026 Transfer <description> <ref> -<sign>150,000.00 <sign>2,000,000.00
    ...
    <footer>

A row is a line that starts with two dates (DD/MM/YYYY), the day of the
transaction and its value date, then the kind of transaction and its
description and reference, and ends with its amount, signed (+ money in,
- money out, the sign this codebase uses), and the balance after it, each
behind the currency's sign. A description may run on to the lines below
it, across a page break too. Rows are printed newest first and returned
oldest first. The footer, the same last line on every page, is no row's.

The account's currency is the code printed after the balances at the top
("VND"); every row carries it as currency_code, unless it is US dollars,
or not a currency code at all. With no code printed, the dong's sign beside
the amounts says VND. The account number is the first number given after a
label at the top; descriptions that repeat it have it masked to its last
four digits.

The statement's own arithmetic is reported as checks (CONTRACT.md,
"Checks"): every row's balance is the one before it plus its amount, and a
line starting with a date that could not be read as a row is listed. The
balance printed at the top, and the available balance beside it, were one
figure on the statement this was built from, and not the last row's
balance, so no check ties them to the rows.

Built from scrambled samples of real statements (README_addparser.md).
The scrambler faked the Vietnamese words, so the parser reads the layout:
dates, figures, the "Ref#" header and punctuation. detect() is anchored on
those, and on either of two things that say the statement is VPBank's:

  - the bank's own name. The statement's logo is an image, so its text has
    the name only where a transfer through VPBank is described, and a month
    may have none on the first pages, the ones detect() is shown;
  - the column header's own shape, which holds whatever its words are. It
    starts with one word twice (the date's column and the value date's),
    and two words in a row before "Ref#" are printed again after it (the
    kind of transaction and the transaction's amount).
"""

import re
from datetime import datetime

import parser_common
from institutions import common

SUPPORT_TIER = parser_common.SUPPORT_TIER_VERIFIED
PARSER_REVISION = 3

INSTITUTION = "VPBank"

# The ISO 4217 codes of the world's currencies (funds, metals and the
# testing codes left out): what a printed code must be to be carried as
# currency_code.
_ISO_4217 = frozenset("""
AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN
BZD CAD CDF CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS
GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW
KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD
NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD
SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VED
VES VND VUV WST XAF XCD XCG XOF XPF YER ZAR ZMW ZWG
""".split())
_DONG = "\u20ab"  # the dong's sign

_DATE = r"\d{2}/\d{2}/\d{4}"
# The currency's sign before a figure: one character that is no letter,
# digit, space or mark of a number ("₫"), or a glyph the PDF names only by
# its number ("(cid:12)").
_SIGN = r"(?:\(cid:\d+\)|[^\sA-Za-z\d.,+\-()])"
_FIGURE = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{2})?"
# A row: both dates, the type, description and reference, the signed
# amount, the balance after it.
_ROW_RE = re.compile(
    r"^(" + _DATE + r")\s+(" + _DATE + r")\s+(.*?)\s*([+-])\s?(" + _SIGN + r"?)\s?(" + _FIGURE + r")"
    r"\s+(-?)\s?" + _SIGN + r"?\s?(-?)\s?(" + _FIGURE + r")$")
_DATED_RE = re.compile(r"^" + _DATE + r"(?!\d)")
# The column header, on every page: the line naming the Ref# column.
_HEADER_RE = re.compile(r"Ref#")
_PERIOD_RE = re.compile(r"(" + _DATE + r")\s*-\s*(" + _DATE + r")")
# A label's value that is a number alone: the first at the top is the
# account's.
_LABELLED_NUMBER_RE = re.compile(r":\s*(\d{6,20})(?![\d/.,:])")
# A balance at the top followed by a currency code: "2,000,000.00 VND",
# "2,000,000.00 ₫ VND".
_CODE_RE = re.compile(r"(?<![\d,.])(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}\s*(?:" + _SIGN + r"\s*)?"
                      r"(?<![A-Za-z])([A-Z]{3})(?![A-Za-z])")
_ACCOUNT_LINE_RE = re.compile(r"\bAccount\b", re.I)


def _lines(text: str) -> list[str]:
    return [re.sub(r"\s+", " ", line).strip() for line in text.split("\n")]


def _is_header(s: str) -> bool:
    """The column header: a line naming the Ref# column, never a row whose
    description happens to."""
    return bool(_HEADER_RE.search(s)) and not _DATED_RE.match(s)


def _is_own_header(s: str) -> bool:
    """The column header in VPBank's own shape, whatever its words: it
    starts with one word twice, and two words in a row before Ref# are
    printed again after it."""
    if not _is_header(s):
        return False
    words = s.casefold().split()
    if "ref#" not in words:
        return False
    at = words.index("ref#")
    before, after = words[:at], words[at + 1:]
    if len(before) < 2 or before[0] != before[1]:
        return False
    pairs = set(zip(before, before[1:]))
    return any(pair in pairs for pair in zip(after, after[1:]))


def detect(head_text: str) -> tuple[bool, str]:
    lines = _lines(head_text)
    named = bool(re.search(r"vpbank", head_text, re.I))
    missing = [name for name, found in (
        ("VPBank, or its column header's shape (one word twice, then two words before Ref# printed again after it)",
         named or any(_is_own_header(s) for s in lines)),
        ("the Ref# column header", any(_is_header(s) for s in lines)),
        ("a period DD/MM/YYYY - DD/MM/YYYY", _PERIOD_RE.search(head_text)),
        ("a row: two dates, a signed amount, the balance", any(_ROW_RE.match(s) for s in lines)),
    ) if not found]
    if missing:
        return False, "VPBank statement marker(s) not found: " + ", ".join(missing)
    whose = "VPBank" if named else "the column header's own shape"
    return True, f"matched VPBank account statement ({whose}, Ref# column, rows with two dates, signed amount and balance)"


def _iso(raw: str) -> str:
    return datetime.strptime(raw, "%d/%m/%Y").strftime("%Y-%m-%d")


def _figure(raw: str) -> float:
    return round(float(raw.replace(",", "")), 2)


def _footers(pages: list[list[str]]) -> set[str]:
    """The footer: the same last line (digits aside, a page number) on at
    least two pages and half of them."""
    last = [_shape(next(s for s in reversed(lines) if s)) for lines in pages if any(lines)]
    return {s for s in set(last) if last.count(s) >= 2 and 2 * last.count(s) >= len(last)
            and not _DATED_RE.match(s) and not _is_header(s)}


def _shape(s: str) -> str:
    return re.sub(r"\d", "9", s)


def _currency(head: list[str], signs: set[str]) -> str:
    """The account's currency: the code printed after the balances at the
    top, when it is one; else VND when the amounts carry the dong's sign."""
    codes = [m.group(1) for s in head for m in _CODE_RE.finditer(s)]
    printed = next((c for c in codes if c in _ISO_4217), "")
    if printed:
        return printed
    return "VND" if _DONG in signs else ""


def _mask(text: str, number: str) -> str:
    """The account's own number, wherever a description repeats it, down to
    its last four digits."""
    if not number:
        return text
    return text.replace(number, "*" * (len(number) - 4) + number[-4:])


def parse(pages_text: list[str], pdf_path: str, vision: dict | None = None) -> dict:  # noqa: ARG001 - pdf_path/vision unused, see bank_statement.py contract
    pages = [_lines(t) for t in pages_text]
    footers = _footers(pages)

    head: list[str] = []  # page 1's lines above the column header
    rows: list[dict] = []
    signs: set[str] = set()
    unread: list[dict] = []
    in_table = False
    row = None  # the last row read, which a description carries on from
    for p, lines in enumerate(pages, 1):
        last = max((n for n, s in enumerate(lines) if s), default=-1)
        header_at = next((n for n, s in enumerate(lines) if _is_header(s)), None)
        for n, s in enumerate(lines):
            if not s or (n == last and _shape(s) in footers):
                continue
            if header_at is not None and n <= header_at:
                if n == header_at:
                    in_table = True
                elif not in_table:
                    head.append(s)
                if _DATED_RE.match(s):
                    unread.append({"page": p, "line": n + 1, "text": s})
                continue
            if not in_table:
                if _DATED_RE.match(s):
                    unread.append({"page": p, "line": n + 1, "text": s})
                continue
            r = _ROW_RE.match(s)
            if r:
                try:
                    day = _iso(r.group(1))
                    _iso(r.group(2))
                except ValueError:
                    unread.append({"page": p, "line": n + 1, "text": s})
                    row = None
                    continue
                amount = _figure(r.group(6)) * (-1 if r.group(4) == "-" else 1)
                balance = _figure(r.group(9)) * (-1 if "-" in (r.group(7), r.group(8)) else 1)
                signs.add(r.group(5))
                row = {"date": day, "description": r.group(3), "amount": round(amount, 2), "balance": round(balance, 2)}
                rows.append(row)
                continue
            if _DATED_RE.match(s):
                unread.append({"page": p, "line": n + 1, "text": s})
                row = None
                continue
            if row is not None:
                row["description"] = (row["description"] + " " + s).strip()

    if not rows:
        raise parser_common.ParserDiagnosticError(
            "no transaction rows found under the Ref# column header",
            code="PARSER_REQUIRED_DATA_MISSING", stage="activity", missing_fields=("transactions",))

    # Newest first, as printed: turned round so each balance follows the one before.
    if rows[0]["date"] >= rows[-1]["date"]:
        rows.reverse()

    statement_date = max(r["date"] for r in rows)
    period = next((m for m in (_PERIOD_RE.search(s) for s in head) if m), None)
    if period:
        try:
            statement_date = _iso(period.group(2))
        except ValueError:
            pass  # a period that is no date: the last row's day
    number = next((m.group(1) for m in (_LABELLED_NUMBER_RE.search(s) for s in head) if m), "")
    product = next((s for s in head if _ACCOUNT_LINE_RE.search(s)), "")
    account_type = common.classify_account_type(product, "Checking")
    currency = _currency(head, signs)
    with_currency = bool(currency) and currency != "USD" and hasattr(parser_common, "normalize_currency_codes")

    transactions = []
    for r in rows:
        t = {"date": r["date"], "description": _mask(r["description"], number) or "Transaction",
             "amount": r["amount"], "balance": r["balance"],
             "account": common.last4_digits(number), "accountType": account_type}
        if with_currency:
            t["currency_code"] = currency
        transactions.append(t)

    label = "Account " + common.last4_digits(number) if number else "Account"
    checks = [{"kind": "running", "label": label, "table": "cash_transactions", "rows": list(range(len(transactions)))}]
    if unread:
        checks.append({"kind": "unread", "label": label, "lines": unread})
    return {
        "institution": INSTITUTION,
        "statementDate": statement_date,
        "transactions": transactions,
        "checks": checks,
    }
