# Parser IO contract

Every parser under `scripts/institutions/` (PDF) and
`scripts/csv_institutions/` (CSV / `.xlsx`) exposes a `detect()` / `parse()`
pair. The dispatchers (`scripts/bank_statement.py`,
`scripts/csv_statement.py`) auto-discover every parser file in their
directory and try each one's `detect()` in `(PRIORITY, filename)` order,
first match wins, then call that parser's `parse()`. The result is
strictly validated by `scripts/parser_common.py`
(`validate_parse_result` / `validate_multi_table_parse_result`) before it
is printed as JSON — an extra, missing, or wrong-typed key fails loudly
with a message naming the parser and field, never silently as zeroed
data. OrbySystems re-checks the same shape on the Go side
(`json.Decoder.DisallowUnknownFields`).

Every parser also declares its **support tier** on a line of its own,
`SUPPORT_TIER = parser_common.SUPPORT_TIER_<TIER>`: `verified` (at least
one clean import of a real statement), `provisional` (built from a real
statement's layout, awaiting that import), `untested` (public samples or
invented data only) or `demo` (an invented institution). The dispatcher
reports it with every failure, and OrbySystems decides from it what to
offer the user. A parser that declares none is treated as untested.

A bundled parser may also declare `PARSER_REVISION`, an integer from 1
raised whenever the parser changes. A failure's diagnostic reports it as
`parserRevision`, so a report says which revision ran. A dropped-in
parser's revision is not reported.

**A dropped-in parser that claims a document and then fails is passed
over** (`parser_common.read_claimed`). The document is read as if that file
weren't installed: the bundled parser it replaced, if any, claims it in its
slot, then the parsers after it, and the first match reads it. The
dispatcher lists every drop-in it passed over under `failedExtraParsers`,
beside the diagnostic and never inside it:
`[{"file": "<name>.py", "code": ..., "stage": ...}]`. The list appears on a
successful read and on a failure, and the file name is the user's own. When
nothing after the drop-in claims the document, the failure is the drop-in's.

A bundled parser that fails still ends the read, because the parsers after
it are less specific readings. For example, `bofa_checking`'s `detect()`
also claims the combined statements `bofa_checking_combined` reads.
Nothing is passed over when one parser is asked for, with
`--expected-parser` or `--only-extra-parser`.

**A dropped-in file that doesn't load is named too.** A syntax error, a
relative import, a module the sandbox doesn't have, `@dataclass`, or no
`detect()`/`parse()` pair: the file is skipped, and a bundled parser of its
name goes on reading in its place. Every read lists such files - on a
match, on a failure and when nothing was detected - under
`unloadedExtraParsers`, beside the diagnostic and never inside it:
`[{"file": "<name>.py", "code": "PARSER_LOAD_...", "stage": "load", ...}]`.
`code` is `PARSER_LOAD_SYNTAX`, `PARSER_LOAD_RELATIVE_IMPORT`,
`PARSER_LOAD_MISSING_MODULE`, `PARSER_LOAD_IMPORT`, `PARSER_LOAD_DATACLASS`,
`PARSER_LOAD_NO_DETECT_PARSE` or `PARSER_LOAD_ERROR`. Where known, `line`
is the line in the file, `module` the module it could not import, `error`
the exception's class, and `replaces` the bundled parser reading in its
place. The exception's text is never in it.

`bank_statement.py --check-extra-parsers --extra-parsers-dir <dir>` prints
just that list for the whole folder, and reads nothing. When the parser
`--expected-parser` or `--only-extra-parser` names is one that doesn't
load, the read fails at once, before anything is detected: the diagnostic
has `stage: "load"` and `parserId: "external_parser"`, and the message,
for whoever is building or trying the file, quotes the error.

## `detect()`

| dispatcher | signature |
|---|---|
| `bank_statement.py` (PDF) | `detect(head_text: str) -> tuple[bool, str]` |
| `csv_statement.py` (CSV/xlsx) | `detect(header: list[str], sample_rows: list[list[str]]) -> tuple[bool, str]` |

Returns `(matched, reason)`. `reason` is a short diagnostic — on a match
what was found, on a non-match why (which marker/column was missing) — so
a rejected document's output can explain why nothing recognized it. A
`detect()` that raises is treated as an ordinary non-match.

## `parse()` — `KIND_BANK` (the default)

Checking / savings / credit-card statements and CSV exports. A module
does **not** opt in; this is the default.

```python
def parse(pages_text: list[str], pdf_path: str, vision: dict | None) -> dict   # PDF
def parse(rows: list[dict[str, str]], path: str) -> dict                        # CSV
```

