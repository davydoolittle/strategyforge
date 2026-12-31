"""
revert — mean-reversion family, playbox only (V2_PROMPT 8m part C, P17.5).

z = (close - SMA N) / stdev N (population stdev of the last N closes).
Entry on the close of bar i against the move: long when z <= -e, short (if
enabled) when z >= e. Exit at the next open when z crosses 0 (z >= 0 for a
long, z <= 0 for a short), after H bars (engine max_hold_bars), or at the
engine's ATR(14) stop at k x ATR. No target.

Ranges, fixed in the registration: N 5-50, e 1.5-3, H 3-30, k 2-5, direction
long only or both. No optimizer budget is declared for this family, and
optimizer.py refuses it (PLAYBOX_ONLY).
"""

import math

from strategies import register
from strategies.base import Strategy

NO_TARGET = 1e9


def zscores(c, n):
    out = [None] * len(c)
    s = s2 = 0.0
    for i, x in enumerate(c):
        s += x
        s2 += x * x
        if i >= n:
            s -= c[i - n]
            s2 -= c[i - n] * c[i - n]
        if i >= n - 1:
            m = s / n
            var = max(s2 / n - m * m, 0.0)
            sd = math.sqrt(var)
            out[i] = (x - m) / sd if sd > 1e-12 * max(abs(m), 1.0) else None
    return out


@register
class Revert(Strategy):
    name = "revert"
    dna_keys = ("use_longs", "use_shorts", "z_len", "z_entry", "max_hold_bars", "atr_len", "stop_atr", "rr_ratio",
                "risk_pct", "use_risk_sizing")
    sensitivity_params = ("z_len", "z_entry", "max_hold_bars", "stop_atr")
    int_params = frozenset({"z_len", "max_hold_bars"})
    numeric_params = sensitivity_params
    toggle_params = ("use_shorts",)
    toggles = ("use_shorts",)

    def default_cfg(self):
        return {"family": self.name, "use_longs": True, "use_shorts": True, "z_len": 20, "z_entry": 2.0,
                "max_hold_bars": 10, "atr_len": 14, "stop_atr": 3.0, "rr_ratio": NO_TARGET, "risk_pct": 1.0,
                "use_risk_sizing": True, "initial_capital": 10000.0, "commission_pct": 0.1, "slippage_ticks": 5,
                "tick_size": 0.01}

    def sample_cfg(self, rng):
        # the draw order is fixed: changing it changes every seeded round's trials
        cfg = self.default_cfg()
        cfg["z_len"] = rng.randint(5, 50)
        cfg["z_entry"] = round(rng.uniform(1.5, 3.0), 2)
        cfg["max_hold_bars"] = rng.randint(3, 30)
        cfg["stop_atr"] = round(rng.uniform(2.0, 5.0), 2)
        cfg["use_shorts"] = rng.random() < 0.5
        return cfg

    def cfg_ok(self, cfg):
        return 5 <= cfg["z_len"] <= 50 and 3 <= cfg["max_hold_bars"] <= 30

    def signals(self, bars, cfg):
        z = zscores(bars["close"], cfg["z_len"])
        out = [(False, False)] * len(z)
        for i in range(bars["from_i"], len(z)):
            if z[i] is None or bars["atr"][i] is None:
                continue
            out[i] = (cfg["use_longs"] and z[i] <= -cfg["z_entry"], cfg["use_shorts"] and z[i] >= cfg["z_entry"])
        return out

    def exit_signals(self, bars, cfg):
        z = zscores(bars["close"], cfg["z_len"])
        return [(z[i] is not None and z[i] >= 0, z[i] is not None and z[i] <= 0) for i in range(len(z))]

    def pine_template(self):
        raise NotImplementedError("revert is a playbox-only family: no Pine export")
