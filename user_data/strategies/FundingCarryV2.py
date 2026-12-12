"""FundingCarryV2 - cross-sectional funding carry on a wide liquid-perp universe.

Thesis thesis-20261212-funding-carry-v2: the absolute funding level is a dead
signal after fees, but the dispersion *across* liquid perps is not. Each weekly
rebalance, rank the fourteen declared perps by their trailing mean funding and
hold the lowest-funding ones long and the highest-funding ones short at equal
or inverse-volatility notional. No absolute threshold, no price-extension
filter, no trailing stop.

Root node: 3-day funding lookback, 1-vs-1 selection, inverse-vol stake sizing,
1x leverage - the configuration of the only prior positive run of this idea
(thesis-20261210-cross-funding-carry, s003). Every later change is one tree node.

Construction notes versus the 5-pair ancestor:
- UNIVERSE widened to the 14 declared top-liquidity perps. Pair order is frozen
  at intake (alphabetical) and never changes - the tie-break in the stable
  sort is a hidden variable, so it must be stable.
- The cross-section only ranks pairs with a valid trailing funding mean at that
  timestamp. Pairs not yet listed (ARB from 2023-03, APT from 2022-10; the other
  twelve have funding history from 2021-01-01) get no fake zero in 2021-2022;
  ranking only among live peers keeps the early research window honest.
- The funding merge byproducts are dropped, so the compared dataframe has a
  deterministic column set. A pair with no funding history in the loaded range
  contributes no `fund_*`/`date_*` columns, and a varying column set crashes
  freqtrade's lookahead comparison ("Can only compare identically-labeled
  DataFrames") - a tooling crash, not a leak.
"""
from datetime import datetime, timedelta

import numpy as np
from pandas import DataFrame

from freqtrade.strategy import (
    BooleanParameter,
    IntParameter,
    IStrategy,
    Trade,
    merge_informative_pair,
)