Result — **exactly** these keys:

| key | type | notes |
|---|---|---|
| `institution` | `str` | may be `""` |
| `statementDate` | `str` | `""` or `YYYY-MM-DD` |
| `transactions` | `list[dict]` | may be empty |
| `needsVisionOcr` | `bool` | optional, default `False`; PDF only — check images could be OCR'd but no `vision` was supplied |
| `checks` | `list[dict]` | optional — the statement's own arithmetic; see "Checks" below |
| `accountOwners` | `list[dict]` | optional — the names printed for accounts on this statement; see "Account owners" below |

There is **no** top-level `account` / `accountType` — one statement can
cover several accounts, so they live per transaction.

### Account owners

`accountOwners` is available on bank and brokerage results. Each entry has
`account` (the same last 3–4 characters used on its rows) and
`ownerName` (the account holder or registered trust name printed on the
statement). Emit one entry per account only when the document actually names
its owner. Preserve joint registrations as one printed name. Do not derive an
owner from a mailing address, payee, employer, advisor, account product title,
or the person running OrbySystems. Omit the list when the owner cannot be read
confidently. Names in this list are personal data and must stay in the local
parser result; parser diagnostics and support reports must never include them.
An entry may also include `institution` when it differs from the result's
top-level institution, matching the row's `institution` field.

The dispatcher then normalizes every name (`parser_common.normalize_account_owners`),
so a parser reports the name as printed and does not clean it up itself:
a person is reduced to first and last name, since middle names and initials
are printed differently from one document to the next ("LAST, FIRST M" is
turned around, and a suffix such as JR is dropped); a joint registration
("A B & C D") is reduced one holder at a time; and a trust or other entity
(TRUST, LLC, ESTATE, FBO, TTEE, and similar) keeps its printed name, minus a
trailing agreement date such as "U/A 12/02/22" or "DTD 07/17/1995".

The app keeps a user's correction separate from this statement evidence, and
the correction wins. A later statement can update the inferred name without
overwriting that correction.
For single-account PDFs, the dispatcher also recognizes an explicit
`Account holder:`, `Account owner:`, `Registered owner:`, `Participant name:`,
`Cardmember name:`, or `Client name:` line when it contains one unambiguous
name. Multi-account and unlabeled registrations belong in the institution
parser.

For a single-account CSV or `.xlsx` export, the dispatcher recognizes the
same explicit holder or owner labels when they are column headers and have
one unambiguous value.

A parser delivered to an older app must omit `accountOwners` if that app's
Go result decoder predates the field, as with any new optional contract key.

Each `transactions[]` entry — **exactly**:

| key | type | notes |
|---|---|---|
| `date` | `str` | `YYYY-MM-DD` |
| `description` | `str` | non-empty after `.strip()` |
| `amount` | `int`/`float` | signed — see below |
| `balance` | `int`/`float`/`None` | key required, value may be `null` |
| `account` | `str` | last 3–4 digits, or `""` |
| `accountType` | `str` | e.g. `Checking` / `Savings` / `Credit Card`, or `""` |
| `reference` | `str` | optional — the issuer's own reference number |
| `institution` | `str` | optional — only if it differs from the statement's primary |
| `provider_account_id` | `str` | optional — an account-data provider's own ID for the account (an aggregator's `account_id`), never an account number; a statement parser leaves it out (see "Account numbers") |
| `currency_code` | `str` | optional — ISO 4217 code of the account's currency (`"EUR"`); leave it out for US dollars |
| `account_name` | `str` | optional — the account's own name in a file that gives no number for it (an app's export: `"Chase Freedom"`); see "Records" |

**Currency.** Amounts are in the account's own currency, never converted.
A row without `currency_code` is in US dollars, so a US parser leaves it
out. A parser for an account in another currency sets it on every row: the
dispatcher accepts three letters in any case and prints them upper-cased
(`parser_common.normalize_currency_codes`); anything else ("Euro", "€")
fails validation. The same key, with the same rule, is allowed on a
`KIND_BROKERAGE` parser's `cash_transactions` rows. OrbySystems keeps each
currency apart: a project reports in one currency and never adds another
into it (orby-core `docs/currency-on-cash-rows.md`).

**Emit it only for apps that accept it.** An app validates parser output
against its own copy of this contract and rejects an unknown key, which
fails the whole statement. `currency_code` is accepted from the first
release after v1.0.2; a parser delivered to, or dropped in by, a user on
an older release must leave it out.

