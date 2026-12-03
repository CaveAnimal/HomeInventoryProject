"""Tests for WS-1 (status, loans, verify mode) and quick wins QW-1, QW-2, QW-5.

TODO.md task 2.9 acceptance criteria:
- All ten statuses settable (except ``loaned`` directly), each writing edit_history.
- Loan open -> return -> history kept; double loan refused; overdue flag correct.
- Verify mode sets dates and marks missing.
- ``status`` (AI certainty) unchanged by every WS-1 action.
Plus the tests skipped earlier for QW-1 (CSV columns), QW-2 (value totals)
and QW-5 (failed lookups count toward the monthly limit).
"""

import csv
import io
import os
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.database import connect, migrate
from app.main import app
from app.repository import (
    GONE_STATUSES,
    LIFECYCLE_STATUSES,
    LifecycleError,
    add_cost_estimate,
    add_item_to_box,
    container_value_totals,
    count_cost_lookup_attempts_this_month,
    count_items_out_of_house,
    create_box,
    get_box_item,
    household_value_totals,
    list_loans_for_item,
    list_open_loans,
    open_loan,
    return_loan,
    set_lifecycle_status,
    verify_container,
)
from app.services import cost_lookup
from app.services.cost_lookup import CostLookupError, estimate_replacement_cost


def reset_db():
    db_path = Path(os.environ["HOME_INVENTORY_DB"])
    if db_path.exists():
        db_path.unlink()
    migrate(db_path)


@pytest.fixture
def conn():
    reset_db()
    connection = connect(Path(os.environ["HOME_INVENTORY_DB"]))
    yield connection
    connection.close()


def make_item(conn, name="Drill", box_name=None, status="confirmed", quantity=1, parent_box_id=None):
    box_id = create_box(conn, box_name or f"Box for {name}", "garage", 1, 1, 1, parent_box_id=parent_box_id)
    item_id = add_item_to_box(conn, box_id, name, quantity=quantity, status=status)
    conn.commit()
    return box_id, item_id


def history(conn, entity_type, entity_id, action):
    return conn.execute(
        "SELECT * FROM edit_history WHERE entity_type = ? AND entity_id = ? AND action = ?",
        (entity_type, entity_id, action),
    ).fetchall()


# ---------------------------------------------------------------------------
# Statuses
# ---------------------------------------------------------------------------

def test_new_items_start_in_home(conn):
    _, item_id = make_item(conn)
    item = get_box_item(conn, item_id)
    assert item["lifecycle_status"] == "in_home"
    assert item["status_note"] == ""


@pytest.mark.parametrize("status", [s for s in LIFECYCLE_STATUSES if s != "loaned"])
def test_each_status_is_settable_and_writes_history(conn, status):
    _, item_id = make_item(conn)
    set_lifecycle_status(conn, item_id, status, "a note")
    conn.commit()
    item = get_box_item(conn, item_id)
    assert item["lifecycle_status"] == status
    assert item["status_note"] == "a note"
    assert item["status_changed_at"]
    assert len(history(conn, "box_item", item_id, "lifecycle_changed")) == 1


def test_loaned_cannot_be_set_directly(conn):
    _, item_id = make_item(conn)
    with pytest.raises(LifecycleError, match="Lend"):
        set_lifecycle_status(conn, item_id, "loaned")
    assert get_box_item(conn, item_id)["lifecycle_status"] == "in_home"


def test_unknown_status_is_refused(conn):
    _, item_id = make_item(conn)
    with pytest.raises(LifecycleError, match="Unknown status"):
        set_lifecycle_status(conn, item_id, "on_the_moon")


def test_out_of_house_count(conn):
    _, a = make_item(conn, "A")
    _, b = make_item(conn, "B")
    _, c = make_item(conn, "C")
    set_lifecycle_status(conn, a, "in_repair")
    set_lifecycle_status(conn, b, "donated")  # gone, not "out of house"
    open_loan(conn, c, "Dave")
    conn.commit()
    assert count_items_out_of_house(conn) == 2


# ---------------------------------------------------------------------------
# Loans
# ---------------------------------------------------------------------------

