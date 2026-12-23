import pandas as pd
import requests
from io import BytesIO

OUT = "symbols_japan.xlsx"

JPX_URL = "https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xls"

def download_jpx():
    headers = {"User-Agent": "Mozilla/5.0"}
    r = requests.get(JPX_URL, headers=headers, timeout=60)
    r.raise_for_status()
    return BytesIO(r.content)

def main():
    raw = pd.read_excel(download_jpx())

    print("Columns from JPX:")
    print(list(raw.columns))

    code_col = "コード"
    name_col = "銘柄名"
    market_col = "市場・商品区分"

    df = raw.copy()
    df = df.dropna(subset=[code_col])

    df["Symbol"] = (
        df[code_col]
        .astype(str)
        .str.replace(".0", "", regex=False)
        .str.zfill(4)
        + ".T"
    )

    df["Name"] = df[name_col].astype(str)

    df["Tanggal Pencatatan"] = df[market_col].astype(str)

    df["Saham"] = None

    df["Papan Pencatatan"] = df["Tanggal Pencatatan"].apply(
        lambda x: "ETF"
        if "ETF" in str(x).upper() or "ETN" in str(x).upper()
        else "STK"
    )

    result = df[[
        "Symbol",
        "Name",
        "Tanggal Pencatatan",
        "Saham",
        "Papan Pencatatan"
    ]].copy()

    result.insert(0, "No", range(1, len(result) + 1))

    prime = result[
        result["Tanggal Pencatatan"].str.contains(
            "プライム|Prime",
            case=False,
            na=False
        )
    ]

    standard = result[
        result["Tanggal Pencatatan"].str.contains(
            "スタンダード|Standard",
            case=False,
            na=False
        )
    ]

    growth = result[
        result["Tanggal Pencatatan"].str.contains(
            "グロース|Growth",
            case=False,
            na=False
        )
    ]

    etf = result[
        result["Papan Pencatatan"] == "ETF"
    ]

    with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
        result.to_excel(writer, sheet_name="ALL_JAPAN", index=False)
        prime.to_excel(writer, sheet_name="PRIME", index=False)
        standard.to_excel(writer, sheet_name="STANDARD", index=False)
        growth.to_excel(writer, sheet_name="GROWTH", index=False)
        etf.to_excel(writer, sheet_name="ETF_ETN", index=False)

    print(f"Saved: {OUT}")
    print(f"Total: {len(result):,}")
    print(f"Prime: {len(prime):,}")
    print(f"Standard: {len(standard):,}")
    print(f"Growth: {len(growth):,}")
    print(f"ETF/ETN: {len(etf):,}")

if __name__ == "__main__":
    main()
