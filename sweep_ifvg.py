#!/usr/bin/env python3
"""sweep_ifvg.py - the strategy, in one place, used by BOTH the back-tester and the live monitor.

SHORT idea (LONG is the exact mirror):
  1. 1H liquidity sweep: price trades above a confirmed 1H swing high (the "previous high").
  2. A bullish 5M Fair Value Gap exists around the sweep (3-candle gap, low[j] > high[j-2]).
  3. A 5M candle CLOSES below the bottom of that FVG -> the FVG becomes an Inverse FVG (IFVG).
     Price must also be back below the swept level.
  4. Entry right at the close of that breaking candle (no waiting for a retest).
  5. Stop loss just above the sweep high. Target = reward:risk (default 1:2).

No look-ahead: a 1H swing is only used after 2 later 1H candles closed; every decision uses
closed candles only.
"""
from __future__ import annotations

import bisect

import common as cm
from common import T, O, H, L, C

P = {
    "swing_n": 2,              # 1H fractal strength
    "level_max_age_ms": 48 * 3600 * 1000,
    "window_5m": 36,           # a sweep stays tradable for 3 hours
    "fvg_back": 6,             # FVG may have formed up to 30 min before the sweep candle
    "fvg_min_atr": 0.05,       # ignore microscopic gaps
    "sl_buf_atr": 0.10,        # buffer beyond the sweep extreme
    "min_risk_pct": 0.003,     # stops tighter than 0.3% are eaten by costs -> skip
    "max_risk_pct": 0.03,
    "cooldown_ms": 3600 * 1000,
    "rr": 2.0,
}
STEP5 = cm.TF_MS["5m"]


def _scan_short(a5, a1, p, t_from, atr5):
    n = p["swing_n"]
    opens5 = [c[T] for c in a5]
    found = []
    for idx, level, kind in cm.find_swings(a1, n):
        if kind != "H":
            continue
        tc = a1[idx + n][T] + cm.TF_MS["1h"]            # time this swing became known
        i_start = bisect.bisect_left(opens5, tc)
        i_end = min(bisect.bisect_left(opens5, tc + p["level_max_age_ms"]), len(a5))
        i0 = next((i for i in range(i_start, i_end) if a5[i][H] > level), None)
        if i0 is None:
            continue
        stop = min(len(a5), i0 + p["window_5m"] + 1)
        best = None
        for j in range(max(i0 - p["fvg_back"], 2), stop):
            gap = a5[j][L] - a5[j - 2][H]
            a = atr5[j]
            if gap <= 0 or a is None or gap < p["fvg_min_atr"] * a or not a5[j - 1][C] > a5[j - 1][O]:
                continue
            bottom = a5[j - 2][H]
            m = next((k for k in range(j + 1, stop) if a5[k][C] < bottom), None)
            if m is None or m <= i0 or a5[m][C] >= level:
                continue
            if best is None or m < best[0]:
                best = (m, bottom, a5[j][L])
        if best is None:
            continue
        m, fvg_low, fvg_high = best
        t_sig = a5[m][T] + STEP5
        if t_sig < t_from or atr5[m] is None:
            continue
        sweep_hi = max(c[H] for c in a5[i0:m + 1])
        entry = a5[m][C]
        sl = sweep_hi + p["sl_buf_atr"] * atr5[m]
        risk = sl - entry
        if risk <= 0 or risk < p["min_risk_pct"] * abs(entry) or risk > p["max_risk_pct"] * abs(entry):
            continue
        found.append({"t": t_sig, "i": m, "entry": entry, "sl": sl, "risk": risk, "level": level,
                      "sweep_high": sweep_hi, "fvg_low": fvg_low, "fvg_high": fvg_high,
                      "sweep_t": a5[i0][T]})
    return found


def scan(c5, h1, params=None, t_from=0):
    """All signals (both sides) with trigger close >= t_from. Inputs: CLOSED candles, oldest first."""
    p = dict(P)
    p.update(params or {})
    out = []
    for side in ("SHORT", "LONG"):
        if side == "SHORT":
            a5, a1, s = c5, h1, 1
        else:
            a5, a1, s = cm.mirror(c5), cm.mirror(h1), -1
        atr5 = cm.atr_series(a5, 14)
        for sg in _scan_short(a5, a1, p, t_from, atr5):
            sg = dict(sg)
            sg["side"] = side
            if s == -1:
                for key in ("entry", "sl", "level", "sweep_high"):
                    sg[key] = -sg[key]
                sg["fvg_low"], sg["fvg_high"] = -sg["fvg_high"], -sg["fvg_low"]
            sg["tp1"] = sg["entry"] - s * sg["risk"]
            sg["tp"] = sg["entry"] - s * p["rr"] * sg["risk"]
            out.append(sg)
    out.sort(key=lambda x: x["t"])
    kept, last = [], {}
    for sg in out:
        if sg["t"] - last.get(sg["side"], -10 ** 15) < p["cooldown_ms"]:
            continue
        last[sg["side"]] = sg["t"]
        kept.append(sg)
    return kept


def htf_ok(c4_closed, side, ema_len=50):
    """Optional trend filter: SHORT only below the 4H EMA50, LONG only above it."""
    closes = [c[C] for c in c4_closed]
    e = cm.ema_list(closes, ema_len)
    if not e or e[-1] is None:
        return False
    return closes[-1] < e[-1] if side == "SHORT" else closes[-1] > e[-1]
