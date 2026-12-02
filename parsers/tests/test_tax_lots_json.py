"""tax_lots_json on a brokerage holding (CONTRACT.md, "Tax lots"): the lots
the statement prints for a position, each with its acquisition (trade) date,
quantity and cost basis. OrbySystems dates the position's first lots from them
instead of estimating a date. parser_common.tax_lots_json writes the field;
validate_multi_table_parse_result refuses one that does not add up.

Run:  make test  (or  .venv/bin/python -m pytest tests/test_tax_lots_json.py)
"""

from __future__ import annotations

import json

import pytest

import parser_common


def _holding(**fields):
    row = {"symbol": "99998CDE5", "account": "8475", "accountType": "Brokerage",
           "quantity": 20000.0, "cost_basis_total": 20235.0, "current_value": 19750.0}
    row.update(fields)
    return {"institution": "Example Brokerage", "statementDate": "2026-09-30",
            "tables": {"brokerage_holdings": [row]}}


LOTS = [
    {"acquired_date": "2021-05-10", "quantity": 15000.0, "cost_basis": 15360.0},
    {"acquired_date": "2026-08-13", "quantity": 5000.0, "cost_basis": 4875.0},
]


def test_the_helper_writes_lots_a_holding_accepts():
    text = parser_common.tax_lots_json(LOTS)
    assert json.loads(text) == LOTS
    parser_common.validate_multi_table_parse_result(_holding(tax_lots_json=text), "p")


def test_a_lot_without_a_cost_basis_is_accepted():
    lots = [{"acquired_date": "2021-05-10", "quantity": 20000.0}]
    parser_common.validate_multi_table_parse_result(_holding(tax_lots_json=parser_common.tax_lots_json(lots)), "p")


@pytest.mark.parametrize("lots, message", [
    ([{"acquired_date": "5/10/21", "quantity": 20000.0, "cost_basis": 1.0}], "acquired_date"),
    ([{"quantity": 20000.0, "cost_basis": 1.0}], "acquired_date"),
    ([{"acquired_date": "2026-10-01", "quantity": 20000.0}], "after the statement"),
    ([{"acquired_date": "2021-05-10", "quantity": 0.0}], "quantity"),
    ([{"acquired_date": "2021-05-10", "quantity": "20000"}], "quantity"),
    ([{"acquired_date": "2021-05-10", "quantity": 20000.0, "cost_basis": -1.0}], "cost_basis"),
    ([{"acquired_date": "2021-05-10", "quantity": 20000.0, "term": "LT"}], "unexpected"),
    ([], "at least one"),
    # The lots are the position: they must add up to its quantity.
    ([{"acquired_date": "2021-05-10", "quantity": 15000.0}], "add up"),
])
def test_lots_that_are_not_the_position_fail_by_name(lots, message):
    with pytest.raises(ValueError, match=message):
        parser_common.validate_multi_table_parse_result(_holding(tax_lots_json=json.dumps(lots)), "p")


def test_lots_whose_cost_is_not_the_positions_fail():
    lots = [{"acquired_date": "2021-05-10", "quantity": 20000.0, "cost_basis": 19000.0}]
    with pytest.raises(ValueError, match="cost"):
        parser_common.validate_multi_table_parse_result(_holding(tax_lots_json=json.dumps(lots)), "p")


def test_text_that_is_not_a_list_of_lots_fails():
    for text in ("not json", json.dumps({"acquired_date": "2021-05-10"}), json.dumps(["2021-05-10"])):
        with pytest.raises(ValueError, match="tax_lots_json"):
            parser_common.validate_multi_table_parse_result(_holding(tax_lots_json=text), "p")