`vision`, when not `None`, is `{"endpoint", "model", "api_key"}` for an
OpenAI-compatible vision-capable chat endpoint (`check_ocr.py` uses it to
read embedded check images). `pdf_path` is the original file for a parser
that must re-open the PDF itself. Most parsers ignore both. The PDF may be
password-protected: open it with `pdfplumber.open(pdf_path)`, naming no
password, and the dispatcher supplies the one the user typed.

## `parse()` — `KIND_BROKERAGE`

A brokerage statement commonly has several sections worth structured
data. The module sets `KIND = parser_common.KIND_BROKERAGE` at module
scope and returns a `tables` dict instead of `transactions`:

```python
KIND = parser_common.KIND_BROKERAGE
def parse(pages_text: list[str], pdf_path: str) -> dict   # no vision / needsVisionOcr
```

Result — **exactly** `institution` (`str`), `statementDate` (`str`),
`tables` (`dict[str, list[dict]]`), and optionally `checks` and `accountOwners` (see "Checks" and "Account owners"
below). `tables` keys must be a subset of:

- **`cash_transactions`** — identical row shape to a `KIND_BANK`
  `transactions[]` row.
- **`brokerage_transactions`** — required: `date`, `description`,
  `amount`, `account`, `accountType`. Optional: `action`,
  `transaction_type`, `subtype`, `symbol`, `security_id`,
  `security_id_type`, `quantity`, `price`, `commission_and_fees`,
  `realized_gain`, `realized_gain_term`, `related_security_id`,
  `currency_code`, `transaction_time`, `status`, `reference`,
  `cancel_reference`, `provider_account_id`, `institution`,
  `account_name`, `amount_missing`. `amount_missing` (`bool`) marks a row whose statement
  printed no cash value — a dash rather than `0.00`: set `amount` to `0.0`
  and `amount_missing` to `true`, and OrbySystems flags the row for the
  user to value.
- **`brokerage_holdings`** — required: `symbol`, `account`,
  `accountType`. Optional: `description`, `quantity`, `price`,
  `current_value`, `cost_basis_total`, `average_cost_basis`,
  `percent_of_account`, `estimated_annual_income`, `estimated_yield`,
  `type`, `subtype`, `security_id`, `security_id_type`, `cusip`, `isin`,
  `sedol`, `figi`, `currency_code`, `price_as_of`, `price_time`,
  `vested_quantity`, `vested_value`, `position_type`,
  `market_identifier_code`, `sector`, `industry`, `is_cash_equivalent`,
  `tax_lots_json`, `provider_account_id`, `institution`, `account_name`.

  **Tax lots.** `tax_lots_json` is the lots the statement prints for the
  position, as a JSON list written by `parser_common.tax_lots_json`: each
  lot `{"acquired_date": "YYYY-MM-DD", "quantity": n, "cost_basis": n}`,
  the trade date the statement prints, the lot's shares (a bond's face
  value), and its cost (the adjusted cost, when the statement prints
  one), left out when it prints none. The lots are the position: their
  quantities add up to `quantity`, their costs to `cost_basis_total`
  when every lot has one, and none is dated after `statementDate`;
  `parse()` rejects any that do not. OrbySystems dates a position's
  first lots from them instead of estimating a date. Leave the field out
  for a position whose lots the statement does not print, or prints
  without their dates; never invent a lot to make them add up.
- **`account_values`** — one row per account on the statement: its value
  at the start of the statement's period, as printed ("Beginning Value",
  "Beginning Market Value", "Beginning Balance"). Required: `account`,
  `accountType`, `period_start` (`YYYY-MM-DD`, the first day the period
  covers, never after `statementDate`), `opening_value` (a number, as
  printed; below zero for an account that opens owing). Optional:
  `institution`, `provider_account_id`. It is the account's total, not its
  holdings: OrbySystems uses it as the account's value before its first
  holdings snapshot, so one statement is enough to measure a return. Take
  the period's figure, not a year-to-date one printed beside it, and leave
  the closing value out: the holdings give it. A statement that prints no
  opening value, and every export, leaves the table out. A failed
  `balance` check does not change the row: it is still the printed
  figure. Two accounts whose numbers end in the same digits each give
  their own row; OrbySystems keeps accounts by their last four digits, so
  it adds the two together, as it does their holdings. The same account
  twice is refused: it is one figure read twice. A row names its account
  by `account` and, from a provider's feed, `provider_account_id`; a
  statement parser has nothing else to tell two accounts ending alike
  apart, so it adds their values into one row, or leaves both out.

  **Emit it only for apps that accept it.** `account_values` is accepted
  from the first release after v1.1.6. An older app rejects the unknown
  table and fails the whole statement, so a parser delivered to, or
  dropped in by, a user on an older release must leave it out.