def test_loan_open_return_keeps_history(conn):
    _, item_id = make_item(conn)
    loan_id = open_loan(conn, item_id, "Dave", "555-0100", due_at="2099-01-01")
    conn.commit()
    assert get_box_item(conn, item_id)["lifecycle_status"] == "loaned"
    assert len(history(conn, "box_item", item_id, "loaned")) == 1

    return_loan(conn, loan_id, "2026-12-01")
    conn.commit()
    assert get_box_item(conn, item_id)["lifecycle_status"] == "in_home"
    loans = list_loans_for_item(conn, item_id)
    assert len(loans) == 1
    assert loans[0]["borrower_name"] == "Dave"
    assert loans[0]["returned_at"] == "2026-12-01"
    assert len(history(conn, "box_item", item_id, "returned")) == 1
    assert len(history(conn, "loan", loan_id, "returned")) == 1


def test_second_open_loan_is_refused(conn):
    _, item_id = make_item(conn)
    open_loan(conn, item_id, "Dave")
    with pytest.raises(LifecycleError, match="already lent"):
        open_loan(conn, item_id, "Erin")


def test_returning_a_closed_loan_is_refused(conn):
    _, item_id = make_item(conn)
    loan_id = open_loan(conn, item_id, "Dave")
    return_loan(conn, loan_id)
    with pytest.raises(LifecycleError, match="already closed"):
        return_loan(conn, loan_id)


def test_loan_needs_borrower_and_refuses_gone_items(conn):
    _, item_id = make_item(conn)
    with pytest.raises(LifecycleError, match="Borrower name"):
        open_loan(conn, item_id, "  ")
    set_lifecycle_status(conn, item_id, "sold")
    with pytest.raises(LifecycleError, match="can't be lent"):
        open_loan(conn, item_id, "Dave")


def test_status_change_closes_open_loan(conn):
    _, item_id = make_item(conn)
    loan_id = open_loan(conn, item_id, "Dave")
    set_lifecycle_status(conn, item_id, "in_repair", "Dave dropped it")
    conn.commit()
    loan = conn.execute("SELECT * FROM loans WHERE id = ?", (loan_id,)).fetchone()
    assert loan["returned_at"]
    assert "In repair" in loan["notes"]
    assert get_box_item(conn, item_id)["lifecycle_status"] == "in_repair"


def test_overdue_flag(conn):
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    _, late = make_item(conn, "Late")
    _, ontime = make_item(conn, "On time")
    _, nodue = make_item(conn, "No due date")
    open_loan(conn, late, "A", due_at=yesterday)
    open_loan(conn, ontime, "B", due_at=tomorrow)
    open_loan(conn, nodue, "C")
    conn.commit()
    flags = {loan["item_name"]: loan["overdue"] for loan in list_open_loans(conn)}
    assert flags == {"Late": True, "On time": False, "No due date": False}


# ---------------------------------------------------------------------------
# Verify mode
# ---------------------------------------------------------------------------

def test_verify_sets_dates_and_marks_missing(conn):
    box_id, found = make_item(conn, "Found")
    absent = add_item_to_box(conn, box_id, "Absent")
    lent = add_item_to_box(conn, box_id, "Lent")
    open_loan(conn, lent, "Dave")
    conn.commit()

    result = verify_container(conn, box_id, [found], mark_missing=True)
    conn.commit()
    today = date.today().isoformat()
    assert result == {"verified": 1, "marked_missing": 1}
    assert get_box_item(conn, found)["last_verified_at"] == today
    assert get_box_item(conn, absent)["lifecycle_status"] == "missing"
    assert get_box_item(conn, lent)["lifecycle_status"] == "loaned"  # left alone
    box = conn.execute("SELECT last_verified_at FROM boxes WHERE id = ?", (box_id,)).fetchone()
    assert box["last_verified_at"] == today
    assert len(history(conn, "container", box_id, "verified")) == 1


