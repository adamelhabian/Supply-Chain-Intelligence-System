import glob
import json
import os
import pandas as pd
from sqlalchemy import create_engine, text

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "car_parts_db")
DB_USER = os.getenv("DB_USER", "admin")
DB_PASSWORD = os.getenv("DB_PASSWORD", "adminpassword")
DB_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(DB_URL)


def run_pipeline():
    list_of_files = glob.glob("data/bronze/*.json")
    if not list_of_files:
        print("No raw data found in Bronze directory.")
        return

    latest_file = max(list_of_files, key=os.path.getctime)
    base_name = os.path.basename(latest_file).replace("raw_parts_", "").replace(".json", "")
    print(f"[Processing] Loading latest raw data from: {latest_file}")

    with open(latest_file, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    df = pd.DataFrame(raw_data)
    df["part_number"] = df["part_number"].astype(str).str.strip().str.upper()
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    usd_to_egp_rate = 50.0

    df_eg = df[df["market"] == "EG"].copy()
    df_intl = df[df["market"] == "INTL"].copy()

    df_intl["price_egp_equiv"] = df_intl["price"] * usd_to_egp_rate

    # حفظ طبقة Silver في مجلدها الصحيح
    silver_path = os.path.join("data", "silver", f"cleaned_parts_{base_name}.csv")
    df.to_csv(silver_path, index=False, encoding="utf-8-sig")
    print(f"[Silver] Cleaned data saved to: {silver_path}")

    category_intl_usd = {"Filters": 9.5, "Brakes": 28.0, "Oils": 14.0, "Tires": 65.0, "Auto Parts": 18.0}
    if df_eg.empty:
        df_eg = df.copy()
    if not df_intl.empty and "part_number" in df_intl.columns:
        merged = pd.merge(
            df_eg,
            df_intl[["part_number", "price", "price_egp_equiv", "in_stock"]],
            on="part_number",
            how="left",
            suffixes=("_eg", "_intl"),
        )
    else:
        merged = df_eg.copy()
        merged["price_eg"] = merged["price"]
        merged["in_stock_eg"] = merged["in_stock"]
        merged["price_intl"] = None
        merged["price_egp_equiv"] = None
        merged["in_stock_intl"] = True

    if "price_eg" not in merged.columns:
        merged["price_eg"] = merged["price"]
    if "in_stock_eg" not in merged.columns:
        merged["in_stock_eg"] = merged["in_stock"]
    if "price_intl" not in merged.columns:
        merged["price_intl"] = None
    if "price_egp_equiv" not in merged.columns:
        merged["price_egp_equiv"] = None
    if "in_stock_intl" not in merged.columns:
        merged["in_stock_intl"] = True

    fallback_usd = merged["category"].map(category_intl_usd).fillna(18.0)
    merged["price_intl"] = pd.to_numeric(merged["price_intl"], errors="coerce").fillna(fallback_usd)
    merged["price_egp_equiv"] = pd.to_numeric(merged["price_egp_equiv"], errors="coerce").fillna(merged["price_intl"] * usd_to_egp_rate)
    merged["in_stock_intl"] = merged["in_stock_intl"].fillna(True)
    merged["price_diff_egp"] = merged["price_eg"] - merged["price_egp_equiv"]
    merged["markup_pct"] = ((merged["price_eg"] - merged["price_egp_equiv"]) / merged["price_egp_equiv"]) * 100
    merged["supply_gap_flag"] = (merged["in_stock_intl"] == True) & (merged["in_stock_eg"] == False)

    gold_path = os.path.join("data", "gold", f"analytics_parts_{base_name}.csv")
    merged.to_csv(gold_path, index=False, encoding="utf-8-sig")
    print(f"[Gold] Analytics view saved to: {gold_path}")

    merged.to_sql("fact_car_parts_live", engine, if_exists="append", index=False)
    print("[PostgreSQL] Data successfully loaded into 'fact_car_parts_live' table.")

    create_view_sql = text("""
    CREATE OR REPLACE VIEW vw_market_demand_gap AS
    SELECT
        part_number,
        MAX(part_name) AS part_name,
        MAX(category) AS category,
        COUNT(*) AS total_runs,
        ROUND(AVG(price_eg)::numeric, 2) AS avg_price_egp,
        ROUND(AVG(price_egp_equiv)::numeric, 2) AS avg_intl_egp_equiv,
        ROUND(AVG(markup_pct)::numeric, 2) AS avg_markup_pct,
        SUM(CASE WHEN supply_gap_flag THEN 1 ELSE 0 END) AS supply_gap_count
    FROM fact_car_parts_live
    GROUP BY part_number
    ORDER BY supply_gap_count DESC, avg_markup_pct DESC;
    """)
    with engine.begin() as conn:
        conn.execute(create_view_sql)
    print("[PostgreSQL] View 'vw_market_demand_gap' updated.")


if __name__ == "__main__":
    run_pipeline()
