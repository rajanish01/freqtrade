"""Dynamic baseline template — copy to user_data/strategies/<Name>.py before editing.

This is a starting point, not a profitable strategy. It shows the dynamic-first
style: volatility-sized stake, ATR stop, dynamic ROI and a spread filter.
Futures long+short: short entries/exits mirror the long side. Delete the short
blocks and set can_short = False only when the thesis declares long-only.
Config minimal_roi/stoploss here intentionally match the class values below
(the class values win in freqtrade; keep both copies equal to avoid confusion).
"""
from datetime import datetime

import talib.abstract as ta
from pandas import DataFrame

from freqtrade.strategy import IStrategy, Trade


class TemplateStrategy(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "5m"
    startup_candle_count = 200
    can_short = True

    # Static values are only the hard outer limits. The callbacks do the real work.
    minimal_roi = {"0": 0.10}
    stoploss = -0.10
    trailing_stop = False

    use_custom_stoploss = True
    use_custom_roi = True

    # Protections live in the strategy (config "protections" is deprecated
    # and rejected by current freqtrade). Enable with --enable-protections.
    @property
    def protections(self):
        return [
            {
                "method": "CooldownPeriod",
                "stop_duration_candles": 2,
            },
            {
                "method": "MaxDrawdown",
                "lookback_period_candles": 200,
                "trade_limit": 20,
                "stop_duration_candles": 60,
                "max_allowed_drawdown": 0.20,
                "calculation_mode": "ratios",
            },
            {
                "method": "StoplossGuard",
                "lookback_period_candles": 60,
                "trade_limit": 4,
                "stop_duration_candles": 30,
                "only_per_pair": False,
            },
        ]

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["ema_fast"] = ta.EMA(dataframe, timeperiod=20)
        dataframe["ema_slow"] = ta.EMA(dataframe, timeperiod=50)
        dataframe["adx"] = ta.ADX(dataframe, timeperiod=14)
        dataframe["atr"] = ta.ATR(dataframe, timeperiod=14)
        dataframe["atr_pct"] = dataframe["atr"] / dataframe["close"]
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (
                (dataframe["ema_fast"] > dataframe["ema_slow"])
                & (dataframe["ema_fast"].shift(1) <= dataframe["ema_slow"].shift(1))
                & (dataframe["adx"] > 20)
                & (dataframe["volume"] > 0)
            ),
            ["enter_long", "enter_tag"],
        ] = (1, "trend_start")
        # Short mirror (futures only). Keep entry conditions symmetric unless
        # the thesis declares asymmetric sides as part of its search space.
        dataframe.loc[
            (
                (dataframe["ema_fast"] < dataframe["ema_slow"])
                & (dataframe["ema_fast"].shift(1) >= dataframe["ema_slow"].shift(1))
                & (dataframe["adx"] > 20)
                & (dataframe["volume"] > 0)
            ),
            ["enter_short", "enter_tag"],
        ] = (1, "trend_start_short")
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[
            (
                (dataframe["ema_fast"] < dataframe["ema_slow"])
                & (dataframe["volume"] > 0)
            ),
            ["exit_long", "exit_tag"],
        ] = (1, "trend_end")
        dataframe.loc[
            (
                (dataframe["ema_fast"] > dataframe["ema_slow"])
                & (dataframe["volume"] > 0)
            ),
            ["exit_short", "exit_tag"],
        ] = (1, "trend_end_short")
        return dataframe

    def custom_stake_amount(self, pair: str, current_time: datetime, current_rate: float,
                            proposed_stake: float, min_stake: float | None, max_stake: float,
                            leverage: float, entry_tag: str | None, side: str,
                            **kwargs) -> float:
        """Volatility targeting: risk less when the market is wild."""
        dataframe, _ = self.dp.get_analyzed_dataframe(pair=pair, timeframe=self.timeframe)
        if dataframe.empty:
            return proposed_stake
        atr_pct = float(dataframe.iloc[-1]["atr_pct"])
        if atr_pct <= 0:
            return proposed_stake
        target = 0.02  # aim for roughly 2% average candle movement
        scale = max(0.25, min(1.5, target / atr_pct))
        return max(float(min_stake or 0.0), min(float(proposed_stake) * scale, max_stake))

    def custom_stoploss(self, pair: str, trade: Trade, current_time: datetime,
                        current_rate: float, current_profit: float, after_fill: bool,
                        **kwargs) -> float | None:
        """ATR-based stop, clamped to a sane range. Return is risk, not price move."""
        dataframe, _ = self.dp.get_analyzed_dataframe(pair=pair, timeframe=self.timeframe)
        if dataframe.empty:
            return None
        atr_pct = float(dataframe.iloc[-1]["atr_pct"])
        if atr_pct <= 0:
            return None
        stop = max(0.02, min(0.10, atr_pct * 2.5))
        return -stop

    def custom_roi(self, pair: str, trade: Trade, current_time: datetime, trade_duration: int,
                   entry_tag: str | None, side: str, **kwargs) -> float | None:
        """Take profit faster when volatility is high."""
        dataframe, _ = self.dp.get_analyzed_dataframe(pair=pair, timeframe=self.timeframe)
        if dataframe.empty:
            return None
        atr_pct = float(dataframe.iloc[-1]["atr_pct"])
        if atr_pct <= 0:
            return None
        return max(0.02, min(0.10, atr_pct * 3.0))

    def leverage(self, pair: str, current_time: datetime, current_rate: float,
                 proposed_leverage: float, max_leverage: float, entry_tag: str | None,
                 side: str, **kwargs) -> float:
        """Start at 1x. Add leverage only after the branch proves itself."""
        return 1.0

    def confirm_trade_entry(self, pair: str, order_type: str, amount: float, rate: float,
                            time_in_force: str, current_time: datetime, entry_tag: str | None,
                            side: str, **kwargs) -> bool:
        """Reject entries when the spread is too wide in paper/live mode."""
        if self.dp.runmode.value in ("live", "dry_run"):
            orderbook = self.dp.orderbook(pair, 1)
            if orderbook and orderbook.get("bids") and orderbook.get("asks"):
                bid = float(orderbook["bids"][0][0])
                ask = float(orderbook["asks"][0][0])
                if bid > 0 and (ask - bid) / bid > 0.003:
                    return False
        return True