def test_verify_without_mark_missing_changes_no_status(conn):
    box_id, a = make_item(conn, "A")
    b = add_item_to_box(conn, box_id, "B")
    conn.commit()
    result = verify_container(conn, box_id, [a], mark_missing=False)
    assert result == {"verified": 1, "marked_missing": 0}
    assert get_box_item(conn, b)["lifecycle_status"] == "in_home"


def test_verify_finds_a_missing_item(conn):
    box_id, item_id = make_item(conn)
    set_lifecycle_status(conn, item_id, "missing")
    verify_container(conn, box_id, [item_id])
    assert get_box_item(conn, item_id)["lifecycle_status"] == "in_home"


# ---------------------------------------------------------------------------
# AI certainty (box_items.status) is never touched by WS-1
# ---------------------------------------------------------------------------

def test_ai_certainty_status_unchanged_by_every_ws1_action(conn):
    box_id, item_id = make_item(conn, status="likely")
    for status in ("in_repair", "missing", "in_home"):
        set_lifecycle_status(conn, item_id, status)
    loan_id = open_loan(conn, item_id, "Dave")
    return_loan(conn, loan_id)
    verify_container(conn, box_id, [item_id])
    verify_container(conn, box_id, [], mark_missing=True)
    conn.commit()
    assert get_box_item(conn, item_id)["status"] == "likely"


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------

def test_api_status_loan_return_and_verify(conn):
    box_id, item_id = make_item(conn)
    client = TestClient(app)

    r = client.patch(f"/api/box-items/{item_id}/lifecycle", json={"lifecycle_status": "loaned"})
    assert r.status_code == 400

    r = client.patch(f"/api/box-items/{item_id}/lifecycle", json={"lifecycle_status": "in_vehicle", "status_note": "Truck"})
    assert r.status_code == 200
    assert r.json()["lifecycle_label"] == "In vehicle"

    r = client.post(f"/api/box-items/{item_id}/loans", json={"borrower_name": "Dave", "due_at": "2099-01-01"})
    assert r.status_code == 200
    loan_id = r.json()["loan_id"]
    assert r.json()["item"]["open_loan"]["borrower_name"] == "Dave"

    r = client.post(f"/api/box-items/{item_id}/loans", json={"borrower_name": "Erin"})
    assert r.status_code == 400

    assert [loan["id"] for loan in client.get("/api/loans").json()["loans"]] == [loan_id]

    r = client.post(f"/api/loans/{loan_id}/return")
    assert r.status_code == 200
    assert r.json()["item"]["lifecycle_status"] == "in_home"
    assert client.get("/api/loans").json()["loans"] == []
    assert len(client.get(f"/api/box-items/{item_id}/loans").json()["loans"]) == 1

    r = client.post(f"/api/boxes/{box_id}/verify", json={"present_item_ids": [item_id]})
    assert r.json() == {"verified": 1, "marked_missing": 0}
    assert client.post("/api/boxes/99999/verify", json={}).status_code == 404


def test_search_lifecycle_filter(conn):
    _, keep = make_item(conn, "Kept lamp")
    _, sold = make_item(conn, "Sold lamp")
    set_lifecycle_status(conn, sold, "sold")
    conn.commit()
    client = TestClient(app)
    names = lambda params: {r["item_name"] for r in client.get("/api/search", params=params).json()["results"]}
    assert names({"q": "lamp", "lifecycle": "gone"}) == {"Sold lamp"}
    assert names({"q": "lamp", "lifecycle": "in_home"}) == {"Kept lamp"}
    assert names({"q": "lamp"}) == {"Kept lamp", "Sold lamp"}


# ---------------------------------------------------------------------------
# QW-1 / WS-1: CSV export
# ---------------------------------------------------------------------------

ORIGINAL_CSV_COLUMNS = ["item", "quantity", "status", "confidence", "box", "room", "north_ft", "east_ft", "elevation_ft", "tags", "notes"]


