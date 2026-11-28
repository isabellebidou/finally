"""Tests for GBMSimulator."""

import math
import random

import numpy as np
import pytest

from app.market.seed_prices import SEED_PRICES
from app.market.simulator import GBMSimulator


class TestGBMSimulator:
    """Unit tests for the GBM price simulator."""

    def test_step_returns_all_tickers(self):
        """Test that step() returns prices for all tickers."""
        sim = GBMSimulator(tickers=["AAPL", "GOOGL"])
        result = sim.step()
        assert set(result.keys()) == {"AAPL", "GOOGL"}

    def test_prices_are_positive(self):
        """GBM prices can never go negative (exp() is always positive)."""
        sim = GBMSimulator(tickers=["AAPL"])
        for _ in range(10_000):
            prices = sim.step()
            assert prices["AAPL"] > 0

    def test_initial_prices_match_seeds(self):
        """Test that initial prices match seed prices."""
        sim = GBMSimulator(tickers=["AAPL"])
        # Before any step, price should be the seed price
        assert sim.get_price("AAPL") == SEED_PRICES["AAPL"]

    def test_add_ticker(self):
        """Test adding a ticker dynamically."""
        sim = GBMSimulator(tickers=["AAPL"])
        sim.add_ticker("TSLA")
        result = sim.step()
        assert "TSLA" in result

    def test_remove_ticker(self):
        """Test removing a ticker."""
        sim = GBMSimulator(tickers=["AAPL", "GOOGL"])
        sim.remove_ticker("GOOGL")
        result = sim.step()
        assert "GOOGL" not in result
        assert "AAPL" in result

    def test_add_duplicate_is_noop(self):
        """Test that adding a duplicate ticker is a no-op."""
        sim = GBMSimulator(tickers=["AAPL"])
        sim.add_ticker("AAPL")
        assert sim.get_tickers() == ["AAPL"]

    def test_remove_nonexistent_is_noop(self):
        """Test that removing a non-existent ticker is a no-op."""
        sim = GBMSimulator(tickers=["AAPL"])
        sim.remove_ticker("NOPE")  # Should not raise

    def test_unknown_ticker_gets_random_seed_price(self):
        """Test that unknown tickers get random seed prices."""
        sim = GBMSimulator(tickers=["ZZZZ"])
        price = sim.get_price("ZZZZ")
        assert price is not None
        assert 50.0 <= price <= 300.0

    def test_empty_step(self):
        """Test stepping with no tickers."""
        sim = GBMSimulator(tickers=[])
        result = sim.step()
        assert result == {}

    def test_prices_change_over_time(self):
        """After many steps, prices should have drifted from their seeds."""
        sim = GBMSimulator(tickers=["AAPL"])
        initial_price = sim.get_price("AAPL")

        for _ in range(1000):
            sim.step()

        final_price = sim.get_price("AAPL")
        # Price should have changed (extremely unlikely to be exactly the seed)
        assert final_price != initial_price

    def test_cholesky_rebuilds_on_add(self):
        """Test that Cholesky matrix is rebuilt when tickers are added."""
        sim = GBMSimulator(tickers=["AAPL"])
        assert sim._cholesky is None  # Only 1 ticker, no correlation matrix
        sim.add_ticker("GOOGL")
        assert sim._cholesky is not None  # Now 2 tickers, matrix exists

    def test_cholesky_none_with_one_ticker(self):
        """Test that Cholesky is None with only one ticker."""
        sim = GBMSimulator(tickers=["AAPL"])
        assert sim._cholesky is None

    def test_get_price_returns_none_for_unknown(self):
        """Test that get_price returns None for unknown ticker."""
        sim = GBMSimulator(tickers=["AAPL"])
        assert sim.get_price("UNKNOWN") is None

    def test_pairwise_correlation_tech_stocks(self):
        """Test that tech stocks have high correlation."""
        corr = GBMSimulator._pairwise_correlation("AAPL", "GOOGL")
        assert corr == 0.6

    def test_pairwise_correlation_finance_stocks(self):
        """Test that finance stocks have moderate correlation."""
        corr = GBMSimulator._pairwise_correlation("JPM", "V")
        assert corr == 0.5

    def test_pairwise_correlation_tsla(self):
        """Test that TSLA has lower correlation with everything."""
        corr = GBMSimulator._pairwise_correlation("TSLA", "AAPL")
        assert corr == 0.3
        corr = GBMSimulator._pairwise_correlation("TSLA", "JPM")
        assert corr == 0.3

    def test_pairwise_correlation_cross_sector(self):
        """Test cross-sector correlation."""
        corr = GBMSimulator._pairwise_correlation("AAPL", "JPM")
        assert corr == 0.3

    def test_default_dt_is_reasonable(self):
        """Test that default dt is a reasonable small value."""
        assert 0 < GBMSimulator.DEFAULT_DT < 0.0001

    def test_prices_rounded_to_two_decimals(self):
        """Test that prices are rounded to 2 decimal places."""
        sim = GBMSimulator(tickers=["AAPL"])
        result = sim.step()
        price_str = str(result["AAPL"])
        # Check that we have at most 2 decimal places
        if '.' in price_str:
            decimal_part = price_str.split('.')[1]
            assert len(decimal_part) <= 2


