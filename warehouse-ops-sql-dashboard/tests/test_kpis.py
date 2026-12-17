"""Checks that the KPI views return correct numbers on a small hand-built dataset."""

import sqlite3
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def con():
    c = sqlite3.connect(":memory:")
    c.executescript((ROOT / "sql" / "schema.sql").read_text())
    c.executescript("""
        INSERT INTO customers VALUES (1, 'Test Co', 'Northeast');
        INSERT INTO suppliers VALUES (1, 'Supplier A');
        INSERT INTO items VALUES (1, 'MAT-1', 'Powder', 'KG', 100.0, 60.0);
        -- two shipments on the same day: one on time, one late
        INSERT INTO shipments VALUES (1, 1, '2026-09-01', '2026-09-03', '2026-09-03', 'XPO');
        INSERT INTO shipments VALUES (2, 1, '2026-09-01', '2026-09-02', '2026-09-03', 'XPO');
        INSERT INTO shipments VALUES (3, 1, '2026-09-01', '2026-09-04', NULL, 'XPO');
        INSERT INTO shipment_lines VALUES (1, 1, 1, 10, 100.0);
        INSERT INTO shipment_lines VALUES (2, 2, 1, 5, 100.0);
        INSERT INTO shipment_lines VALUES (3, 3, 1, 2, 100.0);
        INSERT INTO receipts VALUES (1, 1, 'PO-1', '2026-09-01', '2026-09-03');
        INSERT INTO receipt_lines VALUES (1, 1, 1, 10, 8, 'HOLD');
        INSERT INTO inventory_counts VALUES (1, 1, 'A-01-1', '2026-09-02', 100, 100);
        INSERT INTO inventory_counts VALUES (2, 1, 'A-01-2', '2026-09-02', 100, 90);
    """)
    c.executescript((ROOT / "sql" / "kpis.sql").read_text())
    return c


def test_daily_sales(con):
    day, sales, shipments, _ = con.execute("SELECT * FROM v_daily_shipped_sales").fetchone()
    assert (day, sales, shipments) == ("2026-09-03", 1500.0, 2)


def test_on_time_pct(con):
    _, shipments, on_time, pct = con.execute("SELECT * FROM v_on_time_shipping_weekly").fetchone()
    assert (shipments, on_time, pct) == (2, 1, 50.0)


def test_dock_to_stock(con):
    row = con.execute("SELECT avg_days_dock_to_stock FROM v_dock_to_stock").fetchone()
    assert row[0] == 2.0


def test_receiving_qc(con):
    row = con.execute("SELECT qc_pass_pct, qc_holds, short_lines FROM v_receiving_qc").fetchone()
    assert row == (0.0, 1, 1)


def test_inventory_accuracy(con):
    acc, value = con.execute("SELECT accuracy_pct, abs_variance_value FROM v_inventory_accuracy").fetchone()
    assert acc == 50.0 and value == 600.0


def test_open_backlog(con):
    rows = con.execute("SELECT shipment_id, open_value FROM v_open_backlog").fetchall()
    assert rows == [(3, 200.0)]
