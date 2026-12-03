"""Unit tests for parser_common's spreadsheet header/footer helpers
(looks_like_header_row / grid_header_and_rows), used by csv_statement.py
for both the CSV and .xlsx paths.

Run:  make test  (or  .venv/bin/python -m pytest tests/test_parser_common_helpers.py)
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pkg", "ingest", "py"))
import parser_common  # noqa: E402


class HeaderRowTest(unittest.TestCase):
    def test_looks_like_header_row(self):
        self.assertTrue(parser_common.looks_like_header_row(["Date", "Description", "Amount"]))
        self.assertTrue(parser_common.looks_like_header_row(["Settlement date", "Symbol", "Amount", "", ""]))
        # a data row: has a date and a number
        self.assertFalse(parser_common.looks_like_header_row(["2024-01-02", "Coffee", "-5.00"]))
        self.assertFalse(parser_common.looks_like_header_row(["8/30/2020", "VMRAX", "$74.28"]))
        # a one-cell preamble / footer line
        self.assertFalse(parser_common.looks_like_header_row(["Custom report created on: 09/01/2026."]))
        self.assertFalse(parser_common.looks_like_header_row(["", "", ""]))

    def test_grid_header_and_rows_strips_preamble_and_footer(self):
        grid = [
            ["Custom report created on: 09/01/2026.", "", ""],
            ["This report only includes ...", "", ""],
            ["Settlement date", "Symbol", "Amount"],
            ["8/30/2020", "VMRAX", ""],
            ["3/19/2024", "VMRAX", "$74.29"],
            [],
            ["DISCLOSURES"],
            ["*Note on account protection ..."],
        ]
        header, data = parser_common.grid_header_and_rows(grid)
        self.assertEqual(header, ["Settlement date", "Symbol", "Amount"])
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0], ["8/30/2020", "VMRAX", ""])

    def test_grid_header_and_rows_plain_table(self):
        grid = [["Date", "Amount"], ["2024-01-01", "-5.00"], ["2024-01-02", "10.00"]]
        header, data = parser_common.grid_header_and_rows(grid)
        self.assertEqual(header, ["Date", "Amount"])
        self.assertEqual(len(data), 2)

    def test_grid_header_and_rows_no_header_falls_back(self):
        grid = [["a"], ["b"]]
        header, data = parser_common.grid_header_and_rows(grid)
        self.assertEqual(header, ["a"])
        self.assertEqual(data, [["b"]])


if __name__ == "__main__":
    unittest.main()


def _retail(**row):
    base = {"date": "2026-03-02", "description": "Sample item", "amount": -10.0, "order_id": "A-1",
            "line_type": "purchase"}
    base.update(row)
    return {"institution": "Sample Store", "statementDate": "", "tables": {"retail_items": [base]}}


def test_a_retail_row_says_whether_it_is_a_purchase_or_a_refund():
    import pytest

    parser_common.validate_multi_table_parse_result(_retail(), "m")
    parser_common.validate_multi_table_parse_result(_retail(line_type="refund", amount=10.0), "m")
    missing = _retail()
    del missing["tables"]["retail_items"][0]["line_type"]
    for bad, says in ((missing, "missing key"), (_retail(line_type="return"), "must be one of"),
                      (_retail(line_type="refund"), "money back is positive"),
                      (_retail(amount=10.0), "money spent is negative")):
        with pytest.raises(ValueError, match=says):
            parser_common.validate_multi_table_parse_result(bad, "m")


def test_subscribe_and_save_is_a_bool():
    import pytest

    parser_common.validate_multi_table_parse_result(_retail(subscribe_and_save=True), "m")
    with pytest.raises(ValueError, match="must be a bool"):
        parser_common.validate_multi_table_parse_result(_retail(subscribe_and_save="yes"), "m")


class PageTextTest(unittest.TestCase):
    def test_words_set_in_small_type_stay_apart(self):
        # "Statement" and "Period" 2pt apart: under pdfplumber's flat 3pt,
        # so extract_text() glues them; page_text() reads a space. Run in a
        # subprocess: test_bofa_checking_unit.py stubs pdfplumber in this one.
        import subprocess
        import tempfile

        script = (
            "import sys, pdfplumber, parser_common\n"
            "from reportlab.pdfgen import canvas\n"
            "c = canvas.Canvas(sys.argv[1]); c.setFont('Helvetica', 8)\n"
            "c.drawString(72, 700, 'Statement')\n"
            "c.drawString(72 + c.stringWidth('Statement', 'Helvetica', 8) + 2, 700, 'Period')\n"
            "c.drawString(72, 680, 'Kerning'); c.save()\n"
            "with pdfplumber.open(sys.argv[1]) as pdf:\n"
            "    page = pdf.pages[0]\n"
            "    print(page.extract_text().split('\\n')[0])\n"
            "    print(parser_common.page_text(page).replace('\\n', '|'))\n"
        )
        scripts = os.path.join(os.path.dirname(__file__), "..", "scripts")
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, "-c", script, os.path.join(tmp, "small.pdf")],
                                 cwd=scripts, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.split("\n")[:2], ["StatementPeriod", "Statement Period|Kerning"])

    def _read(self, drawing: str) -> list[str]:
        """[extract_text's lines, page_text's lines] of a page drawn by
        drawing (reportlab, canvas c), read in a subprocess: see above."""
        import json
        import subprocess
        import tempfile

        script = (
            "import json, sys, pdfplumber, parser_common\n"
            "from reportlab.pdfgen import canvas\n"
            "c = canvas.Canvas(sys.argv[1])\n"
            "def tiny(x, y, text):\n"
            "    t = c.beginText(x, y); t.setFont('Helvetica', 0.24); t.setHorizScale(1000); t.textOut(text); c.drawText(t)\n"
            + drawing +
            "c.save()\n"
            "with pdfplumber.open(sys.argv[1]) as pdf:\n"
            "    page = pdf.pages[0]\n"
            "    print(json.dumps([(page.extract_text(x_tolerance_ratio=parser_common.SPACE_GAP_EM) or '').splitlines(),\n"
            "                      parser_common.page_text(page).splitlines()]))\n"
        )
        scripts = os.path.join(os.path.dirname(__file__), "..", "scripts")
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, "-c", script, os.path.join(tmp, "page.pdf")],
                                 cwd=scripts, capture_output=True, text=True, check=True).stdout
        return json.loads(out)

    def test_microprint_is_as_small_as_it_is_measured_and_keeps_its_line(self):
        # 0.5pt text in a row's middle, on its baseline: it is narrow for
        # its size, so measured right, and read where it always was.
        by_tops, lines = self._read(
            "c.setFont('Helvetica', 9); c.drawString(72, 700, '09/04 09/04 COSTCO WHSE #0100 SAMPLE CITY CA $250.00')\n"
            "c.setFont('Helvetica', 0.5); c.drawString(150, 700, 'ORIGINALDOCUMENTSECURITYLINE')\n"
            "c.drawString(20, 700, 'DOCID')\n"
        )
        self.assertEqual(lines, by_tops)
        self.assertIn("09/04 09/04 COSTCO WHSE #0100 SAMPLE CITY CA $250.00", lines)

    def test_a_label_too_small_to_measure_takes_the_size_of_the_values_on_its_line(self):
        # Mostly 12pt print, the labels' values 8.5pt: at the page's usual
        # size, a label would still be read apart from its value.
        by_tops, lines = self._read(
            "c.setFont('Helvetica', 12)\n"
            "for n in range(12): c.drawString(72, 500 - 16 * n, 'Important information about your account number %d' % n)\n"
            "tiny(60, 700, 'Account number ending in:'); c.setFont('Helvetica', 8.5); c.drawString(150, 700, '4455')\n"
            "tiny(40, 690.5, 'Billing Period:'); c.drawString(70, 690.5, '08/15/26-09/14/26')\n"
        )
        self.assertNotIn("Account number ending in: 4455", by_tops)
        self.assertEqual(lines[:2], ["Account number ending in: 4455", "Billing Period: 08/15/26-09/14/26"])

    def test_a_page_with_a_character_too_small_to_measure_reads_as_extract_text_lays_it_out(self):
        # A 0.24pt character far from the rest changes no line, so the page
        # reads exactly as extract_text has it - margin text running up the
        # side, drawn between two lines, included: only extract_text's own
        # layout (chars_to_textmap) keeps it between them.
        import subprocess
        import tempfile

        script = (
            "import sys, pdfplumber, parser_common\n"
            "from reportlab.pdfgen import canvas\n"
            "c = canvas.Canvas(sys.argv[1]); c.setFont('Helvetica', 10)\n"
            "c.drawString(72, 700, 'Statement Period 01/15/2026 to 02/14/2026')\n"
            "c.saveState(); c.translate(30, 400); c.rotate(90); c.drawString(0, 0, 'REF 9921 MARGIN'); c.restoreState()\n"
            "c.drawString(72, 680, 'Previous Balance 1,234.56')\n"
            "c.setFont('Helvetica', 0.24); c.drawString(500, 100, 'x'); c.save()\n"
            "with pdfplumber.open(sys.argv[1]) as pdf:\n"
            "    page = pdf.pages[0]\n"
            "    assert any(ch['size'] < 1 for ch in page.chars)\n"
            "    print(page.extract_text(x_tolerance_ratio=parser_common.SPACE_GAP_EM) == parser_common.page_text(page))\n"
        )
        scripts = os.path.join(os.path.dirname(__file__), "..", "scripts")
        with tempfile.TemporaryDirectory() as tmp:
            out = subprocess.run([sys.executable, "-c", script, os.path.join(tmp, "margin.pdf")],
                                 cwd=scripts, capture_output=True, text=True, check=True).stdout
        self.assertEqual(out.strip(), "True")


def _embedded_cmap_pdf(path, cmap: bytes, heading: str, body: str) -> None:
    """A page whose heading is set in a Type0 font with cmap embedded as its
    encoding (each code and CID a character's code point), and its body in
    Helvetica: how Ameriprise's statements set their headings."""
    to_unicode = (b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                  b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                  b"1 beginbfrange <0020> <007E> <0020> endbfrange\n"
                  b"endcmap CMapName currentdict /CMap defineresource pop end end\n")
    content = (b"BT /F2 18 Tf 72 720 Td <%s> Tj ET\n" % "".join("%04X" % ord(c) for c in heading).encode()
               + b"BT /F1 10 Tf 72 690 Td (%s) Tj ET\n" % body.encode())

    def stream(data, extra=b""):
        return b"<< /Length %d %s >>\nstream\n%s\nendstream" % (len(data), extra, data)

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>",
        stream(content),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type0 /BaseFont /Headings-Bold /Encoding 7 0 R"
        b" /DescendantFonts [8 0 R] /ToUnicode 9 0 R >>",
        stream(cmap, b"/Type /CMap"),
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Headings-Bold"
        b" /CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >>"
        b" /FontDescriptor 10 0 R /DW 600 >>",
        stream(to_unicode),
        b"<< /Type /FontDescriptor /FontName /Headings-Bold /Flags 32 /FontBBox [0 -200 1000 900]"
        b" /ItalicAngle 0 /Ascent 900 /Descent -200 /CapHeight 700 /StemV 120 >>",
    ]
    out, offsets = bytearray(b"%PDF-1.7\n"), []
    for n, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    with open(path, "wb") as f:
        f.write(bytes(out))