- **`account_aliases`** — one row per other ending an account on the
  statement was filed under. Required: `account` (the account as the
  statement's rows name it) and `alias` (the other ending), each three or
  four digits, never more, and never the same. Optional: `institution`.
  An alias is the ending an earlier revision of the parser filed the
  account under, where the parser now files it under another: the one the
  institution's own site names it by (Morgan Stanley's site names
  `123-456789-012` by `6789`, which its rows now carry, where revisions
  before filed it by the whole number's `9012`). Importing the statement
  moves the rows the project has under the alias to `account`, and what
  the user set on the account with them, so the account stays one; the
  number itself is never needed. OrbySystems also checks a downloaded
  statement against the row that named it by either. An alias names one
  account's old rows: an ending two accounts of the statement share, one
  another account is filed under, or one of two accounts now filed under
  one ending is left out, and a row is given once. Accepted from the first
  release after v1.1.7, with the same rule as `account_values` for an
  older app.

Any of these tables may be omitted or empty.

A share movement with no cash behind it (merger, assignment, expiry,
share-lending adjustment) is a `brokerage_transactions` row with
`transaction_type = "corporate_action"`, `amount` `0.00`, the share
change in `quantity`, never negative (see "Sign of `quantity`"),
`corporate_event` saying which kind (below), `subtype` `"Out"` for the security
leaving or `"In"` for the one arriving, and — when the statement names the
security on the other side — its identifier in `related_security_id`.

**Every `corporate_action` row sets `corporate_event`**, from a closed list in
`scripts/transaction_vocabulary.json` (`corporate_events`); `parse()` rejects
any other value, and rejects the field on a row that is not a corporate
action. It says what the *statement shows*, never a guessed cause:

| kind | values |
|---|---|
| stated | `split`, `reverse_split`, `spinoff`, `merger_in`, `merger_out`, `conversion_in`, `conversion_out`, `expired`, `assigned`, `exercised`, `cash_in_lieu` |
| observed (shape only) | `share_distribution` (shares arrive, no cash, no stated reason), `share_exchange_in`, `share_exchange_out` |
| other | `other` |

The issuer's word stays in `action` for display; nothing downstream matches
on it, because the same word means different things at different
institutions (Fidelity prints a split as a bare `Distribution`; a cash
`Distribution` is `transaction_type: distribution`, a different field). When
a statement does not say what a share movement was, use the observed kind:
OrbySystems resolves it after import from the surrounding data (adjacent
holdings snapshots) or asks the user, and keeps that answer apart from this
field so a re-parse never overwrites it. `parser_common.label_event(label,
direction)` reads a stated event out of an issuer's label for a parser that
only has the label; `parser_common.set_corporate_events(rows)` applies it to
every row that has none (else `other`).

A parser that predates the field (a user's own) still works: OrbySystems
derives the value from the row and warns at import. A bundled parser is held
to it by `tests/test_transaction_vocabulary.py`.

**A transfer says its direction in `subtype`**: every `transfer_in`,
`transfer_out` and `internal_transfer` row sets it to `"In"` or `"Out"`.
`transfer_in` / `transfer_out` also name the direction in the type.
`internal_transfer` is the *scope* (both sides are the user's own accounts,
which the linker and the performance figures rely on) and carries no direction
of its own, so on it `subtype` is the only place the direction is, whether or
not cash moves. When cash moves, `amount` is signed as on every row (positive
in, negative out) and must agree. `parse()` rejects a transfer whose type,
`subtype` and `amount` disagree.

**Sign of `quantity`.** A transaction's `quantity` is never negative, on any
row: a sale is a `sell` with a positive quantity, and shares leaving by
transfer or corporate action are a positive quantity with `subtype` `"Out"`.
The direction is never in the number. On a trade or income row (`buy`,
`sell`, `redemption`, `dividend`, ...) the type and the signed `amount` say
which way it went. On a transfer it is `subtype` (above). On a
`corporate_action` it is `subtype`, and also `corporate_event` when the event
implies a direction (a `_in` / `_out` event, `share_distribution` and
`spinoff` arriving, `expired`, `assigned` and `exercised` leaving:
`corporate_event_directions` in the vocabulary); `parse()` rejects a
`subtype` that contradicts its event, since the event is authoritative. For
an event that implies none (`split`, `reverse_split`, `cash_in_lieu`,
`other`), `subtype` alone says which way.

A statement that prints shares leaving as a negative number is read the same
way: `parser_common.set_directions(rows)`, called last (after
`set_corporate_events`), sets `subtype` on every transfer and corporate action
from what the parser set, else the type, else the event, else the sign of
`amount`, else the sign of `quantity` as printed, and then makes every
quantity positive. A holding's `quantity` is different and keeps its sign: a
written option contract is a negative holding.

### Strict mode and backwards-compatible mode

The rules added with `corporate_event` and the direction / unsigned-quantity
contract (a `corporate_action` sets `corporate_event`; a transfer or corporate
action says `In` / `Out` in `subtype`, agreeing with its type, event and amount;
a transaction's `quantity` is never negative) are enforced in two ways:

| mode | when | a broken rule is |
|---|---|---|
| **strict** (`--strict`) | writing and testing a parser: the test suite, a build's trial (`TrialParseCandidate`) | an error that fails `parse()`, naming the row |
| **backwards compatible** (the default) | importing a statement | a warning on the import, one line per rule with the row count; a `corporate_event` that is invalid or on the wrong row is dropped so the importer derives it |

So a parser written before these rules (a user's own) keeps importing, and the
import shows what to fix. A negative quantity from such a parser reaches the
importer as printed, and OrbySystems reads its sign as the direction only on a
row with no `subtype` `In` / `Out` to say so. `tests/conftest.py`'s
`run_statement` passes `--strict`, and `tests/test_transaction_vocabulary.py`
fails if any bundled parser draws a warning in the default mode. Rules that
existed before - an unknown `transaction_type`, a wrong-typed field - are
errors in both.

### Declaring what a format cannot contain: `NOT_APPLICABLE`

A module may declare vocabulary terms that **cannot occur** in the statements it
reads, each with a reason in words a user can read:

```python
NOT_APPLICABLE = {
    "option:*": "A 401(k) plan holds no option contracts.",
    "corporate_event:split": "...",
}
```

A term is `<field>:<value>` or `<field>:*`, where field is `transaction_type`,
`corporate_event` or `option` (`call`, `put`, `expired`, `assigned`,
`exercised`). Data Metrics then says **not applicable** (with the reason)
instead of **not seen**. Declare only what the *format* cannot hold; never
something the parser merely does not read - that is a gap, and "not seen" is
how it gets noticed. A term is not applicable to an institution only when every
parser that has read that institution declares it. An unknown term is dropped,
and `tests/test_transaction_vocabulary.py` fails a bundled module that declares
one.

### `action` and `transaction_type` are not the same kind of field

| field | what it is | governed? |
|---|---|---|
| `action` | the **issuer's own word**, for display. A CSV parser passing the export's column through verbatim is legitimate. | free text |
| `transaction_type` | the **machine-readable classification**. | closed vocabulary — `parse()` rejects anything else by name |

The vocabulary lives in `scripts/transaction_vocabulary.json`, which is the
single copy: `parser_common.py` validates against it and OrbySystems reads the same
file out of the embedded scripts tree to build the SQL that decides what
counts as money moving.

**This matters most for money entering or leaving an account**, because every
growth figure OrbySystems reports is computed net of it. A contribution that nothing
recognises as a contribution is not an error and not a gap — it is reported
as *investment gain*, and the account appears to have earned its own
deposits. Detection used to be two words (`action IN ('Deposit',
'Withdrawal')`) plus one convention that four parsers happened to follow, so
a parser calling it `Contribution`, `Rollover`, `Journal` or `Direct Deposit`
produced exactly that, silently.

So: **if a row moves money in or out, set `transaction_type`.** The flow
classes are `deposit`, `withdrawal`, `contribution`, `distribution`,
`transfer_in`, `transfer_out`, `internal_transfer`, `rollover_in`,
`rollover_out`. Use `internal_transfer` when the two sides are both the
user's own accounts — those net to zero across a portfolio and must not
count as contributions to it.

The vocabulary also lists issuer words per class, honoured on a row that
carries no `transaction_type`. That list is a safety net, not the guarantee.
What actually closes the hole is that an **unrecognised word is reported**:

- a row that sets `transaction_type` is classified, and its `action` is never
  checked — a corporate action's label is lifted verbatim out of the
  statement, so checking it would be wrong;
- a row that sets none is classified by `action` alone, so that word must
  appear somewhere in the vocabulary. For a bundled parser,
  `tests/test_transaction_vocabulary.py` fails CI. For a user's own parser,
  OrbySystems warns at import that those rows are not being counted as money moving.

Adding a word is one line of JSON — in `flows[].actions` if it means money
moved, in `non_flow_actions` if it does not (and under `non_flow_classes`
if any figure should count it). Setting `transaction_type` is better,
because then the question never arises.

### What OrbySystems reads besides money movement

**Set `transaction_type` on every row, not only on flows.** OrbySystems
resolves each row to one `transaction_types` value: the row's own
`transaction_type`, else the class its `action` is listed under
(`flows[]` or `non_flow_classes` in the vocabulary), else nothing. Every
figure reads that resolved class, never the `action` word:

| figure | reads |
|---|---|
| income by security, the income view | `dividend`, `interest` |
| tax lots | `buy` (a reinvestment is a `buy`), `sell`, `redemption` (a bond's maturity, a fund's or a CD's redemption: its shares leave as a sale's do) |
| performance charges (`v_period_return`) | `fee` (margin interest is a `fee`) |
| contributions and withdrawals | the flow classes above |

So "Qualified Dividend" with `transaction_type: "dividend"` is a dividend.
An unclassified "Qualified Dividend" is in none of these figures.

**Symbols.**
- `symbol` is the ticker whenever the statement prints one for that
  security anywhere, holdings included.
- When it prints none, leave `symbol` empty and put the CUSIP in
  `security_id` with `security_id_type: "CUSIP"`. OrbySystems resolves it to
  a ticker by name where it can, and keys it by CUSIP until then. Don't
  put a CUSIP in `symbol`.
- An option contract's `symbol` is its OCC code: the underlying's ticker,
  the expiry as `YYMMDD`, `C` or `P`, then the strike, e.g.
  `AVGO260918C420`. OrbySystems recognises an option by that shape alone. A
  contract row carrying anything else is left out of every option figure,
  and OrbySystems warns at import.

**Option expiries and assignments** are corporate actions:
- `transaction_type: "corporate_action"`, `subtype: "Out"`, `amount` `0.00`;
- `symbol` is the contract's OCC code;
- `action` names the event. Any label containing the word *expired*,
  *expiration* or *expiry*, or *assigned* or *assignment*, in any case,
  will do ("Expired Out", "Option Expiration"); see
  `corporate_action_events` in the vocabulary.

The option figures use those rows to find where a contract ended.

**Charges reported only in the summary.** Some statements report the
period's charges as a summary line rather than as rows (Fidelity's
"Transaction Costs, Fees & Charges"). Emit them as one row:
`transaction_type: "fee"`, `action: "Fee"`, dated the statement's closing
date. Performance books fee rows as charges, which is what makes a
period's investment gain agree with the statement's own change in
investment value.

**Realised gains.** When the statement prints a gain or loss per
disposal, put it in `realized_gain`, signed (a loss is negative), and set
`realized_gain_term` to `"Short-term"` or `"Long-term"`.

`bank_statement.py` normalizes a `KIND_BANK` match into the same envelope
(`tables = {"cash_transactions": transactions}`) before printing, so
consumers see one output shape regardless of which kind matched.

## `parse()` — `KIND_RETAIL`

A retailer's own record of what was bought (an order history export, a
receipt), one row per item. The module sets `KIND =
parser_common.KIND_RETAIL` and returns the same `tables` envelope a
`KIND_BROKERAGE` module does, with the table `retail_items` (and
`retail_returns`, below):

```python
KIND = parser_common.KIND_RETAIL
def parse(pages_text: list[str], pdf_path: str) -> dict        # institutions/
def parse(rows: list[dict[str, str]], csv_path: str) -> dict   # csv_institutions/
```

Result — **exactly** `institution` (the retailer), `statementDate`
(`""` for an export with no date of its own), `tables`, and optionally
`checks`. Each `retail_items` row:

| key | type | notes |
|---|---|---|
| `date` | `str` | `YYYY-MM-DD`, the day of the order or purchase |
| `description` | `str` | the item as the retailer names it; non-empty |
| `amount` | `int`/`float` | the line in full: items, their tax, the line's shipping, less its discounts. Negative is money spent, positive a refund |
| `order_id` | `str` | the retailer's order or receipt number. On a refund, the order it gives money back for |
| `line_type` | `str` | `"purchase"` or `"refund"`. Required, and checked against the sign of `amount` |
| `quantity`, `unit_price`, `tax`, `shipping`, `discount` | number or `null` | optional. `tax` is the line's, not one unit's. `discount` as printed |
| `charge_group` | `str` | optional. Names the rows the retailer charged together (a shipment, a receipt), which is what one card charge is |
| `payment_method` | `str` | optional, as printed |
| `item_id` | `str` | optional. The retailer's own item number |
| `retailer_category` | `str` | optional. The department, when the retailer prints one |
| `currency_code`, `status` | `str` | optional |
| `institution` | `str` | optional. Only when the row's store differs from the result's |
| `subscribe_and_save` | `bool` | optional. The line came by the retailer's repeat-delivery program (Amazon's Subscribe & Save). It is the line's, not the item's: the same item can arrive by subscription and be ordered normally |
| `digital` | `bool` | optional. The line is a digital item (an ebook, an audiobook, a video, an app), or a refund of one: nothing was shipped |

There is no `account` or `accountType`: a retailer is not an account.
`payment_method` is never masked or normalized. A phone's wallet gives the
retailer its own number for a card, so the digits on a receipt need not be
the card's. An item that was cancelled and never charged is left out.

**A refund is its own row, never a change to the purchase.** What was
bought stays as it was bought; the money back is a second row with
`line_type` `"refund"`, a positive `amount`, the refund's own date and the
`order_id` of the order it refunds. That shared `order_id` is what lets a
user see an order beside what came back from it. A retailer often says
only which order a refund is for, not which item: do not guess the item in
the parser. OrbySystems works it out from the order's rows after the
import, and shows the refund against the order when it cannot.

**A return is a table of its own, `retail_returns`.** A return the
customer started is no money; the money back, when it comes, is a refund
row in `retail_items` with the same `order_id`. A return with no refund for
its order yet is a refund still to come. A `KIND_RETAIL` module may return
`retail_returns` beside or instead of `retail_items`, one row per return:

| key | type | notes |
|---|---|---|
| `date` | `str` | `YYYY-MM-DD`, the day the return was started |
| `order_id` | `str` | the order the return is for |
| `return_id` | `str` | the retailer's return number; one row each. Where the retailer prints none, one made the same way in every export, so a later import updates the row, and that no real number can match (Amazon's: `order:<order_id>`) |
| `amount` | number or `null` | optional. What the return is for, positive. A guide only: it is not money |
| `currency_code`, `reason` | `str` | optional, as printed |
| `resolution` | `str` | optional. `"refund"` or `"exchange"`: what the customer asked for |
| `state` | `str` | optional. `"open"` (nothing recorded yet), `"closed"` (the item came back) or `"expired"` (it never did) |
| `returned_on` | `str` | optional. `YYYY-MM-DD`, the day it was sent back |
| `charged_back` | `bool` | optional. Refunded before the item came back, then charged again because it never did |
| `institution` | `str` | optional. Only when the row's store differs from the result's |

