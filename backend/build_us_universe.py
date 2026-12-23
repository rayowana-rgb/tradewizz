import pandas as pd

# =====================
# NASDAQ
# =====================

nasdaq = pd.read_csv(
    "nasdaqlisted.txt",
    sep="|"
)

nasdaq = nasdaq[
    nasdaq["Test Issue"] == "N"
].copy()

nasdaq["Exchange"] = "NASDAQ"

nasdaq = nasdaq.rename(columns={
    "Symbol": "Symbol",
    "Security Name": "Name"
})

# =====================
# NYSE / AMEX
# =====================

other = pd.read_csv(
    "otherlisted.txt",
    sep="|"
)

other = other[
    other["Test Issue"] == "N"
].copy()

other = other.rename(columns={
    "ACT Symbol": "Symbol",
    "Security Name": "Name"
})

exchange_map = {
    "N": "NYSE",
    "A": "AMEX",
    "P": "NYSE_ARCA",
    "Z": "BATS"
}

other["ExchangeName"] = (
    other["Exchange"]
    .map(exchange_map)
    .fillna(other["Exchange"])
)

# =====================
# Merge
# =====================

all_df = pd.concat([
    nasdaq[["Symbol","Name","Exchange","ETF"]],
    other[["Symbol","Name","ExchangeName","ETF"]]
        .rename(columns={
            "ExchangeName":"Exchange"
        })
], ignore_index=True)

all_df = all_df.drop_duplicates(
    subset=["Symbol"]
)

# =====================
# Format seperti KOSPI
# =====================

all_df["Tanggal Pencatatan"] = all_df["Exchange"]

all_df["Saham"] = None

all_df["Papan Pencatatan"] = all_df["ETF"].apply(
    lambda x: "ETF"
    if str(x).upper() == "Y"
    else "STK"
)

all_df.insert(
    0,
    "No",
    range(1, len(all_df)+1)
)

final_cols = [
    "No",
    "Symbol",
    "Name",
    "Tanggal Pencatatan",
    "Saham",
    "Papan Pencatatan"
]

all_df = all_df[final_cols]

# =====================
# Sheet Split
# =====================

nasdaq_sheet = all_df[
    all_df["Tanggal Pencatatan"]=="NASDAQ"
]

nyse_sheet = all_df[
    all_df["Tanggal Pencatatan"]=="NYSE"
]

amex_sheet = all_df[
    all_df["Tanggal Pencatatan"]=="AMEX"
]

etf_sheet = all_df[
    all_df["Papan Pencatatan"]=="ETF"
]

with pd.ExcelWriter(
    "symbols_us.xlsx",
    engine="openpyxl"
) as writer:

    all_df.to_excel(
        writer,
        sheet_name="ALL_US",
        index=False
    )

    nasdaq_sheet.to_excel(
        writer,
        sheet_name="NASDAQ",
        index=False
    )

    nyse_sheet.to_excel(
        writer,
        sheet_name="NYSE",
        index=False
    )

    amex_sheet.to_excel(
        writer,
        sheet_name="AMEX",
        index=False
    )

    etf_sheet.to_excel(
        writer,
        sheet_name="ETF",
        index=False
    )

print("Saved symbols_us.xlsx")
print(f"Total: {len(all_df):,}")
