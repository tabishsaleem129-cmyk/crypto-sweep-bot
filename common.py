#!/usr/bin/env python3
"""strategy.py - multi-timeframe trend + Smart Money Concepts signal engine.

Pure functions on closed OHLC candles. Nothing here posts anything or touches the
repository state, so the same code is used by the live bot (generate.py) and by the
historical back-tester (backtest.py).

Candle format everywhere: tuple (open_time_ms, open, high, low, close, volume).

Timeframes (all from Binance public klines):
  4H  trend / bias        (EMA50 vs EMA200, ADX)
  1H  market structure    (BOS / CHoCH), premium-discount, nearby liquidity
  15M liquidity sweep, Order Block and Fair Value Gap zone
  5M  retest of the zone + displacement + market-structure shift = entry trigger

Short setups are detected by mirroring prices (p -> -p) and running the long logic,
so long and short can never drift apart.

No look-ahead: only candles whose close time is <= "now" are ever passed in, and a
swing point is only used after `n` later candles have confirmed it.
"""
from __future__ import annotations

import math
import time

import requests

BINANCE_DATA = "https://data-api.binance.vision/api/v3"
HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; SquareBot/2.0)", "Accept": "application/json"}

TF_MS = {"5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000}
T, O, H, L, C, V = 0, 1, 2, 3, 4, 5

COSTS = {"fee": 0.0007, "slippage": 0.0003}   # per side
PARAMS = COSTS


# --------------------------------------------------------------------------- #
# Data access (Binance public market data, no API key)
# --------------------------------------------------------------------------- #
def http_json(url, params=None, tries=3, timeout=20):
    for attempt in range(tries):
        try:
            resp = requests.get(url, params=params, headers=HTTP_HEADERS, timeout=timeout)
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (418, 429) or resp.status_code >= 500:
                time.sleep(2 * (attempt + 1))
                continue
            return None
        except (requests.RequestException, ValueError):
            time.sleep(1.5 * (attempt + 1))
    return None


def _parse_klines(rows):
    out = []
    for row in rows or []:
        try:
            out.append((int(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5])))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def fetch_klines(pair, interval, limit=300, start_ms=None, end_ms=None):
    params = {"symbol": pair, "interval": interval, "limit": max(1, min(int(limit), 1000))}
    if start_ms is not None:
        params["startTime"] = int(start_ms)
    if end_ms is not None:
        params["endTime"] = int(end_ms)
    data = http_json(BINANCE_DATA + "/klines", params)
    return _parse_klines(data) if isinstance(data, list) else []


def fetch_klines_range(pair, interval, start_ms, end_ms, pause=0.0):
    """All candles with open time in [start_ms, end_ms), paging 1000 at a time."""
    out = []
    cursor = int(start_ms)
    step = TF_MS[interval]
    for _ in range(400):
        if cursor >= end_ms:
            break
        rows = fetch_klines(pair, interval, 1000, start_ms=cursor, end_ms=end_ms)
        if not rows:
            break
        out.extend(rows)
        nxt = rows[-1][T] + step
        if nxt <= cursor or len(rows) < 1000:
            break
        cursor = nxt
        if pause:
            time.sleep(pause)
    seen, unique = set(), []
    for row in out:
        if row[T] not in seen:
            seen.add(row[T])
            unique.append(row)
    unique.sort(key=lambda r: r[T])
    return unique


def fetch_live_price(pair):
    data = http_json(BINANCE_DATA + "/ticker/price", {"symbol": pair}, tries=2)
    try:
        price = float(data["price"])
    except (TypeError, ValueError, KeyError):
        return None
    return price if math.isfinite(price) and price > 0 else None


def closed_only(candles, now_ms, tf):
    """Drop the candle that is still forming."""
    step = TF_MS[tf]
    return [c for c in candles if c[T] + step <= now_ms]




# --------------------------------------------------------------------------- #
# Indicators
# --------------------------------------------------------------------------- #
def ema_list(values, n):
    if len(values) < n:
        return []
    k = 2.0 / (n + 1)
    e = sum(values[:n]) / n
    out = [None] * (n - 1) + [e]
    for v in values[n:]:
        e = v * k + e * (1 - k)
        out.append(e)
    return out


def _true_ranges(candles):
    out = [candles[0][H] - candles[0][L]]
    for i in range(1, len(candles)):
        pc = candles[i - 1][C]
        out.append(max(candles[i][H] - candles[i][L], abs(candles[i][H] - pc), abs(candles[i][L] - pc)))
    return out


def atr_last(candles, n=14):
    if len(candles) < n + 1:
        return None
    tr = _true_ranges(candles)
    a = sum(tr[1:n + 1]) / n
    for x in tr[n + 1:]:
        a = (a * (n - 1) + x) / n
    return a