See `scripts/csv_institutions/amazon_order_history.py`,
`amazon_refund_details.py` and `amazon_returns_status.py`, which read three
files of one export.

## Records: `RECORDS = True`

A parser that reads somebody's records - a money app's export (Mint, YNAB,
Tiller), or a file in OrbySystems' import CSV (IMPORT-CSV.md) - rather than an
institution's statement sets `RECORDS = True` at module scope. The dispatcher
reports it as `"records": true` in the matched parser, and OrbySystems counts
the file for less than the account's statements and its institution's own
exports: where either covers the same days, theirs are the rows that count
("Where files overlap", below). A records row it keeps takes their spelling of
its institution, so it joins that account.

A records file often names its accounts but gives no number or bank for them.
Leave `account` (and `institution`) empty and set `account_name` to the
account's name in the file: OrbySystems asks the user which account each name
is - one already on file, at any institution, or a new one by its bank and
last four digits - and files the rows under it. A parser never invents a
number.

`account_name` is accepted from the first release after v1.0.3: an older
app rejects the key and with it the whole file, so a parser delivered to one
leaves it out. An older app ignores `RECORDS`, and keeps every row.

## Where files overlap

An account's rows can come from its statements (a PDF), from its
institution's own export (a CSV or `.xlsx` a `csv_institutions/` parser
reads), and from somebody's records. Each words a row its own way ("WHOLEFDS
MKT #10234", "WHOLE FOODS MARKET", "Whole Foods"), so no dedup key catches
the days two of them cover, and those days would count twice. OrbySystems
keeps one: a statement's rows over an export's, and either over records.

