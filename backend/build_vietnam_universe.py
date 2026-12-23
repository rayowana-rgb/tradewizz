import pandas as pd
import requests
from bs4 import BeautifulSoup

OUT = "symbols_vietnam.xlsx"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
}

# Fallback manual top stocks kalau scraping gagal
TOP_STOCKS = [
    ("VCB.VN", "Vietcombank", "HOSE"),
    ("BID.VN", "BIDV", "HOSE"),
    ("CTG.VN", "VietinBank", "HOSE"),
    ("TCB.VN", "Techcombank", "HOSE"),
    ("MBB.VN", "Military Bank", "HOSE"),
    ("VIC.VN", "Vingroup", "HOSE"),
    ("VHM.VN", "Vinhomes", "HOSE"),
    ("VRE.VN", "Vincom Retail", "HOSE"),
    ("FPT.VN", "FPT Corp", "HOSE"),
    ("HPG.VN", "Hoa Phat Group", "HOSE"),
    ("SSI.VN", "SSI Securities", "HOSE"),
    ("VND.VN", "VNDirect Securities", "HOSE"),
    ("SHB.VN", "SHB Bank", "HOSE"),
    ("ACB.VN", "Asia Commercial Bank", "HOSE"),
    ("MWG.VN", "Mobile World Group", "HOSE"),
]

def make_result(rows):
    df = pd.DataFrame(rows, columns=["Symbol", "Name", "Tanggal Pencatatan"])
    df["Saham"] = None
    df["Papan Pencatatan"] = "STK"
    df = df.drop_duplicates("Symbol")
    df = df.sort_values(["Tanggal Pencatatan", "Symbol"]).reset_index(drop=True)
    df.insert(0, "No", range(1, len(df) + 1))
    return df[[
        "No",
        "Symbol",
        "Name",
        "Tanggal Pencatatan",
        "Saham",
        "Papan Pencatatan",
    ]]

def scrape_vietstock(exchange):
    """
    Best-effort scraper.
    Kalau Vietstock ubah struktur halaman, fallback manual tetap jalan.
    """
    url = f"https://finance.vietstock.vn/ket-qua-giao-dich?exchange={exchange}"
    print(f"Trying {exchange}: {url}")

    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()

    soup = BeautifulSoup(r.text, "html.parser")
    text = soup.get_text("\n")

    rows = []
    seen = set()

    # Cari pola kode saham Vietnam 3 huruf kapital
    for token in text.split():
        token = token.strip().upper()

        if len(token) == 3 and token.isalpha():
            if token not in seen:
                seen.add(token)
                rows.append((f"{token}.VN", token, exchange))

    return rows

def load_all():
    rows = []

    for exchange in ["HOSE", "HNX", "UPCOM"]:
        try:
            data = scrape_vietstock(exchange)
            print(f"{exchange}: {len(data)} symbols")
            rows.extend(data)
        except Exception as e:
            print(f"{exchange} scraping failed: {e}")

    if len(rows) < 100:
        print("Scraping result too small, using fallback top stocks.")
        rows = TOP_STOCKS

    return make_result(rows)

def main():
    all_vn = load_all()

    hose = all_vn[all_vn["Tanggal Pencatatan"] == "HOSE"].copy()
    hnx = all_vn[all_vn["Tanggal Pencatatan"] == "HNX"].copy()
    upcom = all_vn[all_vn["Tanggal Pencatatan"] == "UPCOM"].copy()

    top_index = make_result(TOP_STOCKS)

    with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
        all_vn.to_excel(writer, sheet_name="ALL_VIETNAM", index=False)
        hose.to_excel(writer, sheet_name="HOSE", index=False)
        hnx.to_excel(writer, sheet_name="HNX", index=False)
        upcom.to_excel(writer, sheet_name="UPCOM", index=False)
        top_index.to_excel(writer, sheet_name="TOP_INDEX", index=False)

    print(f"Saved: {OUT}")
    print(f"ALL_VIETNAM: {len(all_vn):,}")
    print(f"HOSE: {len(hose):,}")
    print(f"HNX: {len(hnx):,}")
    print(f"UPCOM: {len(upcom):,}")

if __name__ == "__main__":
    main()