def rsi_last(closes, n=14):
    if len(closes) <= n:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    ag = sum(gains[:n]) / n
    al = sum(losses[:n]) / n
    for i in range(n, len(gains)):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
    if al == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def adx_last(candles, n=14):
    if len(candles) < 2 * n + 2:
        return None
    pdm, mdm, trs = [], [], []
    for i in range(1, len(candles)):
        up = candles[i][H] - candles[i - 1][H]
        dn = candles[i - 1][L] - candles[i][L]
        pdm.append(up if (up > dn and up > 0) else 0.0)
        mdm.append(dn if (dn > up and dn > 0) else 0.0)
        pc = candles[i - 1][C]
        trs.append(max(candles[i][H] - candles[i][L], abs(candles[i][H] - pc), abs(candles[i][L] - pc)))

    def dx(s_tr, s_p, s_m):
        if s_tr == 0:
            return 0.0
        pi, mi = 100.0 * s_p / s_tr, 100.0 * s_m / s_tr
        return 0.0 if (pi + mi) == 0 else 100.0 * abs(pi - mi) / (pi + mi)

    s_tr, s_p, s_m = sum(trs[:n]), sum(pdm[:n]), sum(mdm[:n])
    dxs = [dx(s_tr, s_p, s_m)]
    for i in range(n, len(trs)):
        s_tr = s_tr - s_tr / n + trs[i]
        s_p = s_p - s_p / n + pdm[i]
        s_m = s_m - s_m / n + mdm[i]
        dxs.append(dx(s_tr, s_p, s_m))
    if len(dxs) < n:
        return None
    adx = sum(dxs[:n]) / n
    for d in dxs[n:]:
        adx = (adx * (n - 1) + d) / n
    return adx


# --------------------------------------------------------------------------- #
# Market structure
# --------------------------------------------------------------------------- #
def mirror(candles):
    """Flip prices so a short setup can be analysed with the long logic."""
    return [(c[T], -c[O], -c[L], -c[H], -c[C], c[V]) for c in candles]


def find_swings(candles, n):
    """Fractal swings: (index, price, 'H'|'L'). A swing at i is only known after i+n closes."""
    out = []
    for i in range(n, len(candles) - n):
        hi, lo = candles[i][H], candles[i][L]
        if all(hi > candles[j][H] for j in range(i - n, i)) and all(hi >= candles[j][H] for j in range(i + 1, i + n + 1)):
            out.append((i, hi, "H"))
        if all(lo < candles[j][L] for j in range(i - n, i)) and all(lo <= candles[j][L] for j in range(i + 1, i + n + 1)):
            out.append((i, lo, "L"))
    return out




# --------------------------------------------------------------------------- #
# Costs
# --------------------------------------------------------------------------- #
def round_trip_cost_pct(params=None):
    p = params or PARAMS
    return 2.0 * (p["fee"] + p["slippage"])


def cost_in_r(entry, risk, params=None):
    if not entry or not risk or risk <= 0:
        return 0.0
    return round_trip_cost_pct(params) * entry / risk


# --------------------------------------------------------------------------- #
# Detection
# --------------------------------------------------------------------------- #








# --------------------------------------------------------------------------- #
# Trade walking (shared by the live bot and the back-tester)
# --------------------------------------------------------------------------- #
def walk_hl(trade, points, use_be=True):
    """Walk (high, low) points in time order. Returns (trade, events, used_points).
    Inside one point the adverse level is always assumed to be hit first (conservative):
    SL before TP, and break-even before TP after 1R."""
    t = dict(trade)
    events = []
    s = 1 if t["side"] == "LONG" else -1
    used = 0
    for high, low in points:
        used += 1
        hi, lo = (high, low) if s == 1 else (-low, -high)
        sl, tp1, tp, entry = s * t["current_sl"], s * t["tp1"], s * t["tp"], s * t["entry"]
        if not t.get("tp1_hit"):
            if lo <= sl:
                events.append({"type": "SL", "price": t["current_sl"]})
                t["status"] = "closed"
                break
            if hi >= tp:
                t["tp1_hit"] = True
                events.append({"type": "TP", "price": t["tp"]})
                t["status"] = "closed"
                break
            if hi >= tp1:
                t["tp1_hit"] = True
                events.append({"type": "TP1", "price": t["tp1"]})
                if use_be:
                    t["current_sl"] = t["entry"]
                    if lo <= entry:
                        events.append({"type": "SL", "price": t["entry"]})
                        t["status"] = "closed"
                        break
        else:
            if lo <= sl:
                events.append({"type": "SL", "price": t["current_sl"]})
                t["status"] = "closed"
                break
            if hi >= tp:
                events.append({"type": "TP", "price": t["tp"]})
                t["status"] = "closed"
                break
    return t, events, used




