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
CONFIGS = [("RR2", 2.0, False), ("RR3", 3.0, False), ("RR2 +BE", 2.0, True), ("RR3 +BE", 3.0, True)]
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


def is_real_market(c5):
    """Drop pairs that do not trade continuously (e.g. tokenized stocks): many flat 5M candles."""
    if not c5:
        return False
    flat = sum(1 for c in c5 if c[H] == c[L])
    return flat / len(c5) <= 0.15


def run_variant(coin_data, sigs_by_pair, use_htf, split_ms, day_cap=10):
    res = {name: {"ins": [], "oos": []} for name, _r, _b in CONFIGS}
    taken = []
    for symbol, (c5, c4, o4) in coin_data.items():
        busy_until = 0
        for sg in sigs_by_pair.get(symbol, []):
            if sg["t"] < busy_until:
                continue
            if use_htf:
                idx = bisect.bisect_right(o4, sg["t"] - cm.TF_MS["4h"])
                if not sw.htf_ok(c4[max(0, idx - 120):idx], sg["side"]):
                    continue
            bars = c5[sg["i"] + 1:sg["i"] + 1 + MAX_HOLD]
            if len(bars) < 12:
                continue
            taken.append((sg["t"], symbol, sg, bars))
            busy_until = sg["t"] + 1          # provisional; refined below
    # chronological daily cap (same as the live bot): first signals of the day win
    taken.sort(key=lambda x: x[0])
    per_day, kept, busy = {}, [], {}
    for t, symbol, sg, bars in taken:
        day = t // 86400000
        if per_day.get(day, 0) >= day_cap or t < busy.get(symbol, 0):
            continue
        per_day[day] = per_day.get(day, 0) + 1
        base_close = None
        cost = cm.cost_in_r(sg["entry"], sg["risk"])
        for name, rr, be in CONFIGS:
            r = simulate(sg, bars, rr, be)
            if r is None:
                continue
            outcome, result, used = r
            closed_ms = bars[used - 1][T] + cm.TF_MS["5m"]
            res[name]["ins" if t < split_ms else "oos"].append({
                "symbol": symbol.replace("USDT", ""), "side": sg["side"], "opened_ms": t, "closed_at": iso(closed_ms),
                "outcome": outcome, "result_r": result, "rr": rr, "cost_r": round(cost, 4),
                "condition": sg["side"], "entry": sg["entry"], "sl": sg["sl"]})
            if name == BASE_CONFIG:
                base_close = closed_ms
        busy[symbol] = base_close or t + MAX_HOLD * cm.TF_MS["5m"]
        kept.append(t)
    return res, len(kept)


def half_cost(recs):
    return [dict(r, cost_r=r["cost_r"] * 0.5) for r in recs]