class EmbeddedCMapTest(unittest.TestCase):
    """A font whose encoding is a CMap embedded under a name of its own, or
    none: pdfminer, which looks CMaps up by name, read none of its text."""

    CMAPS = {
        "named": b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                 b"/CMapName /Statement-Headings-H def\n"
                 b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                 b"2 begincidrange <0020> <0060> 32 <0062> <007E> 98 endcidrange\n"
                 b"1 begincidchar <0061> 97 endcidchar\n"
                 b"endcmap CMapName currentdict /CMap defineresource pop end end\n",
        "identity": b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                    b"/Identity-H usecmap\n"
                    b"endcmap CMapName currentdict /CMap defineresource pop end end\n",
        # Identity, with one code of its own: every other code is still its CID.
        "identity, one entry": b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
                                b"/Identity-H usecmap\n"
                                b"1 begincidchar <0059> 89 endcidchar\n"
                                b"endcmap CMapName currentdict /CMap defineresource pop end end\n",
    }

    def test_a_heading_in_an_embedded_cmap_font_is_read(self):
        # Read in a subprocess, as PageTextTest's pages are: a unit test
        # stubs pdfplumber in this one.
        import json
        import subprocess
        import tempfile

        script = (
            "import json, sys, pdfplumber, parser_common\n"
            "with pdfplumber.open(sys.argv[1]) as pdf:\n"
            "    print(json.dumps(parser_common.page_text(pdf.pages[0]).splitlines()))\n"
        )
        scripts = os.path.join(os.path.dirname(__file__), "..", "scripts")
        for kind, cmap in self.CMAPS.items():
            with self.subTest(kind), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "statement.pdf")
                _embedded_cmap_pdf(path, cmap, "Your Statement", "Beginning balance 1,234.56")
                out = subprocess.run([sys.executable, "-c", script, path],
                                     cwd=scripts, capture_output=True, text=True, check=True).stdout
                self.assertEqual(json.loads(out), ["Your Statement", "Beginning balance 1,234.56"])