# --------------------------------------------------------------------------- #
# Performance tracker
# --------------------------------------------------------------------------- #
def compute_stats(closed, params=None):
    """Statistics from closed-trade records. Records need outcome (TP/SL), result_r and
    ideally cost_r, symbol, condition, rr, closed_at. Costs are estimated when missing."""
    rows = []
    for c in closed or []:
        if not isinstance(c, dict) or c.get("outcome") not in ("TP", "SL") or c.get("result_r") is None:
            continue
        try:
            r = float(c["result_r"])
        except (TypeError, ValueError):
            continue
        cost = c.get("cost_r")
        if cost is None:
            try:
                entry, sl = float(c["entry"]), float(c["sl"])
                cost = cost_in_r(entry, abs(entry - sl), params)
            except (TypeError, ValueError, KeyError):
                cost = 0.0
        try:
            rr = float(c.get("rr") or 2.0)
        except (TypeError, ValueError):
            rr = 2.0
        rows.append({"r": r, "cost": float(cost), "symbol": c.get("symbol", "?"), "cond": c.get("condition") or "n/a",
                     "outcome": c["outcome"], "rr": rr, "t": str(c.get("closed_at", ""))})
    rows.sort(key=lambda x: x["t"])
    n = len(rows)
    if n == 0:
        return {"total": 0}
    wins = [x for x in rows if x["outcome"] == "TP"]
    losses = [x for x in rows if x["outcome"] == "SL" and x["r"] < 0]
    be = n - len(wins) - len(losses)
    net_gross = sum(x["r"] for x in rows)
    nets = [x["r"] - x["cost"] for x in rows]
    net_cost = sum(nets)
    pos = sum(v for v in nets if v > 0)
    neg = -sum(v for v in nets if v < 0)
    equity = peak = max_dd = 0.0
    for v in nets:
        equity += v
        peak = max(peak, equity)
        max_dd = max(max_dd, peak - equity)

    def group(key):
        out = {}
        for x, net in zip(rows, nets):
            g = out.setdefault(x[key], {"n": 0, "wins": 0, "net_r_after_costs": 0.0})
            g["n"] += 1
            g["wins"] += 1 if x["outcome"] == "TP" else 0
            g["net_r_after_costs"] = round(g["net_r_after_costs"] + net, 3)
        for g in out.values():
            g["win_rate"] = round(100.0 * g["wins"] / g["n"], 1)
        return out

    decided = len(wins) + len(losses)
    return {
        "total": n, "wins": len(wins), "losses": len(losses), "breakeven": be,
        "win_rate": round(100.0 * len(wins) / n, 1),
        "win_rate_excl_be": round(100.0 * len(wins) / decided, 1) if decided else None,
        "avg_planned_rr": round(sum(x["rr"] for x in rows) / n, 2),
        "avg_win_r": round(sum(x["r"] for x in wins) / len(wins), 2) if wins else None,
        "net_r_gross": round(net_gross, 2), "net_r_after_costs": round(net_cost, 2),
        "avg_r_after_costs": round(net_cost / n, 3),
        "profit_factor": round(pos / neg, 2) if neg > 0 else None,
        "max_drawdown_r": round(max_dd, 2),
        "by_coin": group("symbol"), "by_condition": group("cond"),
    }


def atr_series(candles, n=14):
    """Wilder ATR for every candle (None until n+1 candles exist)."""
    out = [None] * len(candles)
    if len(candles) < n + 1:
        return out
    tr = _true_ranges(candles)
    a = sum(tr[1:n + 1]) / n
    out[n] = a
    for i in range(n + 1, len(candles)):
        a = (a * (n - 1) + tr[i]) / n
        out[i] = a
    return out


_BAD_BASES = ("USDC", "FDUSD", "TUSD", "USDP", "DAI", "BUSD", "EUR", "GBP", "TRY", "BRL", "AEUR", "USD1", "XUSD", "USDE", "PAXG")


def fetch_universe(top_n=200, min_quote_volume=2_000_000):
    """USDT spot pairs ranked by 24h quote volume (stablecoins and leveraged tokens removed)."""
    data = http_json(BINANCE_DATA + "/ticker/24hr", None, tries=3, timeout=30)
    rows = []
    if not isinstance(data, list):
        return []
    for item in data:
        try:
            sym = item["symbol"]
            vol = float(item["quoteVolume"])
        except (KeyError, TypeError, ValueError):
            continue
        if not sym.endswith("USDT"):
            continue
        base = sym[:-4]
        if base in _BAD_BASES or base.endswith(("UP", "DOWN", "BULL", "BEAR")) or vol < min_quote_volume:
            continue
        rows.append((vol, sym))
    rows.sort(reverse=True)
    return [s for _v, s in rows[:top_n]]
