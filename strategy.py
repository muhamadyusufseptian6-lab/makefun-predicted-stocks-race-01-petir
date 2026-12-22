"""Petir Relative Strength: the pure decision layer.

Mechanism (one named trend): three-session relative-strength continuation
in liquid mega caps. Each session, rank a fixed 20-name universe by its
trailing three-session return minus SPY's, go long the three strongest
names and short the three weakest, equal notional per leg, dollar neutral,
and flatten into the same session's close.

Why this shape fits MPPM(gamma=10): the score punishes variance across
daily splits far more than it rewards raw return, so market beta is the
enemy. A dollar-neutral long/short basket keeps the dispersion the
relative-strength signal predicts while cancelling most index direction.

Evidence gathered before the race (Yahoo daily closes, 500 sessions,
20-name universe, 4bp round-trip cost charged):
  lookback 1 session : +12.9bp/day, sd 306bp, positive in all 3 thirds
  lookback 3 sessions: +22.5bp/day, sd 298bp, positive in all 3 thirds
  lookback 5 sessions:  -4.1bp/day (rejected)
  lookback 10 sessions: +4.5bp/day  (rejected)
Those figures are at 100% long / 100% short. The live book runs smaller
(see LEG_FRAC) because gamma=10 makes the left tail expensive.

Invalidation, stated before entry: if the basket is down BASKET_STOP of
equity intraday, the continuation premise is wrong for this session and
the whole book flattens immediately. A single leg moving LEG_STOP against
its entry also exits alone. No averaging down, no overnight hold.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

UNIVERSE = (
    "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "AVGO", "AMD",
    "TSLA", "JPM", "XOM", "UNH", "HD", "COST", "NFLX", "CRM",
    "ORCL", "PLTR", "MU", "LLY",
)
BENCHMARK = "SPY"
LOOKBACK_SESSIONS = 3
LEGS_PER_SIDE = 3
LEG_FRAC = 0.25          # notional per leg as a fraction of equity
BASKET_STOP = -0.010     # flatten everything at -1.0% of equity
LEG_STOP = 0.04          # exit one leg 4% adverse from its entry price


@dataclass(frozen=True)
class Leg:
    symbol: str
    side: str            # "buy" for long, "sell" for short
    rel_strength: float  # trailing return minus benchmark, decimal


def relative_strength(closes: dict[str, list[float]]) -> dict[str, float]:
    """Trailing LOOKBACK_SESSIONS return of each name minus the benchmark.

    `closes` maps symbol -> closes oldest first, benchmark included, each
    list holding at least LOOKBACK_SESSIONS + 1 prints. Names with a
    missing or non-positive print are dropped rather than guessed.
    """
    bench = closes.get(BENCHMARK) or []
    if len(bench) < LOOKBACK_SESSIONS + 1:
        raise ValueError("benchmark history too short")
    bench_ret = bench[-1] / bench[-1 - LOOKBACK_SESSIONS] - 1.0
    out: dict[str, float] = {}
    for symbol in UNIVERSE:
        series = closes.get(symbol) or []
        if len(series) < LOOKBACK_SESSIONS + 1:
            continue
        start, end = series[-1 - LOOKBACK_SESSIONS], series[-1]
        if start <= 0 or end <= 0 or not math.isfinite(start + end):
            continue
        out[symbol] = end / start - 1.0 - bench_ret
    if len(out) < 2 * LEGS_PER_SIDE:
        raise ValueError(f"only {len(out)} names ranked, need {2 * LEGS_PER_SIDE}")
    return out


def pick_legs(closes: dict[str, list[float]]) -> list[Leg]:
    """Long the strongest LEGS_PER_SIDE names, short the weakest."""
    ranked = sorted(relative_strength(closes).items(), key=lambda kv: kv[1])
    shorts = [Leg(sym, "sell", rel) for sym, rel in ranked[:LEGS_PER_SIDE]]
    longs = [Leg(sym, "buy", rel) for sym, rel in ranked[-LEGS_PER_SIDE:]]
    return longs + shorts


def leg_notional(equity: float) -> float:
    """Equal notional per leg; gross exposure is 6 * LEG_FRAC of equity."""
    if not math.isfinite(equity) or equity <= 0:
        raise ValueError("equity must be positive")
    return equity * LEG_FRAC


def basket_pnl_frac(positions: dict[str, tuple[float, float]], equity: float) -> float:
    """Open PnL as a fraction of equity.

    `positions` maps symbol -> (signed_qty, mark_minus_avg_cost_per_share).
    """
    if equity <= 0:
        raise ValueError("equity must be positive")
    return sum(qty * move for qty, move in positions.values()) / equity


def should_flatten_basket(pnl_frac: float) -> bool:
    return pnl_frac <= BASKET_STOP


def leg_adverse_move(side: str, entry_price: float, mark_price: float) -> float:
    """Fractional move against the leg; positive means losing."""
    if entry_price <= 0:
        raise ValueError("entry price must be positive")
    raw = mark_price / entry_price - 1.0
    return -raw if side == "buy" else raw


def should_exit_leg(side: str, entry_price: float, mark_price: float) -> bool:
    return leg_adverse_move(side, entry_price, mark_price) >= LEG_STOP


def mppm(split_returns: list[float], gamma: float = 10.0, periods: int = 252) -> float:
    """Annualized Manipulation-Proof Performance Measure, for reporting."""
    if not split_returns:
        raise ValueError("need at least one split")
    if any(1.0 + r <= 0 for r in split_returns):
        return -100.0
    mean_g = sum((1.0 + r) ** (1.0 - gamma) for r in split_returns) / len(split_returns)
    return periods / (1.0 - gamma) * math.log(mean_g)
