"""Edge test: cross-sectional 12-1 momentum decile vs forward return.

WHY: Step-1 showed the COMPOSITE score is NOT monotonic vs forward return, so
it cannot feed Kelly honestly. 12-1 momentum is the production-candidate signal
and is a CROSS-SECTIONAL anomaly: its edge lives in the RANK (top decile beats
bottom), not the absolute value. So we must bucket by cross-sectional decile at
each rebalance date, not by an absolute threshold.

METHOD (point-in-time, no lookahead):
  * Universe: US 1d cache (matches LIVE Moomoo).
  * 12-1 momentum = AdjClose[t-SKIP] / AdjClose[t-SKIP-LOOKBACK] - 1
    (SKIP=21, LOOKBACK=252) -- EXACT copy of app/momentum/service.py.
  * At each monthly rebalance date t (grid of 21 trading days), rank ALL names
    that have a valid signal into deciles. Then forward return over H days.
  * Report per decile: n, win%, mean fwd return, median, payoff b.
  * If monotonic (D10 >> D1), the signal HAS a calibratable edge -> Kelly base.

HONESTY: survivorship (delisted names absent) => reported spread is an UPPER
bound; flagged. Sanity cap 4.0 (400% 12-1) rejects corporate-action artifacts,
exactly like production code.
"""
from __future__ import annotations

import glob
import json
import math
import sys
import time
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, ".")

LOOKBACK = 252
SKIP = 21
MOM_SANITY_CAP = 4.0
HORIZONS = [21, 63]
GRID_STEP = 21            # monthly rebalance grid
MIN_HISTORY = LOOKBACK + SKIP + 30
MAX_NAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
N_DECILES = 10


def us_daily_csvs(limit: int):
    out = []
    for m in glob.glob(".cache/ohlcv/*.meta.json"):
        try:
            d = json.load(open(m))
        except Exception:
            continue
        # 12-1 needs >273 bars; only the deep-history 'max' US files qualify.
        # The 1y cache (~245 bars) CANNOT compute a 252+21 signal at all.
        if (
            d.get("market") == "US"
            and d.get("interval") == "1d"
            and d.get("period") == "max"
        ):
            out.append(m.replace(".meta.json", ".csv"))
        if len(out) >= limit:
            break
    return out


def mom_12_1(px, t):
    """12-1 momentum using bars up to and including index t (no lookahead)."""
    if t - SKIP - LOOKBACK < 0:
        return None
    p_now = float(px[t - SKIP])
    p_then = float(px[t - SKIP - LOOKBACK])
    if p_then <= 0 or not math.isfinite(p_now) or not math.isfinite(p_then):
        return None
    m = p_now / p_then - 1.0
    if m > MOM_SANITY_CAP:
        return None
    return m


def main():
    files = us_daily_csvs(MAX_NAMES)
    print(f"Universe: {len(files)} US daily names (cap {MAX_NAMES})", flush=True)
    print("Signal: 12-1 momentum, cross-sectional deciles, monthly grid",
          flush=True)

    # Load everything, keyed by date-position is hard across names; instead
    # build per-date cross-sections keyed by actual calendar date.
    # date -> list of (name_id, momentum, fwd_ret[H])
    per_date = defaultdict(list)  # date -> [(mom, {H: fwd})]
    t0 = time.time()
    loaded = 0
    for fi, f in enumerate(files):
        try:
            df = pd.read_csv(f, index_col=0, parse_dates=True)
        except Exception:
            continue
        if "Adj Close" not in df.columns or "Close" not in df.columns:
            continue
        if len(df) < MIN_HISTORY:
            continue
        adj = df["Adj Close"].to_numpy(dtype=float)
        close = df["Close"].to_numpy(dtype=float)
        dates = list(df.index)
        n = len(df)
        loaded += 1
        start = LOOKBACK + SKIP
        for t in range(start, n, GRID_STEP):
            m = mom_12_1(adj, t)
            if m is None:
                continue
            c0 = close[t]
            if not np.isfinite(c0) or c0 <= 0:
                continue
            fwd = {}
            for h in HORIZONS:
                if t + h < n and np.isfinite(close[t + h]) and close[t + h] > 0:
                    fwd[h] = close[t + h] / c0 - 1.0
            if fwd:
                per_date[dates[t]].append((m, fwd))
        if (fi + 1) % 400 == 0:
            print(f"  ...{fi+1} files, {time.time()-t0:.0f}s, "
                  f"dates={len(per_date)}", flush=True)

    print(f"\nLoaded {loaded} names, {len(per_date)} rebalance dates, "
          f"{time.time()-t0:.0f}s", flush=True)

    all_dates = sorted(per_date.keys())
    mid = all_dates[len(all_dates) // 2] if all_dates else None

    for h in HORIZONS:
        buckets = defaultdict(list)
        buckets_e = defaultdict(list)
        buckets_l = defaultdict(list)
        for date, rows in per_date.items():
            rows_h = [(m, fw[h]) for (m, fw) in rows if h in fw]
            if len(rows_h) < N_DECILES:  # need a cross-section
                continue
            rows_h.sort(key=lambda x: x[0])
            k = len(rows_h)
            tgt = buckets_e if (mid and date <= mid) else buckets_l
            for i, (m, r) in enumerate(rows_h):
                dec = min(N_DECILES - 1, int(i * N_DECILES / k))
                buckets[dec].append(r)
                tgt[dec].append(r)
        print(f"\n{'='*68}")
        print(f"HORIZON {h}d  |  cross-sectional 12-1 momentum deciles")
        print(f"{'='*68}")
        _decile_report(buckets)
        print("  -- STABILITY: EARLY dates --")
        _decile_report(buckets_e, indent=1)
        print("  -- STABILITY: LATE dates --")
        _decile_report(buckets_l, indent=1)


def _decile_report(buckets, indent=0):
    pad = "  " * indent
    print(f"{pad}  decile   n       win%    mean_ret   median    payoff_b")
    means = {}
    for dec in range(N_DECILES):
        r = np.array(buckets.get(dec, []))
        if len(r) == 0:
            print(f"{pad}  D{dec+1:<2}      0       --       --         --        --")
            continue
        win = float((r > 0).mean()) * 100
        mu = float(r.mean()) * 100
        md = float(np.median(r)) * 100
        wins = r[r > 0]
        losses = r[r < 0]
        b = float(wins.mean()/abs(losses.mean())) if len(wins) and len(losses) and losses.mean() != 0 else float("nan")
        means[dec] = mu
        tag = " <-TOP" if dec == N_DECILES-1 else (" <-BOT" if dec == 0 else "")
        print(f"{pad}  D{dec+1:<2}   {len(r):>6}   {win:5.1f}   {mu:+7.2f}%   "
              f"{md:+7.2f}%   {b:6.2f}{tag}")
    if N_DECILES-1 in means and 0 in means:
        spread = means[N_DECILES-1] - means[0]
        print(f"{pad}  >>> TOP-minus-BOTTOM spread: {spread:+.2f}%")


if __name__ == "__main__":
    main()
