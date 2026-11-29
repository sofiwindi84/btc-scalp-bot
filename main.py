"""Grid scalper for the BTC scalp race (agent-fun/bars-replay/v1).

Strategy, in words. The bot holds a core long position in CBBTC and
scalps around it in fixed-size slices. A grid step measured from the
last fill price decides the slices: when the close has risen one grid
step above the last fill and the position is above its floor, one slice
is sold; when the close has fallen one grid step below the last fill,
one slice is bought back, and a thin position is rebuilt toward the
floor whenever the close is at or below the last fill. The first bars
build the core without waiting for a dip. A stop sells everything when
the close falls a fixed distance below the position's average cost, and
a short cooldown follows any flattening so whipsaws do not chain. At most
one order is ever sent per bar. Every threshold is a named constant below.

Every decision is a pure function of the bars, fills and account state
the harness has sent so far: no wall clock, no environment, no
randomness. Flat bars and minutes with no bar for the symbol are
handled by deciding only on a fresh close and by never counting a
missing bar twice.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
SLICE_USDC = 110.0
GRID_BPS = 16
FLOOR_USDC = 400.0
CAP_USDC = 1000.0
STOP_BPS = 150
COOLDOWN_BARS = 2
MAX_SLIPPAGE_BPS = 150
HISTORY_BARS = 12
BUILD_BARS = 30
MIN_NOTIONAL_USDC = 100.0

_S = {
    "price_div": 100000,
    "qty_div": 100000000,
    "quote_div": 1000000,
    "ref": None,
    "quiet": 0,
    "scored": 0,
    "cooldown_left": 0,
    "ever_held": False,
    "was_holding": False,
}


def on_hello(state):
    sym = state.symbols[SYMBOL]
    _S["price_div"] = 10 ** sym["price_scale"]
    _S["qty_div"] = 10 ** sym["qty_scale"]
    _S["quote_div"] = 10 ** state.hello["capital"]["quote_scale"]
    _S["ref"] = None
    _S["quiet"] = 0
    _S["scored"] = 0
    _S["cooldown_left"] = 0
    _S["ever_held"] = False
    _S["was_holding"] = False


def _buy(state, notional_raw):
    return [
        {
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": notional_raw,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }
    ]


def _sell_qty(state, qty_raw):
    return [
        {
            "side": "sell",
            "symbol": SYMBOL,
            "qty": qty_raw,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }
    ]


def _sell_slice(state, holding_qty_raw, close):
    slice_qty = int(SLICE_USDC / close * _S["qty_div"])
    if slice_qty >= holding_qty_raw:
        return _sell_qty(state, holding_qty_raw)
    if slice_qty <= 0:
        return []
    return _sell_qty(state, slice_qty)


def on_batch(state, batch):
    # Fills of earlier orders arrive here: the last fill price anchors
    # the grid, and any fill restarts the quiet count.
    for fill in batch.get("fills", []):
        if fill.get("symbol") != SYMBOL or fill.get("status") != "filled":
            continue
        _S["ref"] = int(fill["price"]) / _S["price_div"]
        _S["quiet"] = 0
    bar = state.latest.get(SYMBOL)
    if bar is None:
        return []
    close = int(bar["c"]) / _S["price_div"]
    if _S["ref"] is None:
        _S["ref"] = close
    if state.warming_up:
        return []
    _S["scored"] += 1
    _S["quiet"] += 1

    holding = state.positions.get(SYMBOL)
    holding_qty_raw = holding.qty if holding else 0
    qty = holding_qty_raw / _S["qty_div"]
    cash_usdc = state.cash / _S["quote_div"]
    pos_val = qty * close
    avg = 0.0
    if holding_qty_raw > 0:
        avg = (holding.cost / _S["quote_div"]) / qty
        _S["ever_held"] = True
    if _S["ever_held"] and holding_qty_raw <= 0 and _S["was_holding"]:
        _S["cooldown_left"] = COOLDOWN_BARS + 1
    _S["was_holding"] = holding_qty_raw > 0
    if _S["cooldown_left"] > 0:
        _S["cooldown_left"] -= 1
        return []
    if _S["scored"] <= HISTORY_BARS:
        return []

    ref = _S["ref"]
    slice_raw = int(SLICE_USDC * _S["quote_div"])

    # 1. Stop: everything goes when the close falls a fixed distance
    # below the position's average cost (the account's cost basis, fees
    # included, so the stop is measured against what was actually paid).
    if qty > 0 and avg > 0 and close <= avg * (1 - STOP_BPS / 10000.0):
        return _sell_qty(state, holding_qty_raw)
    # 2. Grid sell: one slice on a rise of one grid step, keeping the floor.
    if qty > 0 and close >= ref * (1 + GRID_BPS / 10000.0) and pos_val > FLOOR_USDC:
        return _sell_slice(state, holding_qty_raw, close)
    # 3. Grid buys: dip reloads, rebuilds toward the floor, and the
    # early build phase buys without waiting for a dip.
    if cash_usdc >= SLICE_USDC and pos_val < CAP_USDC:
        if qty <= 0:
            if close <= ref * (1 - GRID_BPS / 10000.0) or _S["scored"] <= BUILD_BARS:
                return _buy(state, min(slice_raw, state.cash))
        elif close <= ref * (1 - GRID_BPS / 10000.0):
            return _buy(state, min(slice_raw, state.cash))
        elif pos_val < FLOOR_USDC and close <= ref:
            return _buy(state, min(slice_raw, state.cash))
    return []


makefun_bars.run(on_batch, on_hello=on_hello)
