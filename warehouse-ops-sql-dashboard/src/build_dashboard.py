"""Build the operations dashboard from the SQL KPI views.

Runs every KPI view in sql/kpis.sql, renders the charts, and writes a single
self-contained HTML report (charts embedded) that can be emailed or opened
offline. This replaces the weekly routine of exporting ERP data into Excel,
pivoting it and pasting charts into a report by hand.

Usage:
    python src/build_dashboard.py --db data/warehouse.db --out docs/dashboard.html
"""

from __future__ import annotations

import argparse
import base64
import io
import sqlite3
from datetime import datetime
from html import escape
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

BLUE, ORANGE = "#257de0", "#f47230"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def q(con: sqlite3.Connection, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, con)


def style(ax, title: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=10, fontweight="bold")
    ax.set_ylabel(ylabel, color=INK2, fontsize=9)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_to_png(fig, save_as: Path | None = None) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    if save_as:
        save_as.write_bytes(buf.getvalue())
    return base64.b64encode(buf.getvalue()).decode()


def chart_sales(df: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 3.2))
    x = pd.to_datetime(df["day"])
    ax.plot(x, df["shipped_sales"] / 1e6, color=BLUE, linewidth=1.2, alpha=0.45, label="Daily")
    ax.plot(x, df["rolling_7d_avg"] / 1e6, color=BLUE, linewidth=2, label="7-day average")
    ax.annotate("7-day average", (x.iloc[-1], df["rolling_7d_avg"].iloc[-1] / 1e6),
                xytext=(6, 0), textcoords="offset points", va="center", fontsize=8, color=INK)
    style(ax, "Shipped sales per day", "$ millions")
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    return fig_to_png(fig, out)


def thin_ticks(ax, labels) -> None:
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels([l if i % 3 == 0 else "" for i, l in enumerate(labels)])


def chart_line(df, xcol, ycol, title, ylabel, out, target=None, ylim=None) -> str:
    fig, ax = plt.subplots(figsize=(4.6, 2.8))
    ax.plot(range(len(df)), df[ycol], color=BLUE, linewidth=2, marker="o", markersize=4)
    if target is not None:
        ax.axhline(target, color=INK2, linewidth=1, linestyle="--")
        ax.text(len(df) - 1, target, f" target {target}", va="bottom", ha="right", fontsize=8, color=INK2)
    style(ax, title, ylabel)
    if ylim:
        ax.set_ylim(*ylim)
    thin_ticks(ax, list(df[xcol].str[-3:]))
    return fig_to_png(fig, out)


def chart_bar(df, xcol, ycol, title, ylabel, out) -> str:
    fig, ax = plt.subplots(figsize=(4.6, 2.8))
    ax.bar(range(len(df)), df[ycol], color=BLUE, width=0.6)
    style(ax, title, ylabel)
    thin_ticks(ax, list(df[xcol].str[-3:]))
    return fig_to_png(fig, out)


