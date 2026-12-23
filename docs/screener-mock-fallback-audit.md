# Screener Mock-Fallback Audit — "If using all scalar values, you must pass an index"

**Date:** 2026-06-05 16:18 GMT+8
**Scope:** Investigation only. **No code changed, no fix implemented, no commit.**

## TL;DR

- **Exact source:** `app/indicators.py:49`, inside `macd()`'s
  `pd.DataFrame({...})`, called from `compute_all` at `app/indicators.py:197`
  (`macd_df = macd(close)`).
- **Root cause:** when the OHLCV frame has **duplicate `Close` columns**,
  `df["Close"]` returns a *DataFrame* (not a Series). `macd()` then builds a
  DataFrame from collapsed scalar values → `ValueError: If using all scalar
  values, you must pass an index`. The duplicate-`Close` frame originates in
  `_yf_fetch`'s MultiIndex flatten (`app/engine.py:158`,
  `df.columns = df.columns.get_level_values(0)`) when Yahoo returns a malformed
  response (under 429 / concurrent load), where level-0 flattening yields
  repeated column names.
- **Introduced by the highlights refactor?** **No.** Commit `68854e3`
  (highlights) touched only `engine._highlights` + tests; it did **not** modify
  `indicators.py`, `_yf_fetch`, the cache, or any fallback path. `macd()` and the
  flatten logic predate it (`e9f6991`/`6953132`/`df419bc`).
- **Fallback count:** **260 distinct symbols** fell back historically; **292
  total events** in logs — **252** with this `ValueError`, **~40** clean
  "No data for X" (429 empties).
- **Current state:** with the OHLCV cache warm, a full `GET /v1/screen/IDX?
  limit=200` produced **0 mock-fallbacks** — all 956 served from real (cached)
  Yahoo data. The fallbacks were **transient**, during cold-cache population
  under concurrent load when Yahoo 429'd some requests.

## 1. Exact exception source

```
File "app/indicators.py", line 197, in compute_all
    macd_df = macd(close)
File "app/indicators.py", line 49, in macd
    return pd.DataFrame({"macd": macd_line, "signal": signal_line, "hist": hist})
  ...
ValueError: If using all scalar values, you must pass an index
```

Reproduced deterministically with a frame that has two `Close` columns:

```python
df = pd.DataFrame([[1,2,3,4,5,6]],
                  columns=['Close','Close','High','Low','Open','Volume'],
                  index=pd.to_datetime(['2026-01-01']))
indicators.compute_all(df)   # -> ValueError at indicators.py:49
```

When `df["Close"]` is a DataFrame, `ema(close)` arithmetic produces a DataFrame
whose reduction feeds `pd.DataFrame({...})` as effectively scalar values with no
shared index → the pandas error.

## 2. Triggering code path

```
engine.screen()                                  # concurrent ThreadPoolExecutor, 8 workers
  -> engine._screen_one(symbol)                  # app/engine.py
       -> df = self._fetch(...)                  # cached _yf_fetch
            -> _yf_fetch(): yf.download(...)      # app/engine.py:139
               df.columns = df.columns.get_level_values(0)   # app/engine.py:158  <-- can dup 'Close'
       -> indicators.compute_all(df)             # app/indicators.py:180
            -> macd(close)                        # close is a DataFrame, not Series
                 -> pd.DataFrame({...})           # app/indicators.py:49  <-- RAISES
       -> except Exception: logger.warning("screen mock-fallback for %s: ...")  # engine.py:740
       -> mock_data.mock_screener_match(...)      # per-symbol mock substituted
```

The `except` at `app/engine.py:740` swallows the `ValueError` and substitutes a
deterministic mock match — hence the warning and the silent degradation to mock
data for that symbol.

## 3. Root cause detail

- A **healthy** single-ticker yfinance response has columns
  `[('Adj Close','AALI.JK'), ('Close','AALI.JK'), ...]`; level-0 flatten →
  `['Adj Close','Close','High','Low','Open','Volume']` (unique) → `df['Close']`
  is a **Series** → works. (Verified live.)
- A **malformed/partial** response (observed under HTTP 429 / concurrency) can
  produce a column layout that, after `get_level_values(0)`, yields a **repeated
  `Close`** label. `df['Close']` then returns a **DataFrame**, and `macd()`
  raises. `_yf_fetch` does not guard against duplicate post-flatten columns.
- The companion error **"No data for X"** is the *clean* failure mode: when
  yfinance returns empty, `_yf_fetch` raises `ValueError("No data for ...")`
  (engine.py:154) and the same `except` substitutes mock. ~40 of the 292 events
  are this benign variant (BBCA/BBRI/ANTM/etc. during 429 bursts).

## 4. Files checked