- A file covers an account from the date of its first row of activity to its
  last, as it was read; a statement's holdings date (its closing date)
  extends that, an export's only when it closely follows, and holdings alone
  cover no activity. Statements of one account that nearly meet (one a
  month) cover the days between them; a month with no statement is not
  covered, so an export or records fill it.
- A holding is covered only by a better file's holdings of the account on the
  same date.
- The rows a better file covers are left out whichever is imported first: a
  statement imported after an export takes the export's rows for its days
  out. The import says, per account, what it left out or took out.
- A row a lesser file has word for word stays the better file's.

A parser has nothing to do for this beyond naming its institution as that
institution's other parsers do (a bank's CSV parser as its PDF parser does),
and setting `RECORDS` when it reads records.

## Checks: the statement's own arithmetic

A statement prints figures about itself — a section's total, the opening
and closing balance, a running balance down the rows. **Report them as
`checks`, and do not raise when they disagree with the rows you read.**
`checks` is an optional top-level key, for both kinds, alongside
`transactions` or `tables`:

| Check | Keys | Holds when |
|---|---|---|
| `sum` | `label`, `table`, `rows`, `expected`, `field` (optional) | the rows' amounts add up to `expected`; `field` names another numeric column to add up instead, e.g. `current_value` for a holdings block's printed total (reported only: such a check is never explained or adjusted) |
| `balance` | `label`, `table`, `rows`, `opening`, `closing` | `opening` + the rows' amounts = `closing` |
| `running` | `label`, `table`, `rows`, `opening` (optional) | each row's `balance` = the previous row's (or `opening`) + its `amount` |
| `unread` | `label`, `lines` (`[{page, line, text}]`) | there are no lines: a line inside a transaction section that looked like a row but could not be read |