def table_html(df: pd.DataFrame, money_cols=(), pct_cols=()) -> str:
    head = "".join(f"<th>{escape(c.replace('_', ' '))}</th>" for c in df.columns)
    rows = []
    for _, r in df.iterrows():
        cells = []
        for c in df.columns:
            v = r[c]
            if c in money_cols:
                v = f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"
            elif c in pct_cols:
                v = f"{v:.1f}%"
            elif isinstance(v, float):
                v = f"{v:,.2f}"
            cells.append(f"<td>{escape(str(v))}</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def build(db: Path, out_html: Path) -> dict:
    con = sqlite3.connect(db)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    img = out_html.parent

    # skip the first two weeks: orders placed before the data window would ship then
    sales = q(con, "SELECT * FROM v_daily_shipped_sales "
                   "WHERE day >= (SELECT date(MIN(day), '+14 day') FROM v_daily_shipped_sales) ORDER BY day")
    ontime = q(con, "SELECT * FROM v_on_time_shipping_weekly ORDER BY week").iloc[1:].reset_index(drop=True)
    d2s = q(con, "SELECT * FROM v_dock_to_stock ORDER BY week")
    acc = q(con, "SELECT * FROM v_inventory_accuracy ORDER BY week")
    qc = q(con, "SELECT * FROM v_receiving_qc ORDER BY qc_pass_pct")
    disc = q(con, "SELECT count_date, item_number, locator, system_qty, counted_qty, variance_value "
                  "FROM v_top_discrepancies ORDER BY rnk")
    backlog = q(con, "SELECT COUNT(*) AS orders, COALESCE(SUM(open_value),0) AS value FROM v_open_backlog")

    kpis = {
        "Avg shipped sales / day": f"${sales['shipped_sales'].mean() / 1e6:,.2f}M",
        "On-time shipping (last 4 wks)":
            f"{100 * ontime.tail(4)['on_time'].sum() / ontime.tail(4)['shipments'].sum():.1f}%",
        "Avg dock-to-stock": f"{(d2s['avg_days_dock_to_stock'] * d2s['receipts']).sum() / d2s['receipts'].sum():.2f} days",
        "Inventory accuracy (last 4 wks)":
            f"{acc.tail(4)['accuracy_pct'].mean():.1f}%",
        "Open backlog": f"{int(backlog['orders'][0])} orders / ${backlog['value'][0] / 1e6:,.1f}M",
    }

    charts = [
        chart_sales(sales, img / "chart_sales.png"),
        chart_line(ontime, "week", "on_time_pct", "On-time shipping by week", "% shipped by promise date",
                   img / "chart_on_time.png", target=90, ylim=(50, 100)),
        chart_bar(d2s, "week", "avg_days_dock_to_stock", "Dock-to-stock time by week", "avg days",
                  img / "chart_dock_to_stock.png"),
        chart_line(acc, "week", "accuracy_pct", "Inventory record accuracy by week", "% counts within 2%",
                   img / "chart_inventory_accuracy.png", target=95, ylim=(80, 100)),
    ]

    tiles = "".join(f"<div class='tile'><div class='lbl'>{escape(k)}</div><div class='val'>{escape(v)}</div></div>"
                    for k, v in kpis.items())
    imgs = "".join(f"<img src='data:image/png;base64,{c}' alt='chart'>" for c in charts)
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Warehouse Operations Dashboard</title>
<style>
 body {{ font-family: -apple-system, Segoe UI, Roboto, Arial, sans-serif; color:{INK}; margin:0; background:#f6f7f9; }}
 header {{ background:#1f3a6e; color:#fff; padding:20px 32px; }}
 header h1 {{ margin:0; font-size:22px; }} header p {{ margin:4px 0 0; opacity:.8; font-size:13px; }}
 main {{ padding:24px 32px; max-width:1200px; margin:auto; }}
 .tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; }}
 .tile {{ background:#fff; border-radius:8px; padding:14px 16px; box-shadow:0 1px 2px rgba(0,0,0,.06); }}
 .lbl {{ font-size:12px; color:{INK2}; }} .val {{ font-size:22px; font-weight:700; margin-top:4px; }}
 .charts {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(340px,1fr)); gap:16px; margin-top:20px; }}
 .charts img {{ width:100%; background:#fff; border-radius:8px; padding:8px; box-sizing:border-box; }}
 .charts img:first-child {{ grid-column:1/-1; }}
 h2 {{ font-size:16px; margin:28px 0 8px; }}
 table {{ border-collapse:collapse; width:100%; background:#fff; font-size:13px; border-radius:8px; overflow:hidden; }}
 th, td {{ padding:8px 10px; text-align:right; border-bottom:1px solid #eee; }}
 th:first-child, td:first-child, th:nth-child(2), td:nth-child(2) {{ text-align:left; }}
 th {{ background:#eef1f6; font-weight:600; text-transform:capitalize; }}
 footer {{ color:{INK2}; font-size:12px; padding:0 32px 24px; max-width:1200px; margin:auto; }}
</style></head><body>
<header><h1>Warehouse Operations Dashboard</h1>
<p>Shipping, receiving and inventory KPIs &middot; generated {datetime.now():%Y-%m-%d %H:%M} from SQL views</p></header>
<main>
<div class="tiles">{tiles}</div>
<div class="charts">{imgs}</div>
<h2>Receiving quality by supplier</h2>
{table_html(qc, pct_cols=("qc_pass_pct",))}
<h2>Top 10 inventory discrepancies by value</h2>
{table_html(disc, money_cols=("variance_value",))}
</main>
<footer>All data is synthetic, generated by src/generate_data.py. No real company data.</footer>
</body></html>"""
    out_html.write_text(html, encoding="utf-8")
    con.close()
    print(f"Wrote {out_html}")
    return kpis


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", default=str(ROOT / "data" / "warehouse.db"))
    p.add_argument("--out", default=str(ROOT / "docs" / "dashboard.html"))
    a = p.parse_args()
    for k, v in build(Path(a.db), Path(a.out)).items():
        print(f"  {k}: {v}")
