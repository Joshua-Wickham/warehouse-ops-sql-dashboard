# Warehouse Operations SQL Dashboard

A SQL-driven KPI dashboard for a warehouse that ships about **$1M of product per day**. It answers the questions operations usually answers by exporting ERP data into Excel every week: *Are we shipping on time? How long does material sit on the dock? Can we trust our inventory counts? Which suppliers cause the most QC holds?*

Seven SQL views do the work. A Python script runs them and publishes a self-contained HTML report that can be emailed or opened offline, so nobody rebuilds the report by hand.

![Dashboard screenshot](warehouse-ops-sql-dashboard/docs/dashboard_screenshot.png)

> **All data is synthetic.** `warehouse-ops-sql-dashboard/src/generate_data.py` creates a realistic 18-week dataset (about 4,000 orders, 1,100 receipts and 2,250 cycle counts). No employer or customer data is used.

## What it measures

| KPI | SQL view | Technique |
|---|---|---|
| Shipped sales per day + 7-day rolling average | `v_daily_shipped_sales` | CTE + window function (`AVG() OVER`) |
| On-time shipping % by week | `v_on_time_shipping_weekly` | conditional aggregation |
| Dock-to-stock days (arrival to ERP posting) | `v_dock_to_stock` | date math with `julianday` |
| Receiving QC pass %, holds, rejects and short lines by supplier | `v_receiving_qc` | multi-table joins |
| Inventory record accuracy (count within ±2% of system) | `v_inventory_accuracy` | tolerance logic + dollar variance |
| Top 10 inventory discrepancies by value | `v_top_discrepancies` | `RANK() OVER` |
| Open backlog (unshipped orders and value) | `v_open_backlog` | null handling |

## Run it

```bash
cd warehouse-ops-sql-dashboard
pip install -r requirements.txt
python src/generate_data.py          # builds data/warehouse.db
python src/build_dashboard.py        # writes docs/dashboard.html + chart PNGs
pytest                               # checks every KPI against hand-calculated answers
```

To point it at real data, load ERP extracts into the tables in `warehouse-ops-sql-dashboard/sql/schema.sql`. The views and the dashboard work unchanged.

## Project layout

```
sql/schema.sql          data model: customers, items, shipments, receipts, inventory counts
sql/kpis.sql            the seven KPI views
src/generate_data.py    synthetic data generator (seeded, repeatable)
src/build_dashboard.py  runs the views, draws the charts, writes the HTML report
tests/test_kpis.py      unit tests on a small hand-built dataset
docs/                   generated dashboard and screenshots
```

## Why I built it

Day to day I support ERP shipping and receiving transactions in a warehouse. A lot of reporting time goes into pulling the same numbers into spreadsheets every week. This project shows the alternative: define each metric once in SQL, test it, and generate the report automatically.

**Skills:** SQL (CTEs, window functions, joins, conditional aggregation), data modeling, Python (pandas, matplotlib), automated testing, supply chain KPIs.

**All project files are in the [`warehouse-ops-sql-dashboard`](warehouse-ops-sql-dashboard) folder.**
