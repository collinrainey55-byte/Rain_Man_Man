
import math
import datetime as dt

import streamlit as st
import yfinance as yf

HORIZONS = {"1d": 1, "1w": 5, "1m": 21}


def get_history_and_price(ticker: str, lookback_days: int = 90):
    end = dt.datetime.utcnow()
    start = end - dt.timedelta(days=lookback_days)
    data = yf.download(ticker, start=start, end=end)
    if data.empty:
        return None, None
    current_price = float(data["Close"][-1])
    return data, current_price


def estimate_historical_iv(data):
    if data is None or len(data) < 2:
        return None
    closes = data["Close"]
    returns = closes.pct_change().dropna()
    if len(returns) == 0:
        return None
    sigma_daily = returns.std()
    sigma_annual = sigma_daily * math.sqrt(252)
    return float(sigma_annual)


def compute_expected_move(price: float, iv_annual: float, days: int) -> float:
    return price * iv_annual * math.sqrt(days / 252)


def compute_quant_metrics(price: float, iv_annual: float, days: int) -> dict:
    em = compute_expected_move(price, iv_annual, days)
    low, high = price - em, price + em
    rel_move = em / price if price > 0 else 0
    quant_score = max(0.0, min(100.0, rel_move * 300.0))
    return {
        "expected_move": em,
        "range_low": low,
        "range_high": high,
        "quant_score": quant_score,
    }


def simple_sentiment_stub(horizon_key: str) -> dict:
    base = 50
    if horizon_key == "1d":
        base = 55
    elif horizon_key == "1w":
        base = 50
    elif horizon_key == "1m":
        base = 45
    return {
        "sentiment_score": base,
        "sentiment_summary": "Placeholder sentiment (no news API yet).",
    }


def combine_scores(quant_score, sentiment_score, w_quant=0.6, w_sent=0.4):
    return w_quant * quant_score + w_sent * sentiment_score


def choose_trade_for_horizon(horizon_key, price, quant_score, sentiment_score, combined_score):
    if combined_score < 45:
        return {
            "action": "none",
            "description": "No high-conviction trade. Consider waiting.",
        }
    if sentiment_score >= 50 and quant_score >= 50:
        return {
            "action": "bullish",
            "description": "Bullish bias. Consider a small long call or bullish stock position.",
        }
    if quant_score >= 60 and sentiment_score < 50:
        return {
            "action": "hedged_bullish",
            "description": "High volatility but weaker sentiment. Consider defined-risk strategies.",
        }
    if sentiment_score < 45 and quant_score >= 40:
        return {
            "action": "bearish",
            "description": "Bearish tilt. Consider protective puts or staying in cash.",
        }
    return {
        "action": "mild_bullish",
        "description": "Mildly positive setup. A small bullish position may be reasonable.",
    }


def pick_best_horizon(results: dict):
    if not results:
        return None, None
    best_key = max(results.keys(), key=lambda h: results[h]["combined_score"])
    return best_key, results[best_key]


def main():
    st.title("Rain_Man_Man – 1D / 1W / 1M Outlook (Auto-Fetch)")

    st.markdown(
        """
        Prototype:
        - Takes a ticker
        - Auto-fetches recent price history with yfinance
        - Uses 1D / 1W / 1M horizons
        - Computes simple expected moves and crude scores
        - Combines quant + stub sentiment into a basic recommendation
        """
    )

    st.header("Inputs")

    ticker = st.text_input("Ticker (e.g. PLBY, AAPL):", value="PLBY").upper().strip()

    max_premium = st.number_input(
        "Max premium you’d allocate for this idea ($)",
        min_value=10.0,
        value=100.0,
        step=10.0,
    )

    max_risk_pct = st.slider(
        "Max risk per trade (% of that premium)",
        min_value=1,
        max_value=20,
        value=5,
    )

    iv_mode = st.radio(
        "Volatility source",
        ["Auto: estimate from price history", "Manual IV %"],
        index=0,
    )

    manual_iv_pct = None
    if iv_mode == "Manual IV %":
        manual_iv_pct = st.number_input(
            "Manual annual IV (%)",
            min_value=1.0,
            max_value=500.0,
            value=100.0,
        )

    if st.button("Run analysis"):
        if not ticker:
            st.error("Please enter a ticker.")
            return

        hist, price = get_history_and_price(ticker)
        if hist is None:
            st.error("Could not load data for that ticker.")
            return

        st.write(f"Current price: **${price:.2f}**")

        if iv_mode == "Manual IV %\" and manual_iv_pct:
            iv_annual = manual_iv_pct / 100.0
            st.write(f"Using manual IV: {manual_iv_pct:.1f}%")
        else:
            est_iv = estimate_historical_iv(hist)
            if est_iv is None:
                iv_annual = 0.50
                st.warning("Could not estimate volatility; defaulting to 50%.")
            else:
                iv_annual = est_iv
            st.write(f"Using estimated IV: {iv_annual * 100:.1f}%")

        st.markdown("---")
        st.subheader("Per-horizon analysis")

        results = {}

        for horizon_key, days in HORIZONS.items():
            st.markdown(f"#### {horizon_key.upper()}")

            quant = compute_quant_metrics(price, iv_annual, days)
            sentiment = simple_sentiment_stub(horizon_key)
            combined_score = combine_scores(quant["quant_score"], sentiment["sentiment_score"])
            trade = choose_trade_for_horizon(
                horizon_key,
                price,
                quant["quant_score"],
                sentiment["sentiment_score"],
                combined_score,
            )

            results[horizon_key] = {
                "expected_move": quant["expected_move"],
                "range_low": quant["range_low"],
                "range_high": quant["range_high"],
                "quant_score": quant["quant_score"],
                "sentiment_score": sentiment["sentiment_score"],
                "sentiment_summary": sentiment["sentiment_summary"],
                "combined_score": combined_score,
                "trade": trade,
            }

            st.write(
                f"Expected move (±): **${quant['expected_move']:.2f}** "
                f"(Range: ${quant['range_low']:.2f} – ${quant['range_high']:.2f})"
            )
            st.write(f"Quant score: **{quant['quant_score']:.1f} / 100**")
            st.write(f"Sentiment score: **{sentiment['sentiment_score']:.1f} / 100**")
            st.write(f"Combined score: **{combined_score:.1f} / 100**")
            st.write(f"Idea: *{trade['description']}*")
            st.markdown("---")

        best_h, best = pick_best_horizon(results)
        if best_h is not None:
            st.subheader("Overall best horizon")
            st.write(
                f"Best horizon: **{best_h.upper()}** "
                f"(Combined score: {best['combined_score']:.1f} / 100)"
            )
            st.write(f"Suggested style: *{best['trade']['description']}*")
            st.write(
                f"Max premium: **${max_premium:.0f}**, "
                f"Max risk: **{max_risk_pct}%** of that."
            )
        else:
            st.write("No horizons evaluated.")


if __name__ == "__main__":
    main()
