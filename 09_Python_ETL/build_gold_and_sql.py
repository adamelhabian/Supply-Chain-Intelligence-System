import json 
from pathlib import Path 
import pandas as pd 
 
SILVER = Path("04_Silver_Clean_Data") 
GOLD = Path("05_Gold_Analytics_Data") 
SCHEMA = Path("07_Database_Schema") 
GOLD.mkdir(parents=True, exist_ok=True) 
SCHEMA.mkdir(parents=True, exist_ok=True) 
 
sql_text = "CREATE TABLE IF NOT EXISTS dim_location (location_key SERIAL PRIMARY KEY, portid VARCHAR(50), portname VARCHAR(150), fullname VARCHAR(150), lat DOUBLE PRECISION, lon DOUBLE PRECISION, is_suez_canal BOOLEAN);\nCREATE TABLE IF NOT EXISTS fact_chokepoint_snapshot (location_key INT REFERENCES dim_location(location_key), vessel_count_total DOUBLE PRECISION, vessel_count_container DOUBLE PRECISION, vessel_count_tanker DOUBLE PRECISION, vessel_count_dry_bulk DOUBLE PRECISION, industry_top1 VARCHAR(150), source_name VARCHAR(100));\nCREATE TABLE IF NOT EXISTS fact_macro_indicators (country_code VARCHAR(10), indicator_code VARCHAR(50), indicator_name VARCHAR(200), year INT, value_num DOUBLE PRECISION, is_2026_partial BOOLEAN, source_name VARCHAR(100));\n" 
(SCHEMA / "schema_suez_intelligence.sql").write_text(sql_text, encoding="utf-8") 
 
df_pw = pd.read_csv(SILVER / "silver_portwatch_chokepoints.csv") 
df_pw["is_suez"] = df_pw["fullname"].astype(str).str.lower().str.contains("suez") 
df_pw["container_share_pct"] = (pd.to_numeric(df_pw["vessel_count_container"], errors="coerce") / pd.to_numeric(df_pw["vessel_count_total"], errors="coerce").replace(0, pd.NA)) * 100 
df_pw["tanker_share_pct"] = (pd.to_numeric(df_pw["vessel_count_tanker"], errors="coerce") / pd.to_numeric(df_pw["vessel_count_total"], errors="coerce").replace(0, pd.NA)) * 100 
df_pw.to_csv(GOLD / "gold_portwatch_chokepoints.csv", index=False, encoding="utf-8-sig") 
 
df_wb = pd.read_csv(SILVER / "silver_worldbank_macro.csv") 
df_wb_clean = df_wb.dropna(subset=["value_num"]).sort_values(["country_code", "indicator_code", "year"]) 
df_wb_clean.to_csv(GOLD / "gold_macro_egypt_world_non_null.csv", index=False, encoding="utf-8-sig") 
 
print("Gold & SQL built! Gold macro non-null rows:", len(df_wb_clean)) 
