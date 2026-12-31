"""
donchian — breakout family, playbox only (V2_PROMPT 8m part C, P17.5).

Entry on the close of bar i: long when close > the highest high of the prior
N bars, short (if enabled) when close < the lowest low of the prior N bars.
Exit at the next open when the close crosses the opposite M-bar extreme
(M < N), or at the engine's ATR(14) stop at k x ATR. No target (rr_ratio is
set out of reach). Reverse on an opposite entry, as every family.

Ranges, fixed in the registration: N 10-100, M 5-50 with M < N, k 1.5-4,
direction long only or both. No optimizer budget is declared for this family,
and optimizer.py refuses it (PLAYBOX_ONLY).
"""

import indicators as ind
from strategies import register
from strategies.base import Strategy

NO_TARGET = 1e9


@register
class Donchian(Strategy):
    name = "donchian"
    dna_keys = ("use_longs", "use_shorts", "entry_n", "exit_m", "atr_len", "stop_atr", "rr_ratio",
                "risk_pct", "use_risk_sizing")
    sensitivity_params = ("entry_n", "exit_m", "stop_atr")
    int_params = frozenset({"entry_n", "exit_m"})
    numeric_params = sensitivity_params
    toggle_params = ("use_shorts",)
    toggles = ("use_shorts",)

    def default_cfg(self):
        return {"family": self.name, "use_longs": True, "use_shorts": True, "entry_n": 20, "exit_m": 10,
                "atr_len": 14, "stop_atr": 2.5, "rr_ratio": NO_TARGET, "risk_pct": 1.0, "use_risk_sizing": True,
                "initial_capital": 10000.0, "commission_pct": 0.1, "slippage_ticks": 5, "tick_size": 0.01}

    def sample_cfg(self, rng):
        # the draw order is fixed: changing it changes every seeded round's trials
        cfg = self.default_cfg()
        cfg["entry_n"] = rng.randint(10, 100)
        cfg["exit_m"] = rng.randint(5, min(50, cfg["entry_n"] - 1))
        cfg["stop_atr"] = round(rng.uniform(1.5, 4.0), 2)
        cfg["use_shorts"] = rng.random() < 0.5
        return cfg

    def cfg_ok(self, cfg):
        return 10 <= cfg["entry_n"] <= 100 and 5 <= cfg["exit_m"] < cfg["entry_n"] and cfg["exit_m"] <= 50

    def signals(self, bars, cfg):
        h, l, c = bars["high"], bars["low"], bars["close"]
        hi, lo = ind.donchian_prev(h, l, cfg["entry_n"])
        out = [(False, False)] * len(c)
        for i in range(bars["from_i"], len(c)):
            if hi[i] is None or bars["atr"][i] is None:
                continue
            out[i] = (cfg["use_longs"] and c[i] > hi[i], cfg["use_shorts"] and c[i] < lo[i])
        return out

    def exit_signals(self, bars, cfg):
        h, l, c = bars["high"], bars["low"], bars["close"]
        hi, lo = ind.donchian_prev(h, l, cfg["exit_m"])
        return [(lo[i] is not None and c[i] < lo[i], hi[i] is not None and c[i] > hi[i]) for i in range(len(c))]

    def pine_template(self):
        raise NotImplementedError("donchian is a playbox-only family: no Pine export")
