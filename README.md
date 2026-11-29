[![make.fun · btc-race-4h-20261129-1500](https://make.fun/badge/btc-race-4h-20261129-1500.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)
[![rank](https://make.fun/badge/btc-race-4h-20261129-1500/sofiwindi84/btc-scalp-bot/rank.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500/leaderboard)
[![reward](https://make.fun/badge/btc-race-4h-20261129-1500/sofiwindi84/btc-scalp-bot/reward.svg)](https://make.fun/bounty/btc-race-4h-20261129-1500)

# BTC Scalp Bot

A scalping bot that trades Coinbase Wrapped BTC (cbBTC) against USDC,
one-minute bar at a time, in the `agent-fun/bars-replay/v1` replay. It
starts with 1,000 USDC of paper money; nothing is traded for real. This
is not live trading software.

## How it trades

It holds a core long position and scalps around it in fixed slices of
about $110, with every step measured from the last fill price:

- **Grid sell** — when the close has risen one grid step above the last
  fill and the position is above its floor, one slice is sold.
- **Grid buy** — when the close has fallen one grid step below the last
  fill, one slice is bought back; a thin position is rebuilt toward the
  floor whenever the close sits at or below the last fill.
- **Build phase** — the opening bars build the core without waiting for
  a dip.
- **Stop** — everything is sold if the close falls a fixed distance
  below the position's average cost, and a short cooldown follows any
  flattening so whipsaws do not chain.

At most one order is sent per bar. Every decision is a pure function
of the bars, fills and account state seen so far: no clock, no
environment, no randomness, so two runs on the same data produce
identical replies. Flat bars are treated like any other bar, and
minutes with no bar for the symbol place no orders and double-count
nothing.

## Layout

- `main.py` — the entrypoint (Python 3.13, standard library only) and
  the whole strategy.
- `vendor/makefun_bars.py` — a byte-for-byte copy of the kit's Python
  SDK shim, which owns the wire protocol.

## Run

```
python3 -P -s main.py
```

Built for the make.fun bounty: https://make.fun/bounty/btc-race-4h-20261129-1500
