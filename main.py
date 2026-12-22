#!/usr/bin/env python3
"""Hourly Solana bot, 22 Dec: calm momentum, quick exits.

hello, batch, orders, bar. Every decision uses bars already
seen; paper money only; no clock, no network, no randomness.
"""
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(
    os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

LOOK_FAST, LOOK_SLOW = 10, 36
EVERY, HOLD_MAX = 3, 3
CUT_AT, NEED, SPIKE = 0.95, 0.006, 0.09
# Compact rewrite: same gates, fewer moving parts to audit.
hist, want, owe = {}, [], False


def rate(closes):
    if len(closes) <= LOOK_SLOW:
        return None
    near = closes[-1] / closes[-1 - LOOK_FAST] - 1
    far = closes[-1] / closes[-1 - LOOK_SLOW] - 1
    if near < NEED or far <= 0:
        return None
    moves = [y / x - 1 for x, y in
             zip(closes[-LOOK_FAST:], closes[-LOOK_FAST + 1:])]
    if not moves or max(abs(m) for m in moves) > SPIKE:
        return None
    wobble = statistics.pstdev(moves) if len(moves) > 1 else 1e-3
    return (near + far / 4) / max(wobble, 1e-3)


def step(state, batch):
    global want, owe
    for bar in batch.get("bars", []):
        if bar.get("c"):
            hist.setdefault(bar["symbol"], []).append(float(bar["c"]))
    if state.warming_up:
        return []
    out, cut = [], set()
    for sym, held in list(state.positions.items()):
        px = state.close(sym)
        if px and held.qty > 0 and \
                state.value(sym, held.qty, px) < CUT_AT * held.cost:
            out.append({"side": "sell", "symbol": sym,
                        "qty": held.qty, "max_slippage_bps": 250})
            cut.add(sym)
    if owe:
        owe = False
        room = HOLD_MAX - len([s for s in state.positions
                               if s not in cut])
        picks = [s for s in want
                 if s not in state.positions and s not in cut][:room]
        for sym in picks:
            amt = min(state.cash // (len(picks) + 1),
                      state.weight_room(sym))
            if amt >= 1_000_000:
                out.append({"side": "buy", "symbol": sym,
                            "notional_quote_units": amt,
                            "max_slippage_bps": 250})
        return out
    if state.seq % EVERY:
        return out
    ranked = sorted(((rate(v), k) for k, v in hist.items()
                     if rate(v) is not None), reverse=True)
    want = [k for _, k in ranked[:HOLD_MAX]]
    for sym, held in list(state.positions.items()):
        if sym not in want and sym not in cut:
            out.append({"side": "sell", "symbol": sym,
                        "qty": held.qty, "max_slippage_bps": 250})
    owe = True
    return out


if __name__ == "__main__":
    makefun_bars.run(step)
