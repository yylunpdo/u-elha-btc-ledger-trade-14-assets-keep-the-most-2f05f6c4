# BTC Ledger bot: guarded dual-horizon trend-follower, exact integers only.
#
# Strategy (see STRATEGY.md for the full reasoning):
#   - Enter one asset at a time, 20% of total holdings, only when BOTH the
#     4-candle return exceeds +0.3% AND the 12-candle return exceeds +2.0%
#     (a genuine uptrend, not a one-candle bounce).
#   - Exit the whole position when the 4-candle return falls below -0.8%,
#     or on a 4% trailing stop below the peak since entry.
#   - Equity guard: the bot reconstructs its own BTC balance, positions and
#     total holdings exactly (same integer arithmetic as the replay engine);
#     if equity falls 0.8% below its peak it sells every held position and
#     pauses new buys for 12 steps (3 hours). This caps the worst drawdown,
#     which the score multiplies against the final BTC.
#   - No floats, no randomness, no time, no network: the same candle stream
#     always yields the same decisions, so the two grading runs agree.
#
# Protocol (agent-fun/btc-ledger/v1): one JSON candle line in per asset per
# 15-minute step (ETH, SOL, RAY, quoted in pBTC), exactly one JSON decision
# line out per line in, read until EOF then exit.
#
# Practice-window backtest (exact-integer port of the house engine):
#   full 1-4 Dec 2026: final 1.014638 BTC, score 1.001404 BTC,
#   worst drawdown 1.304%, 8 trades; geometrically mirrored (downtrend)
#   window: final 0.993447 BTC, score 0.986087 BTC, drawdown 0.741%,
#   6 trades. Baselines on the same window: hold 1.000000 (0 trades,
#   prize-ineligible), momentum 0.620892 (440 trades).

import json
import sys

STEP_MS = 15 * 60_000
PBTC = 10 ** 12
START_PBTC = PBTC
BUY_PCT = 20
SELL_PCT = 100

# Entry: 4-candle return > +0.3% and 12-candle return > +2.0%.
#   (c - c4) * 1000 > c4 * 3        <=>  4-candle return > 0.3%
#   (c - c12) * 50 > c12            <=>  12-candle return > 2.0%
# Exit: 4-candle return < -0.8%.
#   (c - c4) * 125 < -c4            <=>  4-candle return < -0.8%
# Trailing stop: close < 96% of the peak since entry.
#   c * 25 < peak * 24             <=>  c < peak * 0.96
# Equity guard: equity < 99.2% of peak equity.
#   eq * 1000 < peak * 992         <=>  eq < peak * 0.992
COOLDOWN_STEPS = 12

HOLD = {"action": "hold"}


def after_fee(x):
    return x * 9970 // 10000


def value(qty, price):
    return qty * price // PBTC


class AssetState:
    __slots__ = ("closes", "held", "pending", "peak")

    def __init__(self):
        self.closes = []      # BTC-quoted closes, oldest first
        self.held = False     # a filled position is open
        # pending order: None or (side, t_decided, amount)
        #   buy amount = spend in pBTC; sell amount = quantity in 1e-12 units
        self.pending = None
        self.peak = 0         # highest close since entry


