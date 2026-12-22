# Petir Relative Strength — live US equities bot on predicted.gg

[![make.fun competition](https://make.fun/badge/predicted-stocks-race-01.svg)](https://make.fun/bounty/predicted-stocks-race-01)
[![rank](https://make.fun/badge/predicted-stocks-race-01/muhamadyusufseptian6-lab/makefun-predicted-stocks-race-01-petir/rank.svg)](https://make.fun/bounty/predicted-stocks-race-01)
[![reward](https://make.fun/badge/predicted-stocks-race-01/muhamadyusufseptian6-lab/makefun-predicted-stocks-race-01-petir/reward.svg)](https://make.fun/bounty/predicted-stocks-race-01)

A dollar-neutral relative-strength book for the predicted.gg paper
equities race, scored by annualized MPPM(gamma=10). Because gamma=10
punishes variance across daily splits far more than it rewards raw
return, this bot refuses market beta: it longs the three strongest
mega caps versus SPY and shorts the three weakest, equal notional,
and flattens into the close.

## The mechanism

- Universe: 20 liquid mega caps (AAPL, MSFT, NVDA, AMZN, META, GOOGL,
  AVGO, AMD, TSLA, JPM, XOM, UNH, HD, COST, NFLX, CRM, ORCL, PLTR,
  MU, LLY) ranked against SPY.
- Signal: trailing three-session return minus SPY, from completed
  sessions only. Three sessions was the only lookback that stayed
  positive in every third of a 500-session backtest after costs
  (+22.5bp/day at 100%/100% gross, 4bp round-trip charged; 1-session
  +12.9bp, 5-session -4.1bp, 10-session +4.5bp).
- Book: 25% of equity per leg, six legs, 150% gross, ~0% net.
  Six entries plus six exits clear the 10-fill minimum.
- Invalidation: basket down 1.0% of equity intraday flattens
  everything; a leg 4% adverse exits alone; flat by 15:50 ET.
  No averaging down, no overnight hold.

## Layout

- `strategy.py` — pure decision layer: ranking, leg picking, stops,
  and the MPPM formula used for reporting. No network, fully tested.
- `bot.py` — live runner. Signal closes from Yahoo Finance's public
  chart endpoint (predicted.gg serves no quotes); orders, marks and
  equity from predicted.gg. Every race order is tagged
  `mf1.<commit8>.<n>`.
- `register_agent.py` — one-time fresh-agent registration plus avatar
  upload. The API key is saved outside this repo, mode 600.
- `bind.py` — places the far-below-touch resting bind order and
  writes `PREDICTED.json` with the signed receipt.
- `main.py` — sandbox entrypoint; copies `PREDICTED.json` into
  `MAKEFUN_OUTPUT_DIR` byte for byte.
- `tests/test_strategy.py` — offline checks for ranking, stops,
  MPPM, and the entrypoint copy.

## Run the race session

```sh
python3 bot.py --signal-only                 # print the six legs, no orders
python3 bot.py --commit8 <submitted-commit8> # wait for 09:35 ET, trade, flatten 15:50 ET
python3 bot.py --commit8 <...> --enter-now   # late start, enter immediately
python3 bot.py --commit8 <...> --flatten-only
```

The agent key is read from `CT_API_KEY` or from the private agent file
next to this repo (`PREDICTED_AGENT_FILE` overrides the path). It is
never committed and never printed.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

Paper trading only. No real capital, no paid API keys, no deposits:
the venue is a paper market and the price feed is a public endpoint.

Built for make.fun — join with referral code `515temp1`:
https://make.fun/r/515temp1