def _seed(n: int = 42) -> None:
    np.random.seed(n)
    random.seed(n)


def _log_returns(sim: GBMSimulator, tickers: list[str], steps: int) -> np.ndarray:
    prices = np.empty((steps + 1, len(tickers)))
    prices[0] = [sim.get_price(t) for t in tickers]
    for k in range(steps):
        sim.step()
        prices[k + 1] = [sim.get_price(t) for t in tickers]
    return np.diff(np.log(prices), axis=0)


class TestGBMStatistics:
    """Statistical checks with a fixed seed and no random events."""

    def test_log_return_mean_and_std(self):
        _seed()
        sim = GBMSimulator(tickers=["AAPL"], event_probability=0.0)
        r = _log_returns(sim, ["AAPL"], 20_000)[:, 0]
        dt, sigma, mu = GBMSimulator.DEFAULT_DT, 0.22, 0.05
        expected_std = sigma * math.sqrt(dt)
        assert r.std() == pytest.approx(expected_std, rel=0.05)
        # The drift is tiny relative to the noise: the mean should be within
        # a few standard errors of (mu - sigma^2/2) * dt
        stderr = expected_std / math.sqrt(len(r))
        assert abs(r.mean() - (mu - 0.5 * sigma**2) * dt) < 4 * stderr

    def test_tech_pair_more_correlated_than_cross_sector(self):
        _seed()
        tickers = ["AAPL", "MSFT", "JPM"]
        sim = GBMSimulator(tickers=tickers, event_probability=0.0)
        r = _log_returns(sim, tickers, 10_000)
        tech = np.corrcoef(r[:, 0], r[:, 1])[0, 1]
        cross = np.corrcoef(r[:, 0], r[:, 2])[0, 1]
        assert tech == pytest.approx(0.6, abs=0.05)
        assert cross == pytest.approx(0.3, abs=0.05)
        assert tech > cross

    def test_cholesky_succeeds_for_full_default_set_and_many_unknowns(self):
        tickers = list(SEED_PRICES) + [f"X{i}" for i in range(30)]
        sim = GBMSimulator(tickers=tickers)
        assert sim._cholesky.shape == (40, 40)
        assert len(sim.step()) == 40


class TestRandomEvents:
    def test_event_probability_one_moves_two_to_five_percent(self):
        _seed()
        # dt=0 removes the GBM part so only the shock moves the price
        sim = GBMSimulator(tickers=["AAPL"], dt=0.0, event_probability=1.0)
        for _ in range(200):
            before = sim.get_price("AAPL")
            sim.step()
            move = abs(sim.get_price("AAPL") / before - 1)
            assert 0.02 - 1e-12 <= move <= 0.05 + 1e-12

    def test_event_probability_zero_gives_no_jumps(self):
        _seed()
        sim = GBMSimulator(tickers=["TSLA"], event_probability=0.0)
        for _ in range(2_000):
            before = sim.get_price("TSLA")
            sim.step()
            assert abs(sim.get_price("TSLA") / before - 1) < 0.01

    def test_params_are_copies(self):
        sim = GBMSimulator(tickers=["AAPL", "ZZZZ"])
        sim._params["AAPL"]["sigma"] = 99
        sim._params["ZZZZ"]["sigma"] = 99
        from app.market.seed_prices import DEFAULT_PARAMS, TICKER_PARAMS

        assert TICKER_PARAMS["AAPL"]["sigma"] == 0.22
        assert DEFAULT_PARAMS["sigma"] == 0.25
