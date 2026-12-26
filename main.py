"""Solana 1H bar paper bot: slow exposure ladder over seven hourly assets.

Diagnosis on the dev window (136 hourly bars, all seven assets down
3-15%, buy-and-hold about -$858 on $10,000): short-horizon momentum was
weak, 12-24h moves tended to mean-revert, and hourly volatility differed
roughly 2x between WETH/SOL and the memecoins.  So this bot does not chase
every bar.  It probes with small equal fills, then rebalances only every
six bars toward a target set by (a) breadth -- how many assets score
positive, (b) a vol-normalised score mixing EMA trend, light 6h momentum
and a fade of extended 18h runs, (c) inverse-volatility weights capped
per asset, and (d) a drawdown brake.  A no-trade band and partial
adjustment keep fee/slippage churn (15 bps a side) from eating the edge.
Deterministic: no clock, no randomness, sorted symbol order everywhere.
"""

import math
import os
import statistics
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars  # noqa: E402

# --- strategy constants (tuned for robustness, not dev-window peak) ---
PROBE_WEIGHT = 0.012        # per-asset probe fill on the first tradable bar
REBALANCE_EVERY = 6         # bars between rebalances (slow ladder)
EXP_MIN, EXP_MAX = 0.05, 0.85
BREADTH_POW = 1.6
NEG_MEDIAN_MULT = 0.45      # exposure cut when the median score is negative
RAMP_BARS, RAMP_FLOOR = 24, 0.20
CAP_WEIGHT = 0.24           # under the harness 25% per-asset cap
TILT = 0.50
VOL_POW = 0.80
BAND = 0.020                # no-trade band, fraction of equity
ADJUST = 0.60               # move this fraction of the way to target
MAX_SLIPPAGE_BPS = 300
BRAKE_START, BRAKE_K, BRAKE_FLOOR = 0.015, 6.0, 0.35

_history = {}   # symbol -> [close, ...] as floats (ratios only)
_peak_equity = None


def _ema(values, span):
    alpha = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = alpha * v + (1.0 - alpha) * out
    return out


def _mom(hist, k):
    if len(hist) > k:
        return math.log(hist[-1] / hist[-1 - k])
    return math.log(hist[-1] / hist[0]) if len(hist) > 1 else 0.0


def _score_and_vol(hist):
    rets = [math.log(hist[i] / hist[i - 1]) for i in range(max(1, len(hist) - 24), len(hist))]
    vol = statistics.pstdev(rets) if len(rets) > 2 else 0.008
    vol = max(vol, 0.003)
    trend = math.log(_ema(hist, 4) / _ema(hist, 14)) if len(hist) >= 4 else 0.0
    run18 = _mom(hist, 18)
    raw = (
        0.30 * _mom(hist, 6)
        + 0.15 * _mom(hist, 2)
        + 1.60 * trend
        - 0.70 * max(0.0, run18 - 0.02)    # fade extended 18h runs
        + 0.10 * max(0.0, -run18 - 0.02)   # slight dip lean, kept small
    )
    return raw / (vol * math.sqrt(6.0)), vol


def on_batch(state, batch):
    global _peak_equity
    for bar in batch["bars"]:
        _history.setdefault(bar["symbol"], []).append(float(int(bar["c"])))
    if state.warming_up:
        return []
    equity = state.equity
    if equity <= 0:
        return []
    _peak_equity = equity if _peak_equity is None else max(_peak_equity, equity)
    seq = state.seq - state.warmup_bars
    symbols = sorted(s for s in state.symbols if _history.get(s))
    if not symbols:
        return []

    if seq == 0:
        # Probe fills: learn the book, satisfy activity early, stay small.
        amount = int(PROBE_WEIGHT * equity)
        return [
            {"side": "buy", "symbol": s, "notional_quote_units": amount,
             "max_slippage_bps": MAX_SLIPPAGE_BPS}
            for s in symbols if amount >= 1_000_000
        ]
    if seq % REBALANCE_EVERY != 0:
        return []

    scores, vols = {}, {}
    for s in symbols:
        scores[s], vols[s] = _score_and_vol(_history[s])
    breadth = sum(1 for s in symbols if scores[s] > 0) / len(symbols)
    median = statistics.median(scores[s] for s in symbols)
    exposure = EXP_MIN + (EXP_MAX - EXP_MIN) * (breadth ** BREADTH_POW)
    if median < 0:
        exposure *= NEG_MEDIAN_MULT
    drawdown = 1.0 - equity / _peak_equity if _peak_equity else 0.0
    brake = max(BRAKE_FLOOR, 1.0 - BRAKE_K * max(0.0, drawdown - BRAKE_START))
    ramp = RAMP_FLOOR + (1.0 - RAMP_FLOOR) * min(1.0, (seq + 1) / RAMP_BARS)
    exposure *= brake * ramp

    raw = {}
    for s in symbols:
        tilt = math.exp(max(-1.5, min(1.5, TILT * scores[s])))
        raw[s] = tilt / (vols[s] ** VOL_POW)
    # Cap each asset, then hand the capped excess to the uncapped ones so
    # total exposure still tracks the ladder instead of silently shrinking.
    target = {s: 0.0 for s in symbols}
    remaining, pool = exposure, list(symbols)
    while pool and remaining > 1e-9:
        pool_total = sum(raw[s] for s in pool)
        capped = [s for s in pool if remaining * raw[s] / pool_total > CAP_WEIGHT]
        if not capped:
            for s in pool:
                target[s] = remaining * raw[s] / pool_total
            break
        for s in capped:
            target[s] = CAP_WEIGHT
            remaining -= CAP_WEIGHT
            pool.remove(s)

    orders = []
    cash_left = state.cash
    for s in symbols:
        held = state.positions.get(s)
        current = state.value(s, held.qty) if held else 0
        diff = (target[s] * equity - current) * ADJUST
        if abs(diff) < max(25_000_000, BAND * equity):
            continue
        if diff > 0:
            amount = int(min(diff, cash_left, state.weight_room(s)))
            if amount >= 1_000_000:
                orders.append({"side": "buy", "symbol": s,
                               "notional_quote_units": amount,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
                cash_left -= amount
        elif held and current > 0:
            sell_value = min(-diff, current)
            qty = int(held.qty * sell_value / current)
            if qty > 0 and sell_value >= 1_000_000:
                orders.append({"side": "sell", "symbol": s, "qty": qty,
                               "max_slippage_bps": MAX_SLIPPAGE_BPS})
    return orders[: state.hello["caps"]["max_orders_per_bar"]]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