class FundingCarryV2(IStrategy):
    INTERFACE_VERSION = 3

    timeframe = "1h"
    # Longest declared funding lookback is 14 days; a month of warm-up keeps
    # rolling means and 7-day volatility stable from the first tradeable bar.
    startup_candle_count = 720
    can_short = True
    process_only_new_candles = True

    # Hard outer limits only. There is no trailing stop and no custom exit.
    minimal_roi = {"0": 0.25}
    stoploss = -0.15
    trailing_stop = False
    use_custom_stoploss = False
    use_custom_roi = False
    use_exit_signal = True

    # Declared search axes (thesis.json -> space). The sieve overrides defaults.
    # Parameter set currently in the file follows the node being run: n001 uses
    # inverse_vol=True, n002 uses False (equal stakes). The tree records which
    # node each run belongs to; never run two nodes with the same file state.
    funding_lookback_days = IntParameter(3, 14, default=3, space="buy")
    selection = IntParameter(1, 2, default=1, space="buy")
    inverse_vol = BooleanParameter(default=False, space="buy")

    # Frozen universe. Sorted once; order is a hidden variable and never changes.
    UNIVERSE = (
        "ADA/USDT:USDT",
        "APT/USDT:USDT",
        "ARB/USDT:USDT",
        "AVAX/USDT:USDT",
        "BNB/USDT:USDT",
        "BTC/USDT:USDT",
        "DOT/USDT:USDT",
        "ETH/USDT:USDT",
        "FIL/USDT:USDT",
        "LINK/USDT:USDT",
        "LTC/USDT:USDT",
        "NEAR/USDT:USDT",
        "SOL/USDT:USDT",
        "XRP/USDT:USDT",
    )
    BASES = tuple(pair.split("/")[0].lower() for pair in UNIVERSE)

    @property
    def protections(self):
        return [
            {"method": "CooldownPeriod", "stop_duration_candles": 2},
            {
                "method": "StoplossGuard",
                "lookback_period_candles": 48,
                "trade_limit": 3,
                "stop_duration_candles": 24,
                "only_per_pair": False,
            },
            {
                "method": "MaxDrawdown",
                "lookback_period_candles": 200,
                "trade_limit": 20,
                "stop_duration_candles": 60,
                "max_allowed_drawdown": 0.20,
                "calculation_mode": "ratios",
            },
        ]

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        # Realized hourly volatility for dynamic stake sizing.
        dataframe["vol_7d"] = dataframe["close"].pct_change().rolling(168).std()

        lookback_hours = int(self.funding_lookback_days.value) * 24
        mean_columns = []
        for pair, base in zip(self.UNIVERSE, self.BASES):
            funding = self.dp.get_pair_dataframe(
                pair=pair, timeframe="1h", candle_type="funding_rate"
            )
            if funding is None or funding.empty or "funding_rate" not in funding.columns:
                # No funding data at all for this pair: column stays NaN so the
                # cross-section below drops it instead of ranking a fake zero.
                dataframe[f"mean_{base}"] = np.nan
                mean_columns.append(f"mean_{base}")
                continue
            # merge_informative_pair shifts the funding timestamp forward, so a
            # candle only sees funding that was already settled. Verified by
            # lookahead-analysis on every node.
            informative = funding[["date", "funding_rate"]].rename(
                columns={"funding_rate": "fund"}
            )
            dataframe = merge_informative_pair(
                dataframe,
                informative,
                self.timeframe,
                "1h",
                ffill=True,
                append_timeframe=False,
                suffix=base,
            )
            dataframe[f"mean_{base}"] = (
                dataframe[f"fund_{base}"]
                .rolling(window=lookback_hours, min_periods=lookback_hours)
                .mean()
            )
            mean_columns.append(f"mean_{base}")

        # Drop the merge byproducts. Their existence depends on whether funding
        # data exists for a pair in the loaded range: a pair that has not listed
        # yet contributes nothing, so `fund_<base>`/`date_<base>` appear only in
        # runs whose range covers its listing. freqtrade's lookahead-analysis
        # compares the full dataframe against the truncated one column by
        # column and raises "Can only compare identically-labeled DataFrames"
        # when the sets differ - a tooling crash, not a leak. Keeping the
        # compared dataframe free of these byproducts makes the column set
        # deterministic in every run.
        byproducts = [
            column
            for column in dataframe.columns
            if column.startswith("fund_") or column.startswith("date_")
        ]
        if byproducts:
            dataframe = dataframe.drop(columns=byproducts)

        # Cross-sectional rank of trailing funding, among pairs with valid data
        # only. Pairs without a funding history at this timestamp are pushed to
        # +inf by the sort (never selected, never counted), so the rank of a
        # live pair is its position among live peers. Stable sort breaks ties by
        # the frozen pair order, so the ranking is deterministic.
        means = dataframe[mean_columns].to_numpy(dtype=float)
        valid = np.isfinite(means)
        sort_key = np.where(valid, means, np.inf)
        order = np.argsort(sort_key, axis=1, kind="stable")
        own = self.BASES.index(metadata["pair"].split("/")[0].lower())

        # Position of this pair among the sorted row: how many valid peers rank
        # strictly below it (NaNs/+inf peers land after it).
        rank_pos = np.argmax(order == own, axis=1)
        own_valid = valid[:, own]
        live_count = valid.sum(axis=1)

        dataframe["rank_pos"] = rank_pos
        dataframe["peer_count"] = live_count
        # A cross-section thinner than 2x the selection cannot fill both legs
        # (and with a single live peer the same pair would be flagged long and
        # short); treat it as no signal rather than a one-sided accident.
        dataframe["has_signal"] = own_valid & (live_count >= 2 * int(self.selection.value))

        count = int(self.selection.value)
        dataframe["is_long"] = (
            dataframe["has_signal"] & (dataframe["rank_pos"] < count)
        )
        dataframe["is_short"] = (
            dataframe["has_signal"]
            & (dataframe["rank_pos"] >= dataframe["peer_count"] - count)
        )

        # Weekly rebalance on Monday 00:00 UTC.
        date = dataframe["date"].dt
        dataframe["rebalance"] = (date.dayofweek == 0) & (date.hour == 0)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        ready = dataframe["rebalance"] & (dataframe["volume"] > 0)
        dataframe.loc[
            ready & dataframe["is_long"],
            ["enter_long", "enter_tag"],
        ] = (1, "low_funding_long")
        dataframe.loc[
            ready & dataframe["is_short"],
            ["enter_short", "enter_tag"],
        ] = (1, "high_funding_short")
        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        # No row exit signals: Freqtrade blocks an entry when an exit signal is
        # set on the same candle. The weekly exit lives in custom_exit instead.
        return dataframe

    def custom_exit(
        self,
        pair: str,
        trade: Trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        **kwargs,
    ) -> str | None:
        """Close a trade at the weekly rebalance, then re-enter on its signal."""
        if current_time.weekday() != 0 or current_time.hour != 0 or current_time.minute != 0:
            return None
        if current_time - trade.open_date < timedelta(hours=23):
            return None
        return "weekly_rebalance"

    def custom_stake_amount(
        self,
        pair: str,
        current_time: datetime,
        proposed_stake: float,
        min_stake: float | None,
        max_stake: float,
        leverage: float,
        entry_tag: str | None,
        side: str,
        **kwargs,
    ) -> float:
        """Risk less when realized volatility is high, if inverse-vol is on."""
        if not self.inverse_vol.value:
            return proposed_stake
        dataframe, _ = self.dp.get_analyzed_dataframe(pair=pair, timeframe=self.timeframe)
        if dataframe.empty or "vol_7d" not in dataframe.columns:
            return proposed_stake
        vol = float(dataframe.iloc[-1]["vol_7d"])
        if not np.isfinite(vol) or vol <= 0:
            return proposed_stake
        target = 0.025
        scale = max(0.5, min(1.5, target / vol))
        return max(float(min_stake or 0.0), min(float(proposed_stake) * scale, max_stake))

    def leverage(
        self,
        pair: str,
        current_time: datetime,
        proposed_leverage: float,
        max_leverage: float,
        entry_tag: str,
        side: str,
        **kwargs,
    ) -> float:
        return 1.0

    def confirm_trade_entry(
        self,
        pair: str,
        order_type: str,
        amount: float,
        rate: float,
        time_in_force: str,
        current_time: datetime,
        entry_tag: str,
        side: str,
        **kwargs,
    ) -> bool:
        """Reject wide spreads in paper/live mode; backtests are unaffected."""
        if self.dp.runmode.value in ("live", "dry_run"):
            orderbook = self.dp.orderbook(pair, 1)
            if orderbook and orderbook.get("bids") and orderbook.get("asks"):
                bid = float(orderbook["bids"][0][0])
                ask = float(orderbook["asks"][0][0])
                if bid > 0 and (ask - bid) / bid > 0.003:
                    return False
        return True