`table` names the output table (`cash_transactions` for a `KIND_BANK`
parser) and `rows` index its rows. Every figure is in the output's own sign
convention (below): whatever a credit-card parser negates, it negates in
its checks too. `label` is the statement's own name for the section;
it is shown to the user on their own machine and never leaves it. Where
OrbySystems says which check failed, in the description a request starts
from, it gives the check's kind and its label's shape, every letter as `a`
or `A` and every digit as `9`; a report gives the kind, never the label.
So name a check by its section, or by a row's place in it
(`"INCOME, row 3"`), never by a row's words, date or amount: even a shape
gives their length.

The dispatcher evaluates the checks against the rows (`scripts/statement_checks.py`)
and prints `checkResults`. When every check holds, the import is clean,
and one clean import of a real statement is what makes a provisional
parser verified. A failed check does not fail the parse, and it does not
hold the import: OrbySystems imports every row the parser read and marks
the source *partial*, recording each failed check (its label and the two
figures) on the project's Data Checks page, where the user can re-import
the file or review it. The review explains the gap from the numbers: a
section read with its sign reversed, one row with its sign reversed, a row
that should not count, lines that were not read, or nothing found. The
user's answers come back as `--adjust`, the parse runs again with them, and
the checks are evaluated again. `chase_credit_card.py` is the worked
example. So **report every disagreement as a check instead of raising**:
a statement is only refused when its structure is missing (no account, no
period, nothing readable). Older parsers that still raise on a mismatch work
as before: the import fails with a diagnostic, and nothing is imported.

