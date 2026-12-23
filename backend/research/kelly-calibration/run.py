"""Kelly calibration backtest (Step 1).

QUESTION: Does the TradeWizz engine score have a calibratable edge that maps
to (win-probability, expected forward return, payoff ratio)? Those are the
inputs a Kelly/fractional-Kelly sizer needs.

METHOD (cross-sectional, point-in-time, NO lookahead):
  * Universe: US 1d cached OHLCV (matches LIVE Moomoo = US-only).
  * For each name, at a grid of historical dates t, compute the REAL engine
    score on df.iloc[:t] (technical_score(compute_all(slice))). No future bar
    is ever seen by the score.
  * Forward return = close[t+H]/close[t] - 1 for horizon H trading days.
  * Bucket by score band; report per bucket:
        n, win-prob P[fwd>0], mean fwd return (mu), median,
        payoff ratio b = mean(win)/|mean(loss)|.
  * Split first-half vs second-half of the sample window to check STABILITY
    (is the edge stable or an overfit artifact?).

HONESTY NOTES / LIMITATIONS (surfaced in output):
  * ctx=None: relative_strength & market_regime factors fall back to neutral
    50 (no live MarketContext in a pure-cache backtest). Score here is the
    market-agnostic part of the composite; live scores differ slightly.
  * 1y cache => forward windows near the tail are dropped (no future bars).
  * Survivorship: cache holds currently-tracked names; delisted names absent.
    Reported edge is thus an UPPER bound. Flagged, not hidden.
"""
from __future__ import annotations

import glob
import json
import sys
import time
from collections import defaultdict

import numpy as np
import pandas as pd

sys.path.insert(0, ".")
from app import indicators, scoring  # noqa: E402
from app.models import Market  # noqa: E402
from app.scoring import MarketContext  # noqa: E402

# Point-in-time benchmark (SPY) for relative-strength + regime, so scores match
# what the live app produces (market=US + MarketContext), not the ctx-free
# market-agnostic score that never clears ~70.
SPY_CSV = ".cache/ohlcv/a86ea52c10085ccf.csv"  # SPY 1y 1d


def _period_return(close_arr, t, lookback=63):
    if t - lookback < 0:
        return None
    past = float(close_arr[t - lookback])
    latest = float(close_arr[t])
    if past == 0 or not np.isfinite(past) or not np.isfinite(latest):
        return None
    return latest / past - 1.0


def _load_spy():
    df = pd.read_csv(SPY_CSV, index_col=0, parse_dates=True)
    df = df[["Close"]].dropna()
    close = df["Close"].to_numpy(dtype=float)
    ema50 = indicators.ema(df["Close"], 50).to_numpy(dtype=float)
    ema200 = indicators.ema(df["Close"], 200).to_numpy(dtype=float)
    # map date -> positional index for alignment with each stock's date
    idx = {d: i for i, d in enumerate(df.index)}
    return close, ema50, ema200, idx


def _spy_ctx(spy, date):
    """Point-in-time (rs_index_ret_3m, regime) for SPY at `date`."""
    close, ema50, ema200, idx = spy
    i = idx.get(date)
    if i is None:
        return None, None
    idx_ret_3m = _period_return(close, i, 63)
    regime = None
    if np.isfinite(ema50[i]) and np.isfinite(ema200[i]):
        regime = "bull" if ema50[i] >= ema200[i] else "bear"
    return idx_ret_3m, regime


HORIZONS = [21, 63]          # ~1 month, ~1 quarter (trading days)
GRID_STEP = 10               # sample every N trading days per name
MIN_HISTORY = 200            # need enough bars for a meaningful PIT score
MAX_NAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
SCORE_BANDS = [(0, 60), (60, 70), (70, 80), (80, 90), (90, 101)]


def us_daily_csvs(limit: int) -> list[str]:
    out = []
    for m in glob.glob(".cache/ohlcv/*.meta.json"):
        try:
            d = json.load(open(m))
        except Exception:
            continue
        if (
            d.get("market") == "US"
            and d.get("interval") == "1d"
            and d.get("period") in ("1y", "max")
        ):
            out.append(m.replace(".meta.json", ".csv"))
        if len(out) >= limit:
            break
    return out


