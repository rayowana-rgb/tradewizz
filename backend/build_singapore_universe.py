import pandas as pd
import requests
from io import StringIO

OUT = "symbols_singapore.xlsx"

# SGX list dari repo publik yang sering dipakai untuk symbol universe.
# Jika sumber ini berubah, fallback TOP_INDEX tetap jalan.
SGX_CSV_URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/master/data/constituents.csv"

TOP_INDEX = [
    ("D05.SI", "DBS Group Holdings Ltd", "SGX"),
    ("O39.SI", "Oversea-Chinese Banking Corporation Ltd", "SGX"),
    ("U11.SI", "United Overseas Bank Ltd", "SGX"),
    ("Z74.SI", "Singapore Telecommunications Ltd", "SGX"),
    ("C38U.SI", "CapitaLand Integrated Commercial Trust", "SGX"),
    ("C09.SI", "City Developments Ltd", "SGX"),
    ("S68.SI", "Singapore Exchange Ltd", "SGX"),
    ("F34.SI", "Wilmar International Ltd", "SGX"),
    ("A17U.SI", "CapitaLand Ascendas REIT", "SGX"),
    ("BN4.SI", "Keppel Ltd", "SGX"),
    ("G13.SI", "Genting Singapore Ltd", "SGX"),
    ("Y92.SI", "Thai Beverage Public Company Ltd", "SGX"),
    ("C07.SI", "Jardine Cycle & Carriage Ltd", "SGX"),
    ("M44U.SI", "Mapletree Logistics Trust", "SGX"),
    ("N2IU.SI", "Mapletree Pan Asia Commercial Trust", "SGX"),
    ("J36.SI", "Jardine Matheson Holdings Ltd", "SGX"),
    ("U96.SI", "Sembcorp Industries Ltd", "SGX"),
    ("BS6.SI", "Yangzijiang Shipbuilding Holdings Ltd", "SGX"),
    ("H78.SI", "Hongkong Land Holdings Ltd", "SGX"),
    ("S63.SI", "Singapore Technologies Engineering Ltd", "SGX"),
]

ETF_LIST = [
    ("ES3.SI", "SPDR Straits Times Index ETF", "SGX"),
    ("G3B.SI", "Nikko AM Singapore STI ETF", "SGX"),
    ("CLR.SI", "Lion-Phillip S-REIT ETF", "SGX"),
    ("CFA.SI", "NikkoAM-StraitsTrading Asia ex Japan REIT ETF", "SGX"),
    ("MBH.SI", "Nikko AM SGD Investment Grade Corporate Bond ETF", "SGX"),
    ("A35.SI", "ABF Singapore Bond Index Fund", "SGX"),
    ("O87.SI", "STI ETF", "SGX"),
]

MANUAL_MORE = [
    ("ME8U.SI", "Mapletree Industrial Trust", "SGX"),
    ("AJBU.SI", "Keppel DC REIT", "SGX"),
    ("T82U.SI", "Suntec REIT", "SGX"),
    ("K71U.SI", "Keppel REIT", "SGX"),
    ("BUOU.SI", "Frasers Logistics & Commercial Trust", "SGX"),
    ("J69U.SI", "Frasers Centrepoint Trust", "SGX"),
    ("M01.SI", "Metro Holdings Ltd", "SGX"),
    ("D01.SI", "Dairy Farm International Holdings Ltd", "SGX"),
    ("S58.SI", "SATS Ltd", "SGX"),
    ("S59.SI", "SIA Engineering Company Ltd", "SGX"),
    ("C6L.SI", "Singapore Airlines Ltd", "SGX"),
    ("G07.SI", "Great Eastern Holdings Ltd", "SGX"),
    ("B61.SI", "Bukit Sembawang Estates Ltd", "SGX"),
    ("U14.SI", "UOL Group Ltd", "SGX"),
    ("C31.SI", "CapitaLand Investment Ltd", "SGX"),
    ("E5H.SI", "Golden Agri-Resources Ltd", "SGX"),
    ("5E2.SI", "Seatrium Ltd", "SGX"),
    ("9CI.SI", "CapitaLand India Trust", "SGX"),
    ("T39.SI", "Singapore Press Holdings", "SGX"),
]

def make_result(rows, papan="STK"):
    df = pd.DataFrame(
        rows,
        columns=["Symbol", "Name", "Tanggal Pencatatan"]
    )

    df["Saham"] = None
    df["Papan Pencatatan"] = papan

    df = df.drop_duplicates("Symbol")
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

def load_sgx_manual():
    stk_rows = TOP_INDEX + MANUAL_MORE
    etf_rows = ETF_LIST

    stk = make_result(stk_rows, papan="STK")
    etf = make_result(etf_rows, papan="ETF")

    all_sgx = pd.concat([stk, etf], ignore_index=True)
    all_sgx = all_sgx.drop(columns=["No"])
    all_sgx = all_sgx.drop_duplicates("Symbol")
    all_sgx = all_sgx.sort_values("Symbol").reset_index(drop=True)
    all_sgx.insert(0, "No", range(1, len(all_sgx) + 1))

    return all_sgx, stk, etf

def main():
    all_sgx, stk, etf = load_sgx_manual()
    top_index = make_result(TOP_INDEX, papan="STK")

    with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
        all_sgx.to_excel(writer, sheet_name="ALL_SINGAPORE", index=False)
        stk.to_excel(writer, sheet_name="SGX_STK", index=False)
        etf.to_excel(writer, sheet_name="ETF", index=False)
        top_index.to_excel(writer, sheet_name="TOP_INDEX", index=False)

    print(f"Saved: {OUT}")
    print(f"ALL_SINGAPORE: {len(all_sgx):,}")
    print(f"SGX_STK: {len(stk):,}")
    print(f"ETF: {len(etf):,}")
    print(f"TOP_INDEX: {len(top_index):,}")

if __name__ == "__main__":
    main()