def _account_values(statement_date="2026-03-31", **row):
    base = {"account": "1234", "accountType": "Brokerage", "period_start": "2026-01-01",
            "opening_value": 100000.0}
    base.update(row)
    return {"institution": "Sample Broker", "statementDate": statement_date,
            "tables": {"account_values": [base]}}


def test_an_account_value_is_the_statements_printed_opening_value():
    import pytest

    parser_common.validate_multi_table_parse_result(_account_values(), "m")
    # A margin account can open below zero.
    parser_common.validate_multi_table_parse_result(_account_values(opening_value=-250.0), "m")
    parser_common.validate_multi_table_parse_result(
        _account_values(institution="Other Broker", provider_account_id="acct-a"), "m")
    # A statement with no date of its own has nothing to hold period_start to.
    parser_common.validate_multi_table_parse_result(
        _account_values(statement_date="", period_start="2030-01-01"), "m")
    missing = _account_values()
    del missing["tables"]["account_values"][0]["opening_value"]
    for bad, says in ((missing, "missing key"),
                      (_account_values(opening_value="100000"), "must be a number"),
                      (_account_values(opening_value=None), "must be a number"),
                      (_account_values(opening_value=True), "must be a number"),
                      (_account_values(period_start="01/01/2026"), "period_start'] must be YYYY-MM-DD"),
                      (_account_values(period_start="2026-04-01"), "after the statement's date"),
                      (_account_values(closing_value=1.0), "unexpected key")):
        with pytest.raises(ValueError, match=says):
            parser_common.validate_multi_table_parse_result(bad, "m")