| File / function | Finding |
| --- | --- |
| `app/indicators.py:49` `macd()` | **Raise site.** `pd.DataFrame({...})` with scalar inputs when `close` is a DataFrame. |
| `app/indicators.py:197` `compute_all()` | Calls `macd(close)` where `close = df["Close"]` may be a DataFrame. Also `bollinger_bands` (line 171) would fail similarly with a scalar/DataFrame close. |
| `app/engine.py:158` `_yf_fetch()` | **Origin of the bad shape.** MultiIndex flatten can create duplicate `Close` columns; no dedup/validation that each OHLCV column is unique. |
| `app/engine.py:740` `_screen_one()` | The `except` that logs `screen mock-fallback for %s` and substitutes mock. |
| `app/mock_data.py` `mock_screener_match()` / `mock_screen()` | Correct; not implicated. Produce valid `ScreenerMatch` (recently gained `value_traded`). These are the *fallback target*, not the cause. |
| `mock_analysis()` / analyze fallback (`engine.analyze` except) | Same pattern (`compute_all` can raise → `mock_data.mock_analyze`), but not the source of the screen warnings. |
| `predict_weekly()` | Same `compute_all` dependency; would fall back identically, but not implicated in these warnings. |
| `_mock_ohlcv()` | No such function exists in the backend (legacy-bot concept). N/A. |
| cache `_read`/`_write` (`app/cache.py`) | CSV round-trip is clean; smallest cached files are well-formed. Cache is **not** the cause — once a good frame is cached, the symbol stops failing. |

## 5. Report

- **Exact file/line:** `backend/app/indicators.py:49` (raise), triggered from
  `backend/app/indicators.py:197`; bad data originates at
  `backend/app/engine.py:158`.
- **Root cause:** duplicate `Close` columns after MultiIndex flatten of a
  malformed (429/partial) yfinance response → `df["Close"]` is a DataFrame →
  `macd()`'s `pd.DataFrame({...})` gets all-scalar values → ValueError.
- **Not caused by** the `AnalysisResult.highlights` refactor (`68854e3` did not
  touch indicators/fetch/cache/fallback).

## 6. Fallback counts

- **Distinct symbols that fell back (historical, all logs):** **260**
- **Total fallback events:** **292**
  - `If using all scalar values, you must pass an index`: **252**
  - `No data for X` (clean 429 empty): **~40**
- Examples named in the request (ADRO, AGII, AGRO, FORE, DADA, BUVA, …) all
  appear in the fallback logs and **fetch fine on retry** once cached — confirming
  the transient/concurrency nature.

## 7. Are screen results real Yahoo data or mostly mock?

**Currently real.** After cache warm-up:

- `GET /v1/screen/IDX?limit=200&min_value_traded=0` → `total_count: 956`,
  **0 mock-fallbacks** in that run. The full IDX universe is served from real
  (cached) Yahoo OHLCV.
- The 252+40 fallbacks were emitted **only during cold-cache population** under
  concurrent load (timestamps clustered ~07:00 and ~16:15), when Yahoo 429'd a
  fraction of the 8-way-parallel requests. Each affected symbol succeeded on a
  later (cached or retried) fetch.

So this is **not** a persistent "most of the universe is mock" situation — it is
a **transient, concurrency/429-induced** degradation that (a) currently affects 0
symbols with a warm cache, but (b) **will recur** on the next cold cache /
TTL expiry / new market, and (c) silently serves mock data for the affected
symbols when it does, with no `data_source` signal distinguishing per-symbol mock
rows from real ones in the screen response.

## Risk / impact (no fix applied)

- **Correctness:** affected symbols silently get deterministic *mock* score /
  signal / categories mixed into otherwise-real screen results — indistinguishable
  to the client (the screen response has no per-row live/mock flag).
- **Recurrence:** guaranteed on cold cache, 6h TTL expiry, or HKEX/KOSPI/KOSDAQ
  first runs (those universes are larger and were not warmed).
- **Fragility:** the duplicate-column case is unhandled in `_yf_fetch`; the same
  malformed shape would also break `analyze`/`predict_weekly`/`backtest` (all go
  through `compute_all`/`_feature_frame`).

## Candidate fix directions (NOT implemented — for a later task)

1. In `_yf_fetch`, after flattening, **dedup/validate columns** (drop duplicate
   `Close`, keep the canonical OHLCV set) and raise a clean "malformed data"
   error if the OHLCV set isn't uniquely present → mock fallback stays clean but
   the cryptic pandas error disappears.
2. Harden `indicators.macd`/`bollinger_bands` to coerce a DataFrame `close` to a
   Series (e.g. `close = close.iloc[:, 0]` when 2-D) defensively.
3. Add a bounded **retry/backoff on 429** in `_yf_fetch` so transient blocks
   don't immediately degrade to mock during cold population.
4. (Observability) surface a per-symbol or per-result indicator of how many
   matches were mock-substituted, so silent degradation is visible.