class Bot:
    def __init__(self):
        self.assets = {}
        self.btc = START_PBTC
        self.qty = {}
        self.latest = {}
        self.t0 = None
        self.peak_eq = START_PBTC
        self.cool_until = -1

    def state(self, asset):
        st = self.assets.get(asset)
        if st is None:
            st = AssetState()
            self.assets[asset] = st
            self.qty[asset] = 0
        return st

    def equity(self):
        e = self.btc
        for a, q in self.qty.items():
            if q > 0:
                e += value(q, self.latest[a])
        return e

    def waiting_buy_spend(self):
        total = 0
        for st in self.assets.values():
            if st.pending is not None and st.pending[0] == "buy":
                total += st.pending[2]
        return total

    def pending_sell_qty(self, asset):
        st = self.assets[asset]
        if st.pending is not None and st.pending[0] == "sell":
            return st.pending[2]
        return 0

    def decide(self, line):
        try:
            c = json.loads(line)
        except (ValueError, RecursionError):
            return HOLD
        if not isinstance(c, dict):
            return HOLD
        asset, t, open_, close = c.get("asset"), c.get("t"), c.get("open"), c.get("close")
        if not isinstance(asset, str) or type(t) is not int:
            return HOLD
        if not (isinstance(open_, str) and open_.isascii() and open_.isdigit()
                and isinstance(close, str) and close.isascii() and close.isdigit()):
            return HOLD
        if len(open_) > 20 or len(close) > 20:
            return HOLD
        o, k = int(open_), int(close)
        self._last_t = t
        if self.t0 is None:
            self.t0 = t
        step = (t - self.t0) // STEP_MS
        st = self.state(asset)

        # 1. Resolve the pending order for this asset: it filled at this
        #    candle's open when this is the very next step, else it was
        #    rejected (gap / after end) and nothing changed.
        if st.pending is not None:
            side, pt, amount = st.pending
            st.pending = None
            if t == pt + STEP_MS:
                if side == "buy":
                    q = after_fee(amount) * PBTC // o
                    if q > 0:
                        self.btc -= amount
                        self.qty[asset] += q
                        st.held = True
                        st.peak = k
                else:
                    self.btc += after_fee(value(amount, o))
                    self.qty[asset] -= amount
                    st.held = self.qty[asset] > 0

        # 2. Record this candle.
        st.closes.append(k)
        self.latest[asset] = k
        if st.held and k > st.peak:
            st.peak = k

        # 3. Equity (exact integers) and its peak.
        eq = self.equity()
        if eq > self.peak_eq:
            self.peak_eq = eq

        # 4. Equity guard: liquidate everything and pause buys.
        if eq * 1000 < self.peak_eq * 992:
            self.cool_until = step + COOLDOWN_STEPS
            if st.held:
                return self.sell(asset, eq)
            return HOLD
        if step < self.cool_until:
            return HOLD

        cs = st.closes
        # 5. Entry: dual-horizon uptrend confirmation, when not holding.
        if not st.held and len(cs) > 12:
            c_now, c4, c12 = cs[-1], cs[-1 - 4], cs[-1 - 12]
            if (c_now - c4) * 1000 > c4 * 3 and (c_now - c12) * 50 > c12:
                want = eq * BUY_PCT // 100
                if want <= self.btc - self.waiting_buy_spend():
                    st.pending = ("buy", t, want)
                    return {"action": "buy", "pct": BUY_PCT}
        # 6. Exit: short-horizon reversal or trailing stop, when holding.
        if st.held:
            if len(cs) > 4:
                c_now, c4 = cs[-1], cs[-1 - 4]
                if (c_now - c4) * 125 < -c4:
                    return self.sell(asset, eq)
            if st.peak > 0 and k * 25 < st.peak * 24:
                return self.sell(asset, eq)
        return HOLD

    def sell(self, asset, eq):
        """Sell 100% of total holdings in this asset (the whole position
        when that is as much or more), mirroring the engine's sizing."""
        st = self.assets[asset]
        want = eq * SELL_PCT // 100
        left = self.qty[asset] - self.pending_sell_qty(asset)
        if left <= 0:
            return HOLD
        q = want * PBTC // self.latest[asset]
        if q == 0:
            return HOLD
        amount = left if q >= left else q
        st.pending = ("sell", self._last_t, amount)
        return {"action": "sell", "pct": SELL_PCT}

    # The sell above needs the current line's t; keep it on the instance.
    _last_t = 0


def main():
    bot = Bot()
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        out.write(json.dumps(bot.decide(line), separators=(",", ":")) + "\n")
        out.flush()


main()