The dispatcher also prints `parser` (`id`, `tier`, `bundled`): which
parser read the statement and its support tier.

## Account numbers

**A parser never outputs an account number.** `account` is its last three
or four digits; another ending it is known by goes in `account_aliases`.
`provider_account_id` is not for the number either: it is an account-data
provider's own opaque ID for the account (an aggregator's `account_id`),
which a statement does not print, so a statement parser leaves it out.
OrbySystems stores it as given, whatever its length.

## Amount sign convention

`amount` is signed by how the transaction affects the money the account
holder actually has, the same way across every account type — **not** by
how the issuing statement's own balance figure moves.

- **Negative** = poorer: withdrawals, fees, credit-card
  purchases/charges.
- **Positive** = richer: deposits, credit-card payments/credits.

For a credit-card parser, parse in the statement's own printed sign
(charges positive, payments negative), then negate every `amount` and
`balance` as the final step (`common.negate_amounts_and_balances`), and
report `Previous Balance + sum == New Balance` as a `balance` check in the
negated convention.

## Shared helpers (`scripts/institutions/common.py`)

`parse_amount`, `last4_digits`, `apply_running_balance`,
`negate_amounts_and_balances`; `tag_account`, which fills in `account` and
`accountType` on every row that has none (the usual single-account
statement); and `classify_account_type`, which turns an account title or
product name into the label OrbySystems uses (`Checking`, `Roth IRA`,
`HSA`, …), or a default you pass. Import it as `from institutions import
common`, from a `csv_institutions/` module too — never `from . import
common`, which fails when the module is loaded from the user's parsers
folder (CLAUDE.md).