def grid_report(variants, meta):
    out = ["# Back-test grid: 1H sweep + 5M IFVG (crypto)", "",
           "Period: " + meta["start"] + " to " + meta["end"] + " (" + str(meta["days"]) + " days) | coins: " + str(meta["coins"])
           + " | max 10 signals/day",
           "In-sample (IS) = first 2/3 of the period, out-of-sample (OOS) = last 1/3. Costs: 0.20% and 0.10% round trip.",
           "Net R columns include costs. Gross = before costs.", "",
           "| Variant | Plan | Sig/day | IS trades | IS net R | OOS trades | OOS SL% | OOS gross R | OOS net R (0.2%) | OOS net R (0.1%) |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    winners, best = [], None
    for vname, (res, n) in variants.items():
        for cname, _r, _b in CONFIGS:
            ins, oos = cm.compute_stats(res[cname]["ins"]), cm.compute_stats(res[cname]["oos"])
            oos_lo = cm.compute_stats(half_cost(res[cname]["oos"]))
            if not oos.get("total") or not ins.get("total"):
                continue
            out.append("| " + vname + " | " + cname + " | " + format(n / max(meta["days"], 1), ".1f") + " | " + str(ins["total"]) + " | "
                       + format(ins["net_r_after_costs"], "+.0f") + " | " + str(oos["total"]) + " | "
                       + format(100.0 * oos["losses"] / oos["total"], ".0f") + "% | " + format(oos["net_r_gross"], "+.0f") + " | "
                       + format(oos["net_r_after_costs"], "+.0f") + " | " + format(oos_lo["net_r_after_costs"], "+.0f") + " |")
            if ins["net_r_after_costs"] > 0 and oos["net_r_after_costs"] > 0 and ins["total"] + oos["total"] >= 100:
                winners.append((vname, cname, ins, oos))
            if best is None or ins["net_r_after_costs"] > best[2]["net_r_after_costs"]:
                best = (vname, cname, ins, oos)
    out += ["", "## Verdict (automatic, cautious)"]
    if best:
        out.append("- Best on the in-sample part: " + best[0] + " / " + best[1] + " (IS " + format(best[2]["net_r_after_costs"], "+.0f")
                   + "R). Its out-of-sample result: " + format(best[3]["net_r_after_costs"], "+.0f") + "R over " + str(best[3]["total"]) + " trades.")
    if winners:
        out.append("- Positive on BOTH parts after 0.2% costs (100+ trades): " + "; ".join(w[0] + " / " + w[1] for w in winners)
                   + ". Still NOT proof: forward-test on new days before posting anything as a strategy.")
    else:
        out.append("- No variant is positive on both in-sample and out-of-sample after costs. No edge shown: do not post these as signals.")
    out += ["", "## Limits", "- One trade at a time per coin; coins are not portfolio-limited.",
            "- Several variants were compared on the same data, so a good-looking one can be luck (overfitting).",
            "- Candles hide the order of moves inside a candle (stop assumed first). Spread and funding are not modelled.",
            "- Results depend on the period tested and do not predict the future."]
    return "\n".join(out) + "\n"


def main():
    days = max(14, min(int(os.getenv("BACKTEST_DAYS") or "60"), 120))
    top_n = max(5, min(int(os.getenv("BACKTEST_COINS") or "60"), 200))
    now_ms = int(time.time() * 1000)
    end_ms = now_ms - now_ms % cm.TF_MS["4h"]
    t_start = end_ms - days * 86400000
    fetch_start = t_start - WARMUP_DAYS * 86400000
    universe = cm.fetch_universe(top_n)
    if not universe:
        log("Could not load the coin list from Binance.")
        return 1
    log("Back-test " + str(days) + " days, " + str(len(universe)) + " coins requested")
    coin_data, h1_by = {}, {}
    for pair in universe:
        c5 = cm.fetch_klines_range(pair, "5m", fetch_start, end_ms, pause=0.05)
        expected = (end_ms - fetch_start) // cm.TF_MS["5m"]
        if len(c5) < expected * 0.9:
            log("skip " + pair + " (" + str(len(c5)) + "/" + str(expected) + " candles)")
            continue
        if not is_real_market(c5):
            log("skip " + pair + " (does not trade continuously)")
            continue
        c4 = aggregate(c5, "4h")
        coin_data[pair] = (c5, c4, [c[T] for c in c4])
        h1_by[pair] = aggregate(c5, "1h")
    if not coin_data:
        return 1
    split_ms = t_start + (end_ms - t_start) * 2 // 3
    variants = {}
    for floor in (0.003, 0.006, 0.010):
        sigs = {pair: sw.scan(coin_data[pair][0], h1_by[pair], {"min_risk_pct": floor}, t_from=t_start) for pair in coin_data}
        for htf in (False, True):
            name = "min stop " + format(floor * 100, ".1f") + "%" + (" + 4H trend" if htf else "")
            variants[name] = run_variant(coin_data, sigs, htf, split_ms)
            log(name + ": " + str(variants[name][1]) + " signals")
    meta = {"start": iso(t_start)[:10], "end": iso(end_ms)[:10], "days": days, "coins": len(coin_data)}
    text = grid_report(variants, meta)
    (ROOT / "backtest_report.md").write_text(text, encoding="utf-8")
    raw = {v: {c: {"in_sample": cm.compute_stats(res[c]["ins"]), "out_of_sample": cm.compute_stats(res[c]["oos"])}
               for c, _r, _b in CONFIGS} for v, (res, _n) in variants.items()}
    (ROOT / "backtest_results.json").write_text(json.dumps({"meta": meta, "results": raw}, indent=1), encoding="utf-8")
    log(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
