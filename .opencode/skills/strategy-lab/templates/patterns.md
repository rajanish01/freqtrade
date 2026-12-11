# Strategy patterns — copyable building blocks

Generic patterns for building strategies in this repo. Each pattern is a
starting point, not a proven edge. Verify callback names against
`docs/strategy-callbacks.md` and `docs/strategy-customization.md` in this
repo before first use — freqtrade APIs evolve.

## 1. Long + short signals (futures)

Mirror entry/exit conditions per side and tag them distinctly so
`backtesting-analysis` can separate them:

```python
# long entry (example): bullish cross with trend strength
dataframe.loc[
    (dataframe["ema_fast"] > dataframe["ema_slow"])
    & (dataframe["ema_fast"].shift(1) <= dataframe["ema_slow"].shift(1))
    & (dataframe["adx"] > 20)
    & (dataframe["volume"] > 0),
    ["enter_long", "enter_tag"],
] = (1, "trend_start")

# short entry: the exact mirror, its own tag
dataframe.loc[
    (dataframe["ema_fast"] < dataframe["ema_slow"])
    & (dataframe["ema_fast"].shift(1) >= dataframe["ema_slow"].shift(1))
    & (dataframe["adx"] > 20)
    & (dataframe["volume"] > 0),
    ["enter_short", "enter_tag"],
] = (1, "trend_start_short")
```

Rules:

- `can_short = True` in the strategy and `trading_mode: futures` in config.
- `custom_stoploss` returns a (negative) stoploss ratio for both sides;
  freqtrade applies direction by trade side. `custom_roi` returns a positive
  ROI fraction for both sides.
- Asymmetric long/short rules are a different thesis axis: declare them in
  `thesis.json` `space`, do not tune one side silently.
- Spot configs cannot short: remove short blocks and set `can_short = False`.

## 2. Funding-rate filter (perp futures)

Funding data is a separate candle type. Download it first
(`--candle-types futures funding_rate mark`, see toolbox §1), then merge it
shifted forward in time so a candle only sees funding already published:

```python
from freqtrade.strategy import merge_informative_pair

def populate_indicators(self, dataframe, metadata):
    funding = self.dp.get_pairdata(
        pair=metadata["pair"], timeframe=self.timeframe, candle_type="funding_rate"
    )
    if funding is not None and not funding.empty and "funding_rate" in funding.columns:
        informative = funding[["date", "funding_rate"]].rename(
            columns={"funding_rate": "fund"}
        )
        dataframe = merge_informative_pair(
            dataframe, informative, self.timeframe, self.timeframe, ffill=True
        )
    return dataframe
```

Rules:

- Missing funding data → perp backtests ignore funding fees and look
  optimistic. `lint.py` warns; the funding gate in `score.py` then stays
  unmeasured (hold, not pass).
- Funding-aware entries (fade extremes, avoid paying crowded side) are a
  thesis axis: declare thresholds/lookbacks in `thesis.json` `space`.

## 3. Higher-timeframe regime filter

Compute the regime on a higher timeframe and merge it down (shifted, so no
future candle leaks in):

```python
from freqtrade.strategy import merge_informative_pair

informative = self.dp.get_pairdata(pair=metadata["pair"], timeframe="1d")
informative["regime_up"] = informative["close"] > informative["close"].ewm(span=200).mean()
dataframe = merge_informative_pair(
    dataframe, informative, "1d", self.timeframe, ffill=True
)
# then use dataframe["regime_up_1d"] in entry conditions
```

`merge_informative_pair` shifts the informative timestamp forward; verify
column suffixes with `lookahead-analysis` on the first node that uses it.

## 4. Dynamic callbacks (the house style)

Prefer callbacks over static constants (skill rule 12):

- `custom_stoploss` — ATR-scaled stop, clamped to a sane range.
- `custom_roi` — profit target scaled by volatility/regime.
- `custom_stake_amount` — volatility-targeted stake within min/max bounds.
- `leverage` — 1.0 by default (skill rule 13); change only as its own node.
- `confirm_trade_entry` — spread/data-quality veto in live/dry-run modes.
- `protections` property — CooldownPeriod, StoplossGuard, MaxDrawdown.
  (Config-level `protections` are rejected by current freqtrade.)

Full signatures: `docs/strategy-callbacks.md`. Worked example:
`templates/strategy.example.py`.

## 5. Pair order (hidden variable)

Keep `pair_whitelist` sorted, always. Reordering changes which trade gets a
free slot. A reorder is its own tree node with its own backtest and note.