def test_accounts_ending_alike_each_give_a_row_but_one_account_gives_one():
    import pytest

    # OrbySystems keeps an account by its last four digits, so two accounts
    # whose numbers end alike are one account there, and their opening values
    # are added when stored. The statement is not refused for it.
    alike = _account_values(account="11111234")
    alike["tables"]["account_values"].append(
        dict(alike["tables"]["account_values"][0], account="22221234", accountType="IRA", opening_value=5.0))
    parser_common.validate_multi_table_parse_result(alike, "m")
    # The same account twice is one figure read twice: adding it would double it.
    twice = _account_values()
    twice["tables"]["account_values"].append(dict(twice["tables"]["account_values"][0], opening_value=5.0))
    with pytest.raises(ValueError, match="more than once"):
        parser_common.validate_multi_table_parse_result(twice, "m")
    # A provider's feed tells two accounts ending alike apart by its own
    # IDs for them: two rows, not a repeat.
    masked = _account_values(account="1234", provider_account_id="acct-a")
    masked["tables"]["account_values"].append(
        dict(masked["tables"]["account_values"][0], provider_account_id="acct-b", opening_value=5.0))
    parser_common.validate_multi_table_parse_result(masked, "m")
    # A row naming the statement's own institution is the same account as one naming none.
    named = _account_values()
    named["tables"]["account_values"].append(
        dict(named["tables"]["account_values"][0], institution="Sample Broker"))
    with pytest.raises(ValueError, match="more than once"):
        parser_common.validate_multi_table_parse_result(named, "m")


def _account_aliases(**row):
    base = {"account": "8094", "alias": "5172"}
    base.update(row)
    return {"institution": "Sample Broker", "statementDate": "2026-03-31",
            "tables": {"account_aliases": [base]}}


def test_an_account_alias_is_another_ending_never_a_number():
    import pytest

    parser_common.validate_multi_table_parse_result(_account_aliases(), "m")
    parser_common.validate_multi_table_parse_result(_account_aliases(institution="Other Broker"), "m")
    for bad, says in ((_account_aliases(alias="129-555172"), "four digits"),
                      (_account_aliases(alias="51726"), "four digits"),
                      (_account_aliases(alias="X336"), "four digits"),
                      (_account_aliases(alias=5172), "four digits"),
                      (_account_aliases(alias="8094"), "its own account"),
                      (_account_aliases(account="129-555172-260"), "four digits"),
                      (_account_aliases(accountType="Brokerage"), "unexpected key")):
        with pytest.raises(ValueError, match=says):
            parser_common.validate_multi_table_parse_result(bad, "m")


def test_an_alias_names_one_account():
    import pytest

    shared = _account_aliases()
    shared["tables"]["account_aliases"].append({"account": "2050", "alias": "5172"})
    repeated = _account_aliases()
    repeated["tables"]["account_aliases"].append({"account": "8094", "alias": "5172"})
    another = _account_aliases()
    another["tables"]["account_aliases"].append({"account": "5172", "alias": "4471"})
    for bad in (shared, repeated, another):
        with pytest.raises(ValueError, match="more than one account|more than once"):
            parser_common.validate_multi_table_parse_result(bad, "m")
    # One account may go by two other endings.
    two = _account_aliases()
    two["tables"]["account_aliases"].append({"account": "8094", "alias": "4471"})
    parser_common.validate_multi_table_parse_result(two, "m")
