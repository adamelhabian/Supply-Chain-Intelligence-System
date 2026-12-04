import glob, json 
from pathlib import Path 
import pandas as pd 
 
BRONZE = Path("03_Bronze_Raw_Data") 
SILVER = Path("04_Silver_Clean_Data") 
QUAL = Path("10_Data_Quality") 
SILVER.mkdir(parents=True, exist_ok=True) 
QUAL.mkdir(parents=True, exist_ok=True) 
 
pw_files = sorted(BRONZE.glob("portwatch_chokepoints_raw_*.json")) 
wb_files = sorted(BRONZE.glob("worldbank_macro_raw_*.json")) 
 
pw_rows = [] 
if pw_files: 
    d = json.loads(pw_files[-1].read_text(encoding="utf-8")) 
    for f in d.get("features", []): 
        a = f.get("attributes", {}) 
        pw_rows.append({"portid": a.get("portid"), "fullname": a.get("fullname"), "lat": a.get("lat"), "lon": a.get("lon"), "vessel_count_total": a.get("vessel_count_total"), "vessel_count_container": a.get("vessel_count_container"), "vessel_count_tanker": a.get("vessel_count_tanker"), "vessel_count_dry_bulk": a.get("vessel_count_dry_bulk"), "industry_top1": a.get("industry_top1"), "source": "IMF_PortWatch"}) 
 
df_pw = pd.DataFrame(pw_rows).drop_duplicates() 
df_pw.to_csv(SILVER / "silver_portwatch_chokepoints.csv", index=False, encoding="utf-8-sig") 
 
wb_rows = [] 
if wb_files: 
    d = json.loads(wb_files[-1].read_text(encoding="utf-8")) 
    for r in d.get("data", []): 
        yr = str(r.get("year", "")).strip() 
        val = pd.to_numeric(r.get("value"), errors="coerce") 
        wb_rows.append({"country_code": r.get("country_code"), "indicator_code": r.get("indicator_code"), "indicator_name": r.get("indicator_name"), "year": int(yr) if yr.isdigit() else None, "value_num": val, "is_2026_partial": yr == "2026", "source": "World_Bank_WDI"}) 
 
df_wb = pd.DataFrame(wb_rows).drop_duplicates(subset=["country_code", "indicator_code", "year"]) 
df_wb.to_csv(SILVER / "silver_worldbank_macro.csv", index=False, encoding="utf-8-sig") 
 
summary = {"silver_portwatch_rows": int(len(df_pw)), "silver_worldbank_rows": int(len(df_wb)), "worldbank_missing_values": int(df_wb["value_num"].isna().sum()), "worldbank_2026_rows": int(df_wb["is_2026_partial"].sum())} 
(QUAL / "data_quality_silver_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8") 
print("Silver done:", summary) 


# --- FX_RESERVES_MERGE ---
fx_files = sorted(BRONZE.glob("egypt_fx_reserves_raw_*.json"))
if fx_files:
    d_fx = json.loads(fx_files[-1].read_text(encoding="utf-8"))
    fx_rows = [{"country_code": "EGY", "indicator_code": r.get("indicator_code"), "indicator_name": r.get("indicator_name"), "year": int(str(r.get("year", "")).strip()) if str(r.get("year", "")).strip().isdigit() else None, "value_num": pd.to_numeric(r.get("value"), errors="coerce"), "is_2026_partial": str(r.get("year", "")).strip() == "2026", "source": r.get("source", "WorldBank_CBE_FX")} for r in d_fx.get("data", [])]
    df_fx = pd.DataFrame(fx_rows).dropna(subset=["value_num"])
    df_wb = pd.concat([df_wb, df_fx], ignore_index=True).drop_duplicates(subset=["country_code", "indicator_code", "year"])
    df_wb.to_csv(SILVER / "silver_worldbank_macro.csv", index=False, encoding="utf-8-sig")

# --- BRENT_OIL_MERGE ---
oil_files = sorted(BRONZE.glob("brent_crude_raw_*.json"))
if oil_files:
    d_oil = json.loads(oil_files[-1].read_text(encoding="utf-8"))
    oil_rows = [{"country_code": "WLD", "indicator_code": "DCOILBRENTEU", "indicator_name": "Brent_Crude_Oil_Annual_Avg_USD_per_bbl", "year": int(r.get("year")), "value_num": pd.to_numeric(r.get("value"), errors="coerce"), "is_2026_partial": int(r.get("year")) == 2026, "source": "FRED_Brent_Spot"} for r in d_oil.get("data", []) if str(r.get("year", "")).isdigit()]
    df_oil = pd.DataFrame(oil_rows).dropna(subset=["value_num"])
    df_oil_yr = df_oil.groupby(["country_code", "indicator_code", "indicator_name", "year", "is_2026_partial", "source"], as_index=False)["value_num"].mean()
    df_wb = pd.concat([df_wb, df_oil_yr], ignore_index=True).drop_duplicates(subset=["country_code", "indicator_code", "year"])
    df_wb.to_csv(SILVER / "silver_worldbank_macro.csv", index=False, encoding="utf-8-sig")

# --- FREIGHT_FUEL_MERGE ---
fuel_files = sorted(BRONZE.glob("freight_fuel_raw_*.json"))
if fuel_files:
    d_fuel = json.loads(fuel_files[-1].read_text(encoding="utf-8"))
    fuel_rows = [{"country_code": "WLD", "indicator_code": "GASREGW", "indicator_name": "US_Global_Transport_Fuel_Annual_Avg_USD", "year": int(r.get("year")), "value_num": pd.to_numeric(r.get("value"), errors="coerce"), "is_2026_partial": int(r.get("year")) == 2026, "source": "FRED_Transport_Fuel"} for r in d_fuel.get("data", []) if str(r.get("year", "")).isdigit()]
    df_fuel = pd.DataFrame(fuel_rows).dropna(subset=["value_num"])
    df_fuel_yr = df_fuel.groupby(["country_code", "indicator_code", "indicator_name", "year", "is_2026_partial", "source"], as_index=False)["value_num"].mean()
    df_wb = pd.concat([df_wb, df_fuel_yr], ignore_index=True).drop_duplicates(subset=["country_code", "indicator_code", "year"])
    df_wb.to_csv(SILVER / "silver_worldbank_macro.csv", index=False, encoding="utf-8-sig")

# --- PHASE2_TEMPLATES_MERGE ---
phase2_rows = []
for fname, key, src_label in [("sca_transits_revenues_template.json", "records", "SCA_Official"), ("cbe_bop_transport_template.json", "records", "CBE_BoP_Transport")]:
    fpath = BRONZE / fname
    if fpath.exists():
        pdata = json.loads(fpath.read_text(encoding="utf-8"))
        for r in pdata.get(key, []):
            yr = r.get("year")
            val = pd.to_numeric(r.get("value"), errors="coerce")
            if yr is not None and str(yr).isdigit() and pd.notna(val):
                phase2_rows.append({"country_code": str(r.get("country_code", "EGY")), "indicator_code": str(r.get("indicator_code", "SCA_METRIC")), "indicator_name": str(r.get("indicator_name", src_label)), "year": int(yr), "value_num": float(val), "is_2026_partial": int(yr) == 2026, "source": src_label})
if phase2_rows:
    df_p2 = pd.DataFrame(phase2_rows)
    df_wb = pd.concat([df_wb, df_p2], ignore_index=True).drop_duplicates(subset=["country_code", "indicator_code", "year"])
    df_wb.to_csv(SILVER / "silver_worldbank_macro.csv", index=False, encoding="utf-8-sig")
