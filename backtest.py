#!/usr/bin/env python3
"""backtest.py - historical test of the 1H sweep + 5M IFVG strategy on real Binance data.

Only reads public data. Never posts. Writes backtest_report.md / backtest_results.json.

No look-ahead: signals use closed candles only; the entry is the close of the breaking 5M candle;
the result is simulated on the 5M candles that come AFTER it. Inside one candle the stop loss is
assumed to be hit before the target. Fees + slippage are subtracted from every trade.
The first 2/3 of the period is "in-sample", the last 1/3 "out-of-sample".
"""
from __future__ import annotations

import bisect
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import common as cm
import sweep_ifvg as sw
from common import T, H, L, C

ROOT = Path(__file__).resolve().parent
WARMUP_DAYS = 12
MAX_HOLD = 3 * 288                      # a trade is abandoned after 3 days (not counted)
CONFIGS = [("RR1.5", 1.5, False), ("RR2", 2.0, False), ("RR3", 3.0, False),
           ("RR1.5 +BE", 1.5, True), ("RR2 +BE", 2.0, True), ("RR3 +BE", 3.0, True)]
BASE_CONFIG = "RR2"                     # your rule: SL above the sweep high, target 1:2, no break-even


def log(m):
    print(m, flush=True)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).isoformat(timespec="seconds")


def aggregate(c5, tf):
    step, need = cm.TF_MS[tf], cm.TF_MS[tf] // cm.TF_MS["5m"]
    out, bucket, key = [], [], None
    for c in c5:
        k = c[T] - c[T] % step
        if k != key:
            if bucket and len(bucket) == need:
                out.append(_merge(key, bucket))
            bucket, key = [], k
        bucket.append(c)
    if bucket and len(bucket) == need:
        out.append(_merge(key, bucket))
    return out


def _merge(t, b):
    return (t, b[0][1], max(x[H] for x in b), min(x[L] for x in b), b[-1][C], sum(x[5] for x in b))


def simulate(sig, bars, rr, use_be):
    s = 1 if sig["side"] == "SHORT" else -1
    trade = {"side": "SHORT" if s == 1 else "LONG", "entry": sig["entry"], "sl": sig["sl"], "current_sl": sig["sl"],
             "tp1": sig["entry"] - s * sig["risk"], "tp": sig["entry"] - s * rr * sig["risk"],
             "tp1_hit": False, "status": "open"}
    trade, events, used = cm.walk_hl(trade, [(b[H], b[L]) for b in bars], use_be)
    if trade["status"] != "closed":
        return None
    last = events[-1]
    if last["type"] == "TP":
        return "TP", rr, used
    be = use_be and trade["tp1_hit"] and last["price"] == sig["entry"]
    return "SL", (0.0 if be else -1.0), used


def run_variant(coin_data, use_htf, split_ms):
    """coin_data: {symbol: (c5, signals)}. Returns {config: {"ins": [...], "oos": [...]}} + counts."""
    res = {name: {"ins": [], "oos": []} for name, _r, _b in CONFIGS}
    n_signals = 0
    for symbol, (c5, sigs, c4, o4) in coin_data.items():
        busy_until = 0
        for sg in sigs:
            if sg["t"] < busy_until:
                continue
            if use_htf:
                idx = bisect.bisect_right(o4, sg["t"] - cm.TF_MS["4h"])
                if not sw.htf_ok(c4[max(0, idx - 120):idx], sg["side"]):
                    continue
            bars = c5[sg["i"] + 1:sg["i"] + 1 + MAX_HOLD]
            if len(bars) < 12:
                continue
            n_signals += 1
            cost = cm.cost_in_r(sg["entry"], sg["risk"])
            base_close = None
            for name, rr, be in CONFIGS:
                r = simulate(sg, bars, rr, be)
                if r is None:
                    continue
                outcome, result, used = r
                closed_ms = bars[used - 1][T] + cm.TF_MS["5m"]
                rec = {"symbol": symbol.replace("USDT", ""), "side": sg["side"], "opened_ms": sg["t"],
                       "closed_at": iso(closed_ms), "outcome": outcome, "result_r": result, "rr": rr,
                       "cost_r": round(cost, 4), "condition": sg["side"], "entry": sg["entry"], "sl": sg["sl"],
                       "hold_min": used * 5}
                res[name]["ins" if sg["t"] < split_ms else "oos"].append(rec)
                if name == BASE_CONFIG:
                    base_close = closed_ms
            busy_until = base_close or sg["t"] + MAX_HOLD * cm.TF_MS["5m"]
    return res, n_signals


def row(label, s):
    if not s.get("total"):
        return "| " + label + " | 0 | - | - | - | - | - | - |"
    pf = s["profit_factor"] if s["profit_factor"] is not None else "-"
    return ("| " + label + " | " + str(s["total"]) + " | " + format(100.0 * s["losses"] / s["total"], ".0f") + "% | "
            + format(s["win_rate"], ".0f") + "% | " + format(s["net_r_gross"], "+.1f") + " | "
            + format(s["net_r_after_costs"], "+.1f") + " | " + str(pf) + " | " + format(s["max_drawdown_r"], ".1f") + " |")


