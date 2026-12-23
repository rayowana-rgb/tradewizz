import pandas as pd
import requests
import zipfile
from io import BytesIO, StringIO

OUT = "symbols_india.xlsx"

NSE_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
BSE_URL = "https://www.bseindia.com/download/BhavCopy/Equity/EQ_ISINCODE.zip"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://www.bseindia.com/",
}

TOP_INDEX = [
    ("RELIANCE.NS", "Reliance Industries Ltd", "NSE"),
    ("TCS.NS", "Tata Consultancy Services Ltd", "NSE"),
    ("HDFCBANK.NS", "HDFC Bank Ltd", "NSE"),
    ("ICICIBANK.NS", "ICICI Bank Ltd", "NSE"),
    ("INFY.NS", "Infosys Ltd", "NSE"),
    ("BHARTIARTL.NS", "Bharti Airtel Ltd", "NSE"),
    ("SBIN.NS", "State Bank of India", "NSE"),
    ("LICI.NS", "Life Insurance Corporation of India", "NSE"),
    ("ITC.NS", "ITC Ltd", "NSE"),
    ("HINDUNILVR.NS", "Hindustan Unilever Ltd", "NSE"),
    ("500325.BO", "Reliance Industries Ltd", "BSE"),
    ("532540.BO", "Tata Consultancy Services Ltd", "BSE"),
    ("500180.BO", "HDFC Bank Ltd", "BSE"),
    ("532174.BO", "ICICI Bank Ltd", "BSE"),
    ("500209.BO", "Infosys Ltd", "BSE"),
]

def get_text(url):
    r = requests.get(url, headers=HEADERS, timeout=60)
    r.raise_for_status()
    return r.text

def load_nse():
    df = pd.read_csv(NSE_URL)
    out = pd.DataFrame()
    out["Symbol"] = df["SYMBOL"].astype(str).str.strip() + ".NS"
    out["Name"] = df["NAME OF COMPANY"].astype(str).str.strip()
    out["Tanggal Pencatatan"] = "NSE"
    out["Saham"] = None
    out["Papan Pencatatan"] = "STK"
    return out

def load_bse():
    r = requests.get(BSE_URL, headers=HEADERS, timeout=60)
    r.raise_for_status()

    z = zipfile.ZipFile(BytesIO(r.content))
    csv_name = z.namelist()[0]
    df = pd.read_csv(z.open(csv_name))

    out = pd.DataFrame()
    out["Symbol"] = df["SC_CODE"].astype(str).str.replace(".0", "", regex=False) + ".BO"
    out["Name"] = df["SC_NAME"].astype(str).str.strip()
    out["Tanggal Pencatatan"] = "BSE"
    out["Saham"] = None

    out["Papan Pencatatan"] = df["SC_TYPE"].apply(
        lambda x: "ETF" if "ETF" in str(x).upper() else "STK"
    )

    return out

def load_nse_etf():
    # NSE ETF list kadang berubah struktur, jadi ETF utama dibuat manual agar stabil.
    etfs = [
        ("NIFTYBEES.NS", "Nippon India ETF Nifty 50 BeES"),
        ("BANKBEES.NS", "Nippon India ETF Bank BeES"),
        ("JUNIORBEES.NS", "Nippon India ETF Junior BeES"),
        ("GOLDBEES.NS", "Nippon India ETF Gold BeES"),
        ("LIQUIDBEES.NS", "Nippon India ETF Liquid BeES"),
        ("CPSEETF.NS", "CPSE ETF"),
        ("ICICINIFTY.NS", "ICICI Prudential Nifty ETF"),
        ("ICICIBANKN.NS", "ICICI Prudential Bank ETF"),
        ("SETFNIF50.NS", "SBI ETF Nifty 50"),
        ("SETFNIFBK.NS", "SBI ETF Nifty Bank"),
    ]

    out = pd.DataFrame(etfs, columns=["Symbol", "Name"])
    out["Tanggal Pencatatan"] = "NSE"
    out["Saham"] = None
    out["Papan Pencatatan"] = "ETF"
    return out

def load_top_index():
    out = pd.DataFrame(TOP_INDEX, columns=["Symbol", "Name", "Tanggal Pencatatan"])
    out["Saham"] = None
    out["Papan Pencatatan"] = "STK"
    return out

def format_df(df):
    df = df.dropna(subset=["Symbol"]).copy()
    df["Symbol"] = df["Symbol"].astype(str).str.strip()
    df["Name"] = df["Name"].astype(str).str.strip()
    df = df[df["Symbol"] != ""]
    df = df.drop_duplicates(subset=["Symbol"])
    df = df.sort_values("Symbol").reset_index(drop=True)
    df.insert(0, "No", range(1, len(df) + 1))
    return df[[
        "No",
        "Symbol",
        "Name",
        "Tanggal Pencatatan",
        "Saham",
        "Papan Pencatatan",
    ]]

def main():
    print("Downloading NSE stocks...")
    nse = load_nse()

    print("Downloading BSE stocks...")
    bse = load_bse()

    print("Building NSE ETF list...")
    nse_etf = load_nse_etf()

    print("Building TOP_INDEX...")
    top_index = load_top_index()

    all_india_raw = pd.concat(
        [nse, bse, nse_etf],
        ignore_index=True
    )

    all_india = format_df(all_india_raw)
    nse = format_df(nse)
    bse = format_df(bse)
    etf = format_df(pd.concat([
        all_india_raw[all_india_raw["Papan Pencatatan"] == "ETF"]
    ], ignore_index=True))
    stk_only = format_df(
        all_india_raw[all_india_raw["Papan Pencatatan"] == "STK"]
    )
    top_index = format_df(top_index)

    with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
        all_india.to_excel(writer, sheet_name="ALL_INDIA", index=False)
        nse.to_excel(writer, sheet_name="NSE", index=False)
        bse.to_excel(writer, sheet_name="BSE", index=False)
        etf.to_excel(writer, sheet_name="ETF", index=False)
        stk_only.to_excel(writer, sheet_name="STK_ONLY", index=False)
        top_index.to_excel(writer, sheet_name="TOP_INDEX", index=False)

    print(f"Saved: {OUT}")
    print(f"ALL_INDIA: {len(all_india):,}")
    print(f"NSE: {len(nse):,}")
    print(f"BSE: {len(bse):,}")
    print(f"ETF: {len(etf):,}")
    print(f"STK_ONLY: {len(stk_only):,}")
    print(f"TOP_INDEX: {len(top_index):,}")

if __name__ == "__main__":
    main()
