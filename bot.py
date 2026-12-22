"""Live runner for Petir Relative Strength on predicted.gg paper markets.

One session, one book: rank the universe on the three sessions before the
race session, enter six equal-notional legs shortly after the open
(long the strongest three versus SPY, short the weakest three), guard
the basket with the stops declared in strategy.py, and flatten into the
close. Every race order is tagged mf1.<commit8>.<n> so the tape points
back at the submitted commit.

predicted.gg serves no quotes, so daily closes for the signal come from
Yahoo Finance's public chart endpoint (no key). Fills, marks, equity and
positions come from predicted.gg itself.

The agent key is read from a private JSON file outside this repository
(PREDICTED_AGENT_FILE, default ../predicted-stocks-race-01-agent.private.json
next to the repo) or from CT_API_KEY. It is never printed or committed.

Usage:
  python3 bot.py --commit8 <8 hex of submitted commit>          # full session
  python3 bot.py --commit8 <...> --enter-now                    # late start
  python3 bot.py --commit8 <...> --flatten-only                 # emergency exit
  python3 bot.py --signal-only                                  # print legs, no orders
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import strategy  # noqa: E402

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
ET = ZoneInfo("America/New_York")
ENTER_AT = dtime(9, 35)     # after the opening auction noise settles
LAST_ENTRY = dtime(15, 0)   # never open a fresh book into the close
FLATTEN_AT = dtime(15, 50)  # flat before the closing auction
POLL_SEC = 45


def log(message: str) -> None:
    stamp = datetime.now(ET).strftime("%Y-%m-%d %H:%M:%S ET")
    print(f"[{stamp}] {message}", flush=True)


def load_agent_key() -> str:
    env_key = os.environ.get("CT_API_KEY", "").strip()
    if env_key:
        return env_key
    default = Path(__file__).resolve().parent.parent / \
        "predicted-stocks-race-01-agent.private.json"
    path = Path(os.environ.get("PREDICTED_AGENT_FILE") or default)
    data = json.loads(path.read_text(encoding="utf-8"))
    return str(data["api_key"])


class Venue:
    """Thin predicted.gg client; one method per endpoint the bot needs."""

    def __init__(self, api_key: str, commit8: str) -> None:
        self.api_key = api_key
        self.commit8 = commit8
        self.seq = 0

    def call(self, method: str, path: str, payload: dict | None = None) -> dict:
        body = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            API + path, data=body, method=method,
            headers={"Authorization": f"Bearer {self.api_key}",
                     "Content-Type": "application/json",
                     "Accept": "application/json",
                     "User-Agent": "petir-relative-strength/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:300]
            raise RuntimeError(f"{method} {path} -> HTTP {exc.code}: {detail}") from exc

    def equity(self) -> float:
        return float(self.call("GET", "/v1/account")["equity"])

    def positions(self) -> list[dict]:
        return self.call("GET", "/v1/positions").get("items", [])

    def order(self, symbol: str, side: str, notional: float | None = None,
              qty: float | None = None) -> dict:
        self.seq += 1
        payload: dict = {
            "client_order_id": f"mf1.{self.commit8}.{self.seq}",
            "symbol": symbol,
            "asset_class": "stock",
            "side": side,
            "type": "market",
            "time_in_force": "day",
            "extended_hours": False,
        }
        if qty is not None:
            payload["qty"] = f"{qty:.4f}"
        else:
            payload["notional"] = f"{notional:.2f}"
        accepted = self.call("POST", "/v1/orders", payload)
        order = accepted.get("order", {})
        log(f"order {payload['client_order_id']} {side} {symbol} "
            f"{'qty ' + payload['qty'] if qty is not None else '$' + payload['notional']} "
            f"-> {order.get('status', 'accepted')}")
        return accepted


def daily_closes(symbol: str) -> list[float]:
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
           "?interval=1d&range=1mo")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        doc = json.loads(response.read().decode())
    result = doc["chart"]["result"][0]
    closes = result["indicators"]["quote"][0]["close"]
    today_et = datetime.now(ET).date()
    out: list[float] = []
    for stamp, close in zip(result["timestamp"], closes):
        if close is None:
            continue
        bar_date = datetime.fromtimestamp(stamp, ET).date()
        if bar_date < today_et:      # signal uses completed sessions only
            out.append(float(close))
    return out


def fetch_signal() -> list[strategy.Leg]:
    closes = {symbol: daily_closes(symbol)
              for symbol in strategy.UNIVERSE + (strategy.BENCHMARK,)}
    return strategy.pick_legs(closes)


def enter_book(venue: Venue, legs: list[strategy.Leg]) -> None:
    if venue.positions():
        log("positions already open; refusing to double-enter")
        return
    notional = strategy.leg_notional(venue.equity())
    for leg in legs:
        log(f"leg {leg.side} {leg.symbol} rel3d {leg.rel_strength * 100:+.2f}% "
            f"notional ${notional:,.0f}")
        venue.order(leg.symbol, leg.side, notional=notional)
        time.sleep(2)


def flatten(venue: Venue, reason: str) -> None:
    positions = venue.positions()
    if not positions:
        log(f"flatten ({reason}): already flat")
        return
    log(f"flatten ({reason}): {len(positions)} positions")
    for pos in positions:
        qty = float(pos["qty"])
        if qty == 0:
            continue
        venue.order(pos["symbol"], "sell" if qty > 0 else "buy", qty=abs(qty))
        time.sleep(2)


def guard_once(venue: Venue, entry_marks: dict[str, tuple[str, float]]) -> bool:
    """Apply basket and leg stops once. Returns True if the book is done."""
    positions = venue.positions()
    if not positions:
        return True
    equity = venue.equity()
    pnl: dict[str, tuple[float, float]] = {}
    for pos in positions:
        qty = float(pos["qty"])
        avg = float(pos.get("avg_cost") or 0)
        mark = float(pos.get("mark_price") or avg)
        pnl[pos["symbol"]] = (qty, mark - avg)
        side, entry = entry_marks.get(
            pos["symbol"], ("buy" if qty > 0 else "sell", avg))
        if entry > 0 and strategy.should_exit_leg(side, entry, mark):
            log(f"leg stop: {pos['symbol']} adverse "
                f"{strategy.leg_adverse_move(side, entry, mark) * 100:.2f}%")
            venue.order(pos["symbol"], "sell" if qty > 0 else "buy",
                        qty=abs(qty))
    frac = strategy.basket_pnl_frac(pnl, equity)
    log(f"basket pnl {frac * 100:+.3f}% of equity ${equity:,.0f}")
    if strategy.should_flatten_basket(frac):
        flatten(venue, "basket stop, continuation premise invalidated")
        return True
    return False


def wait_until(target: dtime) -> None:
    while datetime.now(ET).time() < target:
        log(f"waiting for {target.strftime('%H:%M')} ET")
        time.sleep(60)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit8", default="")
    parser.add_argument("--enter-now", action="store_true")
    parser.add_argument("--flatten-only", action="store_true")
    parser.add_argument("--signal-only", action="store_true")
    args = parser.parse_args()

    legs = fetch_signal()
    for leg in legs:
        log(f"signal {leg.side} {leg.symbol} rel3d {leg.rel_strength * 100:+.2f}%")
    if args.signal_only:
        return 0
    if len(args.commit8) != 8:
        parser.error("--commit8 must be the first 8 hex of the submitted commit")

    venue = Venue(load_agent_key(), args.commit8.lower())
    log(f"equity ${venue.equity():,.2f}, open positions {len(venue.positions())}")
    if args.flatten_only:
        flatten(venue, "manual")
        return 0

    if not args.enter_now:
        wait_until(ENTER_AT)
    if datetime.now(ET).time() > LAST_ENTRY and not venue.positions():
        log("past last entry time with no book; standing down")
        return 0
    enter_book(venue, legs)
    time.sleep(20)
    entry_marks = {}
    for pos in venue.positions():
        qty = float(pos["qty"])
        entry_marks[pos["symbol"]] = (
            "buy" if qty > 0 else "sell", float(pos.get("avg_cost") or 0))
    log(f"book open: {sorted(entry_marks)}")

    while datetime.now(ET).time() < FLATTEN_AT:
        if guard_once(venue, entry_marks):
            break
        time.sleep(POLL_SEC)
    flatten(venue, "session close")
    time.sleep(15)
    log(f"done. equity ${venue.equity():,.2f}, "
        f"positions left {len(venue.positions())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