def report(variants, meta):
    head = ("| Config | Trades | SL rate | Win rate | Net R (gross) | Net R (after costs) | Profit factor | Max DD (R) |\n"
            "|---|---|---|---|---|---|---|---|")
    out = ["# Back-test: 1H sweep + 5M IFVG", "",
           "Period: " + meta["start"] + " to " + meta["end"] + " (" + str(meta["days"]) + " days) | coins: " + str(meta["coins"]),
           "Costs: " + format(cm.round_trip_cost_pct() * 100, ".2f") + "% round trip, converted to R per trade.",
           "In-sample = first 2/3, out-of-sample = last 1/3.", ""]
    for name, (res, n) in variants.items():
        out += ["## " + name, "Signals taken: " + str(n) + " (" + format(n / max(meta["days"], 1), ".1f") + " per day)", "",
                "**In-sample**", head]
        out += [row(c, cm.compute_stats(res[c]["ins"])) for c, _r, _b in CONFIGS]
        out += ["", "**Out-of-sample**", head]
        out += [row(c, cm.compute_stats(res[c]["oos"])) for c, _r, _b in CONFIGS]
        out.append("")
    verdict = ["## Verdict (automatic, cautious)"]
    for name, (res, n) in variants.items():
        allr = res[BASE_CONFIG]["ins"] + res[BASE_CONFIG]["oos"]
        st_all, st_oos = cm.compute_stats(allr), cm.compute_stats(res[BASE_CONFIG]["oos"])
        line = "- " + name + " / your rule (RR2, no BE): "
        if not st_all.get("total"):
            verdict.append(line + "no trades.")
            continue
        line += str(st_all["total"]) + " trades, SL rate " + format(100.0 * st_all["losses"] / st_all["total"], ".0f") + "%, net after costs " + format(st_all["net_r_after_costs"], "+.1f") + "R"
        if st_oos.get("total"):
            line += "; out-of-sample " + format(st_oos["net_r_after_costs"], "+.1f") + "R over " + str(st_oos["total"]) + " trades"
            line += ". NOT positive: no edge shown." if st_oos["net_r_after_costs"] <= 0 else ". Positive, still needs forward testing."
        if st_all["total"] < 100:
            line += " Sample under 100 trades: not conclusive."
        verdict.append(line)
    out += verdict
    base = variants[list(variants)[0]][0]
    allr = base[BASE_CONFIG]["ins"] + base[BASE_CONFIG]["oos"]
    stt = cm.compute_stats(allr)
    if stt.get("total"):
        out += ["", "## Per coin (first variant, your rule)", "| Coin | Trades | Win rate | Net R after costs |", "|---|---|---|---|"]
        for coin, g in sorted(stt["by_coin"].items(), key=lambda kv: -kv[1]["net_r_after_costs"])[:15]:
            out.append("| " + coin + " | " + str(g["n"]) + " | " + format(g["win_rate"], ".0f") + "% | " + format(g["net_r_after_costs"], "+.1f") + " |")
        out += ["", "## Per side", "| Side | Trades | Win rate | Net R after costs |", "|---|---|---|---|"]
        for cond, g in sorted(stt["by_condition"].items()):
            out.append("| " + cond + " | " + str(g["n"]) + " | " + format(g["win_rate"], ".0f") + "% | " + format(g["net_r_after_costs"], "+.1f") + " |")
    out += ["", "## Limits", "- One trade at a time per coin. Coins are not portfolio-limited.",
            "- Candles hide the order of moves inside a candle (stop assumed first).",
            "- Spread, funding and partial fills are not modelled.",
            "- Results depend on the market period tested and do not predict the future."]
    return "\n".join(out) + "\n"


def main():
    days = max(14, min(int(os.getenv("BACKTEST_DAYS") or "45"), 120))
    top_n = max(5, min(int(os.getenv("BACKTEST_COINS") or "40"), 200))
    now_ms = int(time.time() * 1000)
    end_ms = now_ms - now_ms % cm.TF_MS["4h"]
    t_start = end_ms - days * 86400000
    fetch_start = t_start - WARMUP_DAYS * 86400000
    universe = cm.fetch_universe(top_n)
    if not universe:
        log("Could not load the coin list from Binance.")
        return 1
    log("Back-test " + str(days) + " days, " + str(len(universe)) + " coins")
    coin_data = {}
    for pair in universe:
        c5 = cm.fetch_klines_range(pair, "5m", fetch_start, end_ms, pause=0.05)
        expected = (end_ms - fetch_start) // cm.TF_MS["5m"]
        if len(c5) < expected * 0.9:
            log("skip " + pair + " (" + str(len(c5)) + "/" + str(expected) + " candles)")
            continue
        h1, c4 = aggregate(c5, "1h"), aggregate(c5, "4h")
        sigs = sw.scan(c5, h1, None, t_from=t_start)
        # signal candle index must refer to c5 positions: scan() works on c5 directly, so it already does
        coin_data[pair] = (c5, sigs, c4, [c[T] for c in c4])
        log(pair + ": " + str(len(sigs)) + " raw signals")
    if not coin_data:
        return 1
    split_ms = t_start + (end_ms - t_start) * 2 // 3
    variants = {"Rule only (no trend filter)": run_variant(coin_data, False, split_ms),
                "With 4H EMA50 trend filter": run_variant(coin_data, True, split_ms)}
    meta = {"start": iso(t_start)[:10], "end": iso(end_ms)[:10], "days": days, "coins": len(coin_data)}
    text = report(variants, meta)
    (ROOT / "backtest_report.md").write_text(text, encoding="utf-8")
    raw = {name: {c: {"in_sample": cm.compute_stats(res[c]["ins"]), "out_of_sample": cm.compute_stats(res[c]["oos"])}
                  for c, _r, _b in CONFIGS} for name, (res, _n) in variants.items()}
    (ROOT / "backtest_results.json").write_text(json.dumps({"meta": meta, "results": raw}, indent=1), encoding="utf-8")
    log(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