def test_csv_keeps_original_columns_and_appends_new_ones(conn):
    parent = create_box(conn, "Shelf-1", "garage", 1, 1, 1)
    box_id, item_id = make_item(conn, "Saw", box_name="Bin-A", parent_box_id=parent)
    add_cost_estimate(conn, item_id, 40.0, 0.9, "Src", "https://example.com/saw")
    open_loan(conn, item_id, "Dave", due_at="2099-01-01")
    conn.commit()

    text = TestClient(app).get("/export.csv").text
    reader = list(csv.DictReader(io.StringIO(text)))
    header = next(csv.reader(io.StringIO(text)))
    assert header[:11] == ORIGINAL_CSV_COLUMNS
    for column in ("category", "container_path", "estimated_cost_usd", "estimate_date", "lifecycle_status", "loaned_to", "loan_due"):
        assert column in header
    row = next(r for r in reader if r["item"] == "Saw")
    assert row["container_path"] == "Shelf-1 > Bin-A"
    assert float(row["estimated_cost_usd"]) == 40.0
    assert row["lifecycle_status"] == "loaned"
    assert row["loaned_to"] == "Dave"
    assert row["loan_due"] == "2099-01-01"


# ---------------------------------------------------------------------------
# QW-2: value totals
# ---------------------------------------------------------------------------

def test_value_totals_nested_latest_estimate_and_gone_excluded(conn):
    parent = create_box(conn, "Shelf-1", "garage", 1, 1, 1)
    child = create_box(conn, "Bin-A", "garage", 1, 1, 1, parent_box_id=parent)
    drill = add_item_to_box(conn, parent, "Drill", quantity=2)
    saw = add_item_to_box(conn, child, "Saw")
    add_item_to_box(conn, child, "Unpriced thing")
    sold = add_item_to_box(conn, child, "Sold thing")
    suggestion = add_item_to_box(conn, child, "Unconfirmed", status="likely")
    add_cost_estimate(conn, drill, 10.0, 0.9, "old", "https://example.com/1")
    conn.execute("UPDATE cost_estimates SET created_at = '2020-01-01 00:00:00' WHERE box_item_id = ?", (drill,))
    add_cost_estimate(conn, drill, 15.0, 0.9, "new", "https://example.com/2")  # latest wins
    add_cost_estimate(conn, saw, 30.0, 0.9, "s", "https://example.com/3")
    add_cost_estimate(conn, sold, 100.0, 0.9, "x", "https://example.com/4")
    add_cost_estimate(conn, suggestion, 100.0, 0.9, "y", "https://example.com/5")
    set_lifecycle_status(conn, sold, "sold")
    conn.commit()

    assert container_value_totals(conn, parent) == {"total": 60.0, "estimated": 2, "unestimated": 1}
    assert container_value_totals(conn, child) == {"total": 30.0, "estimated": 1, "unestimated": 1}
    assert household_value_totals(conn) == {"total": 60.0, "estimated": 2, "unestimated": 1}


# ---------------------------------------------------------------------------
# QW-5: failed lookups count toward the monthly limit
# ---------------------------------------------------------------------------

def test_failed_lookup_is_counted_toward_monthly_limit(conn, monkeypatch):
    monkeypatch.setenv("COST_LOOKUP_PROVIDER", "tavily")
    monkeypatch.setenv("COST_LOOKUP_API_KEY", "test-key")
    monkeypatch.setenv("COST_LOOKUP_MONTHLY_LIMIT", "1")
    failing = MagicMock(side_effect=cost_lookup.requests.RequestException("network down"))
    monkeypatch.setattr(cost_lookup.requests, "post", failing)

    with pytest.raises(CostLookupError):
        estimate_replacement_cost(conn, "Widget", "Cables & Electronics")
    assert count_cost_lookup_attempts_this_month(conn) == 1
    calls_after_first = failing.call_count

    with pytest.raises(CostLookupError, match="Monthly cost-lookup limit reached"):
        estimate_replacement_cost(conn, "Widget", "Cables & Electronics")
    assert failing.call_count == calls_after_first  # second attempt made no network call


def test_disabled_provider_records_no_attempt(conn, monkeypatch):
    monkeypatch.setenv("COST_LOOKUP_PROVIDER", "disabled")
    with pytest.raises(CostLookupError):
        estimate_replacement_cost(conn, "Widget", "Cables & Electronics")
    assert count_cost_lookup_attempts_this_month(conn) == 0