def band_of(score: float) -> tuple:
    for lo, hi in SCORE_BANDS:
        if lo <= score < hi:
            return (lo, hi)
    return SCORE_BANDS[-1]


def main() -> None:
    files = us_daily_csvs(MAX_NAMES)
    spy = _load_spy()
    print(f"Universe: {len(files)} US daily names (cap {MAX_NAMES})")
    print("Scoring faithfully: market=US + point-in-time SPY MarketContext")
    # samples[H] = list of (score, fwd_return, date_ordinal)
    samples = {h: [] for h in HORIZONS}
    t0 = time.time()
    processed = 0
    for fi, f in enumerate(files):
        try:
            df = pd.read_csv(f, index_col=0, parse_dates=True)
        except Exception:
            continue
        if "Close" not in df.columns or len(df) < MIN_HISTORY:
            continue
        close = df["Close"].to_numpy(dtype=float)
        dates = list(df.index)
        n = len(df)
        processed += 1
        # grid of t where we can (a) score on >=~150 bars and (b) look forward
        for t in range(150, n, GRID_STEP):
            sl = df.iloc[: t + 1]
            try:
                ind = indicators.compute_all(sl)
                # Faithful point-in-time MarketContext (rs vs SPY + SPY regime)
                idx_ret_3m, regime = _spy_ctx(spy, dates[t])
                stock_ret_3m = _period_return(close, t, 63)
                rs_value = (
                    stock_ret_3m - idx_ret_3m
                    if (stock_ret_3m is not None and idx_ret_3m is not None)
                    else None
                )
                ctx = MarketContext(rs_value=rs_value, regime=regime)
                sc = scoring.technical_score(ind, ctx, Market.US)
            except Exception:
                continue
            if sc is None:
                continue
            c0 = close[t]
            if not np.isfinite(c0) or c0 <= 0:
                continue
            for h in HORIZONS:
                if t + h < n:
                    ch = close[t + h]
                    if np.isfinite(ch) and ch > 0:
                        fwd = ch / c0 - 1.0
                        samples[h].append((sc, fwd, t))
        if (fi + 1) % 200 == 0:
            print(f"  ...{fi+1} files, {time.time()-t0:.0f}s, "
                  f"H21 samples={len(samples[21])}")

    print(f"\nProcessed {processed} names in {time.time()-t0:.0f}s")

    for h in HORIZONS:
        rows = samples[h]
        if not rows:
            print(f"\n=== Horizon {h}d: NO samples ===")
            continue
        arr_sc = np.array([r[0] for r in rows])
        arr_fw = np.array([r[1] for r in rows])
        arr_t = np.array([r[2] for r in rows])
        print(f"\n{'='*72}")
        print(f"HORIZON {h}d  |  total samples = {len(rows)}")
        print(f"{'='*72}")
        _report(arr_sc, arr_fw, label="ALL")
        # stability split by sample time-ordinal (per-name t index proxy)
        med = np.median(arr_t)
        early = arr_t <= med
        late = arr_t > med
        print("  -- stability split (early vs late sample dates) --")
        _report(arr_sc[early], arr_fw[early], label="EARLY", indent=1)
        _report(arr_sc[late], arr_fw[late], label="LATE ", indent=1)


def _report(scores, fwd, label="", indent=0):
    pad = "  " * indent
    print(f"{pad}[{label}] band       n     win%    mean_ret   median    payoff_b")
    for lo, hi in SCORE_BANDS:
        mask = (scores >= lo) & (scores < hi)
        n = int(mask.sum())
        if n == 0:
            print(f"{pad}  {lo:>3}-{hi:<3}   {0:>6}   --       --         --        --")
            continue
        f = fwd[mask]
        win = float((f > 0).mean()) * 100.0
        mu = float(f.mean()) * 100.0
        md = float(np.median(f)) * 100.0
        wins = f[f > 0]
        losses = f[f < 0]
        if len(wins) and len(losses) and losses.mean() != 0:
            b = float(wins.mean() / abs(losses.mean()))
        else:
            b = float("nan")
        print(f"{pad}  {lo:>3}-{hi:<3}   {n:>6}   {win:5.1f}   {mu:+7.2f}%   "
              f"{md:+7.2f}%   {b:6.2f}")


if __name__ == "__main__":
    main()
