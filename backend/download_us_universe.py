import time
import json
from pathlib import Path
import requests
import pandas as pd
import yfinance as yf
from tqdm import tqdm

OUT = "symbols_us.xlsx"
CACHE = Path("us_yahoo_cache.json")

NASDAQ_URL = "https://ftp.nasdaqtrader.com/SymbolDirectory/nasdaqlisted.txt"
OTHER_URL = "https://ftp.nasdaqtrader.com/SymbolDirectory/otherlisted.txt"

def read_pipe_url(url):
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    lines = [x for x in r.text.splitlines() if not x.startswith("File Creation Time")]
    from io import StringIO
    return pd.read_csv(StringIO("\n".join(lines)), sep="|")

def yahoo_symbol(symbol):
    return symbol.replace(".", "-")

def load_cache():
    if CACHE.exists():
        return json.loads(CACHE.read_text())
    return {}

def save_cache(cache):
    CACHE.write_text(json.dumps(cache, indent=2))

def enrich_symbol(symbol, cache):
    if symbol in cache:
        return cache[symbol]

    data = {
        "shares": None,
        "market_cap": None,
        "sector": "",
        "industry": "",
    }

    try:
        info = yf.Ticker(yahoo_symbol(symbol)).get_info()
        data["shares"] = info.get("sharesOutstanding")
        data["market_cap"] = info.get("marketCap")
        data["sector"] = info.get("sector", "")
        data["industry"] = info.get("industry", "")
    except Exception as e:
        print(f"Yahoo failed {symbol}: {e}")

    cache[symbol] = data
    save_cache(cache)
    time.sleep(0.25)
    return data

def build_universe():
    nasdaq = read_pipe_url(NASDAQ_URL)
    other = read_pipe_url(OTHER_URL)

    nasdaq = nasdaq[nasdaq["Test Issue"] == "N"].copy()
    nasdaq["Exchange"] = "NASDAQ"
    nasdaq = nasdaq.rename(columns={
        "Symbol": "Symbol",
        "Security Name": "Name",
        "ETF": "ETF",
    })

    other = other[other["Test Issue"] == "N"].copy()
    other = other.rename(columns={
        "ACT Symbol": "Symbol",
        "Security Name": "Name",
        "Exchange": "Exchange",
        "ETF": "ETF",
    })

    df = pd.concat([
        nasdaq[["Symbol", "Name", "Exchange", "ETF"]],
        other[["Symbol", "Name", "Exchange", "ETF"]],
    ], ignore_index=True)

    df = df.dropna(subset=["Symbol"])
    df = df[~df["Symbol"].str.contains(r"\$", regex=True)]
    df = df.drop_duplicates("Symbol")

    df["Papan Pencatatan"] = df["ETF"].map(lambda x: "ETF" if str(x).upper() == "Y" else "STK")
    df["Tanggal Pencatatan"] = df["Exchange"]

    return df

def format_sheet(df, cache):
    rows = []

    for i, row in enumerate(tqdm(df.itertuples(index=False), total=len(df)), start=1):
        symbol = row.Symbol
        info = enrich_symbol(symbol, cache)

        rows.append({
            "No": i,
            "Symbol": symbol,
            "Name": row.Name,
            "Tanggal Pencatatan": row._asdict()["Tanggal Pencatatan"],
            "Saham": info["shares"],
            "Papan Pencatatan": row._asdict()["Papan Pencatatan"],
            "Market Cap": info["market_cap"],
            "Sector": info["sector"],
            "Industry": info["industry"],
        })

    return pd.DataFrame(rows)

def main():
    cache = load_cache()
    universe = build_universe()

    nasdaq = universe[universe["Exchange"] == "NASDAQ"]
    nyse = universe[universe["Exchange"] == "N"]
    amex = universe[universe["Exchange"] == "A"]
    etf = universe[universe["Papan Pencatatan"] == "ETF"]
    stk_only = universe[universe["Papan Pencatatan"] == "STK"]

    sheets = {
        "ALL_US": universe,
        "NASDAQ": nasdaq,
        "NYSE": nyse,
        "AMEX": amex,
        "ETF": etf,
        "STK_ONLY": stk_only,
    }

    with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
        for name, df in sheets.items():
            print(f"Building sheet {name}: {len(df)} symbols")
            out_df = format_sheet(df.reset_index(drop=True), cache)
            out_df.to_excel(writer, sheet_name=name, index=False)

    print(f"Saved: {OUT}")

if __name__ == "__main__":
    main()

