-- KPI views that feed the dashboard.
-- Each view answers one question operations used to answer by hand in Excel.

DROP VIEW IF EXISTS v_daily_shipped_sales;
DROP VIEW IF EXISTS v_on_time_shipping_weekly;
DROP VIEW IF EXISTS v_dock_to_stock;
DROP VIEW IF EXISTS v_receiving_qc;
DROP VIEW IF EXISTS v_inventory_accuracy;
DROP VIEW IF EXISTS v_top_discrepancies;
DROP VIEW IF EXISTS v_open_backlog;

-- 1. Shipped sales by day, with a 7-day rolling average (window function).
CREATE VIEW v_daily_shipped_sales AS
WITH daily AS (
    SELECT s.ship_date                     AS day,
           ROUND(SUM(l.qty * l.unit_price), 2) AS shipped_sales,
           COUNT(DISTINCT s.shipment_id)    AS shipments
    FROM shipments s
    JOIN shipment_lines l ON l.shipment_id = s.shipment_id
    WHERE s.ship_date IS NOT NULL
    GROUP BY s.ship_date
)
SELECT day,
       shipped_sales,
       shipments,
       ROUND(AVG(shipped_sales) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2)
           AS rolling_7d_avg
FROM daily;

-- 2. On-time shipping % by week (shipped on or before the promise date).
CREATE VIEW v_on_time_shipping_weekly AS
SELECT strftime('%Y-W%W', ship_date)                                    AS week,
       COUNT(*)                                                          AS shipments,
       SUM(CASE WHEN ship_date <= promise_date THEN 1 ELSE 0 END)        AS on_time,
       ROUND(100.0 * SUM(CASE WHEN ship_date <= promise_date THEN 1 ELSE 0 END) / COUNT(*), 1)
                                                                         AS on_time_pct
FROM shipments
WHERE ship_date IS NOT NULL
GROUP BY week;

-- 3. Dock-to-stock: days between a truck arriving and the receipt being posted.
CREATE VIEW v_dock_to_stock AS
SELECT strftime('%Y-W%W', arrival_date)                                  AS week,
       COUNT(*)                                                          AS receipts,
       ROUND(AVG(julianday(received_date) - julianday(arrival_date)), 2) AS avg_days_dock_to_stock,
       SUM(CASE WHEN julianday(received_date) - julianday(arrival_date) > 2 THEN 1 ELSE 0 END)
                                                                         AS receipts_over_2_days
FROM receipts
WHERE received_date IS NOT NULL
GROUP BY week;

-- 4. Receiving quality: QC outcome and short-shipments by supplier.
CREATE VIEW v_receiving_qc AS
SELECT sp.supplier_name,
       COUNT(*)                                                         AS lines_received,
       ROUND(100.0 * SUM(CASE WHEN rl.qc_status = 'PASS' THEN 1 ELSE 0 END) / COUNT(*), 1)
                                                                        AS qc_pass_pct,
       SUM(CASE WHEN rl.qc_status = 'HOLD'   THEN 1 ELSE 0 END)         AS qc_holds,
       SUM(CASE WHEN rl.qc_status = 'REJECT' THEN 1 ELSE 0 END)         AS qc_rejects,
       SUM(CASE WHEN rl.qty_received < rl.qty_ordered THEN 1 ELSE 0 END) AS short_lines
FROM receipt_lines rl
JOIN receipts r   ON r.receipt_id  = rl.receipt_id
JOIN suppliers sp ON sp.supplier_id = r.supplier_id
GROUP BY sp.supplier_name;

-- 5. Inventory record accuracy by week (count within +/-2% of the system quantity).
CREATE VIEW v_inventory_accuracy AS
SELECT strftime('%Y-W%W', count_date)                                   AS week,
       COUNT(*)                                                          AS counts,
       ROUND(100.0 * SUM(CASE WHEN ABS(counted_qty - system_qty) <= 0.02 * system_qty THEN 1 ELSE 0 END)
             / COUNT(*), 1)                                              AS accuracy_pct,
       ROUND(SUM(ABS(counted_qty - system_qty) * i.unit_cost), 2)        AS abs_variance_value
FROM inventory_counts c
JOIN items i ON i.item_id = c.item_id
GROUP BY week;

-- 6. Largest inventory discrepancies by dollar value (ranked with a window function).
CREATE VIEW v_top_discrepancies AS
SELECT *
FROM (
    SELECT c.count_date,
           i.item_number,
           c.locator,
           c.system_qty,
           c.counted_qty,
           ROUND((c.counted_qty - c.system_qty) * i.unit_cost, 2) AS variance_value,
           RANK() OVER (ORDER BY ABS(c.counted_qty - c.system_qty) * i.unit_cost DESC) AS rnk
    FROM inventory_counts c
    JOIN items i ON i.item_id = c.item_id
    WHERE c.counted_qty <> c.system_qty
)
WHERE rnk <= 10;

-- 7. Open backlog: orders not shipped yet and how late they are.
CREATE VIEW v_open_backlog AS
SELECT s.shipment_id,
       cu.customer_name,
       s.promise_date,
       ROUND(SUM(l.qty * l.unit_price), 2) AS open_value
FROM shipments s
JOIN customers cu     ON cu.customer_id = s.customer_id
JOIN shipment_lines l ON l.shipment_id = s.shipment_id
WHERE s.ship_date IS NULL
GROUP BY s.shipment_id, cu.customer_name, s.promise_date;
