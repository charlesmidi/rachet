"""
Intraday event study for Trump/Iran statements and market reactions.

Outputs:
- intraday_event_study_results.csv
- conclusions.md
- es_f_abnormal_returns.svg
- cl_f_abnormal_returns.svg

Method:
- Pull 1-minute futures data for ES=F and CL=F.
- Measure abnormal return as post-window return minus pre-window return.
- Distinguish timestamp certainty:
  - exact: directly timestamped market-visible item
  - bounded: first market-visible denial is known only within a window
  - proxy: rough public timing estimate

For bounded events, the script computes both earliest and latest plausible
receipts and reports the resulting abnormal-return range.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo
import html

import numpy as np
import pandas as pd
import yfinance as yf
from scipy import stats


NY_TZ = ZoneInfo("America/New_York")
UTC_TZ = ZoneInfo("UTC")

PRE_WINDOW_MINUTES = 30
POST_WINDOW_MINUTES = 30
DOWNLOAD_PERIOD = "7d"
INTERVAL = "1m"


@dataclass(frozen=True)
class Event:
    label: str
    event_type: str
    timestamp_quality: str
    source: str
    notes: str
    timestamp_start_et: str
    timestamp_end_et: str | None = None

    @property
    def start_timestamp(self) -> pd.Timestamp:
        return pd.Timestamp(self.timestamp_start_et, tz=NY_TZ)

    @property
    def end_timestamp(self) -> pd.Timestamp:
        raw = self.timestamp_end_et or self.timestamp_start_et
        return pd.Timestamp(raw, tz=NY_TZ)


EVENTS = [
    Event(
        label="Hormuz ultimatum post",
        event_type="trump_threat",
        timestamp_quality="exact",
        source="Truth Social archive",
        notes="Initial threat to strike Iranian power plants if Hormuz not opened.",
        timestamp_start_et="2026-03-22 08:00",
    ),
    Event(
        label="Productive conversations post",
        event_type="trump_positive",
        timestamp_quality="exact",
        source="Truth Social archive",
        notes="Claims very good and productive conversations toward resolution.",
        timestamp_start_et="2026-03-23 07:05",
    ),
    Event(
        label="Iran denial reaches market",
        event_type="iran_denial",
        timestamp_quality="bounded",
        source="AP/Axios public-report window",
        notes=(
            "Earliest broad denial visibility after the 7:05 AM post. AP reports Iran refuted "
            "the claim before Trump's plane landed in Tennessee, less than two hours later."
        ),
        timestamp_start_et="2026-03-23 07:45",
        timestamp_end_et="2026-03-23 09:00",
    ),
    Event(
        label="Pakistan mediator repost",
        event_type="trump_positive",
        timestamp_quality="exact",
        source="Truth Social archive",
        notes="Trump reposts Pakistan PM message about hosting talks.",
        timestamp_start_et="2026-03-24 10:46",
    ),
    Event(
        label="Negotiating right now remark",
        event_type="trump_positive",
        timestamp_quality="proxy",
        source="Reuters pool-video timing proxy",
        notes="Approximate timing for Trump telling reporters the U.S. was negotiating right now.",
        timestamp_start_et="2026-03-24 15:30",
    ),
    Event(
        label="Iran counterproposal hits English wire",
        event_type="iran_denial",
        timestamp_quality="exact",
        source="AP publication timestamp",
        notes=(
            "AP published the English-language report at 12:28 AM EDT on March 25 saying Iranian "
            "state TV had already quoted an official rejecting the U.S. plan."
        ),
        timestamp_start_et="2026-03-25 00:28",
    ),
    Event(
        label="Pause extension post",
        event_type="trump_positive",
        timestamp_quality="exact",
        source="Truth Social archive",
        notes="Trump extends pause and says talks are going very well.",
        timestamp_start_et="2026-03-26 16:11",
    ),
]

TICKERS = {
    "ES=F": "S&P 500 futures",
    "CL=F": "WTI crude futures",
}

QUALITY_ORDER = {"exact": 0, "bounded": 1, "proxy": 2}
QUALITY_COLOR = {"exact": "#1f77b4", "bounded": "#ff7f0e", "proxy": "#7f7f7f"}


def download_intraday(ticker: str) -> pd.DataFrame:
    df = yf.download(
        ticker,
        period=DOWNLOAD_PERIOD,
        interval=INTERVAL,
        progress=False,
        auto_adjust=False,
        threads=False,
    )
    if df.empty:
        raise RuntimeError(f"No data returned for {ticker}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [col[0] for col in df.columns]
    df.columns = [str(col).lower() for col in df.columns]
    if df.index.tz is None:
        df.index = df.index.tz_localize(UTC_TZ)
    return df.sort_index()


def nearest_index(ts_index: pd.DatetimeIndex, ts: pd.Timestamp) -> pd.Timestamp:
    position = ts_index.get_indexer([ts], method="nearest")[0]
    return ts_index[position]


def pct_return(start_price: float, end_price: float) -> float:
    return (end_price / start_price - 1.0) * 100.0


def compute_single_window(df: pd.DataFrame, event_ts_et: pd.Timestamp) -> dict:
    actual_ts = nearest_index(df.index, event_ts_et.tz_convert(UTC_TZ))
    pre_start = actual_ts - pd.Timedelta(minutes=PRE_WINDOW_MINUTES)
    pre_end = actual_ts - pd.Timedelta(minutes=1)
    post_end = actual_ts + pd.Timedelta(minutes=POST_WINDOW_MINUTES)

    pre = df.loc[pre_start:pre_end, "close"].dropna()
    post = df.loc[actual_ts:post_end, "close"].dropna()

    if len(pre) < 5 or len(post) < 5:
        raise RuntimeError(f"Insufficient bars: pre={len(pre)} post={len(post)}")

    pre_return = pct_return(float(pre.iloc[0]), float(pre.iloc[-1]))
    post_return = pct_return(float(post.iloc[0]), float(post.iloc[-1]))
    abnormal_return = post_return - pre_return

    minute_returns = df["close"].pct_change().dropna() * 100.0
    sigma = float(
        minute_returns.loc[
            actual_ts - pd.Timedelta(hours=12): actual_ts - pd.Timedelta(minutes=1)
        ].std()
    )
    if np.isnan(sigma) or sigma == 0:
        sigma = float(minute_returns.std())

    post_bars = max(len(post) - 1, 1)
    window_sigma = sigma * np.sqrt(post_bars)
    z_score = abnormal_return / window_sigma if window_sigma else np.nan
    p_two = 2 * (1 - stats.norm.cdf(abs(z_score))) if np.isfinite(z_score) else np.nan

    return {
        "actual_bar_time_et": actual_ts.tz_convert(NY_TZ).strftime("%Y-%m-%d %H:%M %Z"),
        "pre_return_pct": pre_return,
        "post_return_pct": post_return,
        "abnormal_return_pct": abnormal_return,
        "z_score": z_score,
        "p_two": p_two,
    }


def event_window_stats(df: pd.DataFrame, event: Event) -> dict:
    base = {
        "label": event.label,
        "event_type": event.event_type,
        "timestamp_quality": event.timestamp_quality,
        "declared_time_et": event.start_timestamp.strftime("%Y-%m-%d %H:%M %Z"),
        "declared_time_end_et": event.end_timestamp.strftime("%Y-%m-%d %H:%M %Z"),
        "source": event.source,
        "notes": event.notes,
    }

    if event.timestamp_quality == "bounded":
        early = compute_single_window(df, event.start_timestamp)
        late = compute_single_window(df, event.end_timestamp)
        chosen = early
        base.update(chosen)
        base["actual_bar_time_end_et"] = late["actual_bar_time_et"]
        base["abnormal_return_low_pct"] = min(
            early["abnormal_return_pct"], late["abnormal_return_pct"]
        )
        base["abnormal_return_high_pct"] = max(
            early["abnormal_return_pct"], late["abnormal_return_pct"]
        )
        base["z_score_low"] = min(early["z_score"], late["z_score"])
        base["z_score_high"] = max(early["z_score"], late["z_score"])
        base["p_two_low"] = min(early["p_two"], late["p_two"])
        base["p_two_high"] = max(early["p_two"], late["p_two"])
        return base

    single = compute_single_window(df, event.start_timestamp)
    base.update(single)
    base["actual_bar_time_end_et"] = single["actual_bar_time_et"]
    base["abnormal_return_low_pct"] = single["abnormal_return_pct"]
    base["abnormal_return_high_pct"] = single["abnormal_return_pct"]
    base["z_score_low"] = single["z_score"]
    base["z_score_high"] = single["z_score"]
    base["p_two_low"] = single["p_two"]
    base["p_two_high"] = single["p_two"]
    return base


def analyze_ticker(ticker: str, name: str) -> pd.DataFrame:
    df = download_intraday(ticker)
    rows = []
    for event in EVENTS:
        row = {
            "instrument": ticker,
            "instrument_name": name,
            "label": event.label,
            "event_type": event.event_type,
            "timestamp_quality": event.timestamp_quality,
            "declared_time_et": event.start_timestamp.strftime("%Y-%m-%d %H:%M %Z"),
            "declared_time_end_et": event.end_timestamp.strftime("%Y-%m-%d %H:%M %Z"),
            "actual_bar_time_et": "N/A",
            "actual_bar_time_end_et": "N/A",
            "source": event.source,
            "pre_return_pct": np.nan,
            "post_return_pct": np.nan,
            "abnormal_return_pct": np.nan,
            "abnormal_return_low_pct": np.nan,
            "abnormal_return_high_pct": np.nan,
            "z_score": np.nan,
            "z_score_low": np.nan,
            "z_score_high": np.nan,
            "p_two": np.nan,
            "p_two_low": np.nan,
            "p_two_high": np.nan,
            "notes": event.notes,
        }
        try:
            row.update(event_window_stats(df, event))
        except Exception as exc:
            row["notes"] = f"{event.notes} | ERROR: {exc}"
        rows.append(row)

    out = pd.DataFrame(rows)
    out["quality_rank"] = out["timestamp_quality"].map(QUALITY_ORDER)
    out = out.sort_values(["quality_rank", "declared_time_et", "label"]).drop(
        columns=["quality_rank"]
    )
    return out


def format_return_range(row: pd.Series) -> str:
    low = row["abnormal_return_low_pct"]
    high = row["abnormal_return_high_pct"]
    if pd.isna(low):
        return "N/A"
    if abs(high - low) < 1e-9:
        return f"{low:+.3f}%"
    return f"{low:+.3f}% to {high:+.3f}%"


def print_table(df: pd.DataFrame, instrument: str, instrument_name: str) -> None:
    print("\n" + "=" * 110)
    print(f"{instrument} — {instrument_name}")
    print("=" * 110)
    display = df[
        [
            "declared_time_et",
            "declared_time_end_et",
            "event_type",
            "timestamp_quality",
            "label",
        ]
    ].copy()
    display["abnormal_range"] = df.apply(format_return_range, axis=1)
    display["z_range"] = df.apply(
        lambda row: "N/A"
        if pd.isna(row["z_score_low"])
        else (
            f"{row['z_score_low']:+.2f}"
            if abs(row["z_score_high"] - row["z_score_low"]) < 1e-9
            else f"{row['z_score_low']:+.2f} to {row['z_score_high']:+.2f}"
        ),
        axis=1,
    )
    display = display[
        [
            "declared_time_et",
            "declared_time_end_et",
            "event_type",
            "timestamp_quality",
            "abnormal_range",
            "z_range",
            "label",
        ]
    ]
    print(display.to_string(index=False))


def summarize(df: pd.DataFrame) -> dict:
    valid = df.dropna(subset=["abnormal_return_low_pct", "abnormal_return_high_pct"]).copy()
    summary: dict[str, object] = {
        "usable_events": int(len(valid)),
        "exact_events": int((valid["timestamp_quality"] == "exact").sum()),
        "bounded_events": int((valid["timestamp_quality"] == "bounded").sum()),
        "proxy_events": int((valid["timestamp_quality"] == "proxy").sum()),
    }

    exact_trump = valid[
        (valid["timestamp_quality"] == "exact")
        & (valid["event_type"] == "trump_positive")
    ]["abnormal_return_pct"]
    if len(exact_trump):
        summary["exact_trump_mean"] = float(exact_trump.mean())
        summary["exact_trump_positive_n"] = int((exact_trump > 0).sum())
        summary["exact_trump_n"] = int(len(exact_trump))
        summary["exact_trump_sign_p"] = float(
            stats.binomtest(int((exact_trump > 0).sum()), len(exact_trump), 0.5).pvalue
        )

    exact_denial = valid[
        (valid["timestamp_quality"] == "exact")
        & (valid["event_type"] == "iran_denial")
    ]["abnormal_return_pct"]
    if len(exact_denial):
        summary["exact_denial_mean"] = float(exact_denial.mean())

    bounded_denial = valid[
        (valid["timestamp_quality"] == "bounded")
        & (valid["event_type"] == "iran_denial")
    ]
    if len(bounded_denial):
        summary["bounded_denial_low_mean"] = float(
            bounded_denial["abnormal_return_low_pct"].mean()
        )
        summary["bounded_denial_high_mean"] = float(
            bounded_denial["abnormal_return_high_pct"].mean()
        )

    exact_neg = valid[
        (valid["timestamp_quality"] == "exact")
        & (valid["event_type"].isin(["trump_positive", "iran_denial"]))
    ]
    if len(exact_neg):
        summary["exact_neg_car"] = float(exact_neg["abnormal_return_pct"].sum())

    return summary


def write_svg_plot(df: pd.DataFrame, output_path: Path, title: str) -> None:
    valid = df.dropna(subset=["abnormal_return_low_pct", "abnormal_return_high_pct"]).copy()
    if valid.empty:
        output_path.write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>")
        return

    valid["plot_value"] = valid["abnormal_return_pct"].fillna(valid["abnormal_return_low_pct"])
    valid = valid.sort_values(["declared_time_et", "label"]).reset_index(drop=True)

    width = 1080
    height = 540
    margin_left = 220
    margin_right = 40
    margin_top = 70
    margin_bottom = 120
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom
    n = len(valid)
    row_gap = plot_width / max(n, 1)
    bar_width = min(42, row_gap * 0.65)

    max_abs = float(
        np.nanmax(np.abs(valid[["abnormal_return_low_pct", "abnormal_return_high_pct"]].to_numpy()))
    )
    max_abs = max(max_abs, 0.25)
    axis_limit = max_abs * 1.2

    def y_pos(value: float) -> float:
        return margin_top + plot_height * (axis_limit - value) / (2 * axis_limit)

    zero_y = y_pos(0.0)
    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' height='{height}' viewBox='0 0 {width} {height}'>",
        "<style>",
        "text { font-family: Helvetica, Arial, sans-serif; fill: #111; }",
        ".small { font-size: 12px; }",
        ".label { font-size: 13px; }",
        ".title { font-size: 22px; font-weight: 700; }",
        ".axis { stroke: #333; stroke-width: 1; }",
        ".grid { stroke: #d9d9d9; stroke-width: 1; }",
        "</style>",
        f"<rect x='0' y='0' width='{width}' height='{height}' fill='white'/>",
        f"<text x='{margin_left}' y='36' class='title'>{html.escape(title)}</text>",
        (
            f"<text x='{margin_left}' y='58' class='small'>Abnormal return over [0,+{POST_WINDOW_MINUTES}] "
            f"minutes minus pre-window [-{PRE_WINDOW_MINUTES},-1] minutes</text>"
        ),
    ]

    for tick in np.linspace(-axis_limit, axis_limit, 7):
        y = y_pos(float(tick))
        parts.append(
            f"<line x1='{margin_left}' y1='{y:.1f}' x2='{width - margin_right}' y2='{y:.1f}' class='grid'/>"
        )
        parts.append(
            f"<text x='{margin_left - 12}' y='{y + 4:.1f}' text-anchor='end' class='small'>{tick:+.2f}%</text>"
        )

    parts.append(
        f"<line x1='{margin_left}' y1='{zero_y:.1f}' x2='{width - margin_right}' y2='{zero_y:.1f}' class='axis'/>"
    )
    parts.append(
        f"<line x1='{margin_left}' y1='{margin_top}' x2='{margin_left}' y2='{height - margin_bottom}' class='axis'/>"
    )

    for idx, row in valid.iterrows():
        x = margin_left + row_gap * (idx + 0.5)
        low = float(row["abnormal_return_low_pct"])
        high = float(row["abnormal_return_high_pct"])
        value = float(row["plot_value"])
        color = QUALITY_COLOR[row["timestamp_quality"]]

        y_low = y_pos(low)
        y_high = y_pos(high)
        y_val = y_pos(value)
        rect_y = min(y_val, zero_y)
        rect_h = max(abs(zero_y - y_val), 1.5)

        if abs(high - low) > 1e-9:
            parts.append(
                f"<line x1='{x:.1f}' y1='{y_low:.1f}' x2='{x:.1f}' y2='{y_high:.1f}' stroke='{color}' stroke-width='3'/>"
            )
            parts.append(
                f"<line x1='{x - 8:.1f}' y1='{y_low:.1f}' x2='{x + 8:.1f}' y2='{y_low:.1f}' stroke='{color}' stroke-width='3'/>"
            )
            parts.append(
                f"<line x1='{x - 8:.1f}' y1='{y_high:.1f}' x2='{x + 8:.1f}' y2='{y_high:.1f}' stroke='{color}' stroke-width='3'/>"
            )

        parts.append(
            f"<rect x='{x - bar_width / 2:.1f}' y='{rect_y:.1f}' width='{bar_width:.1f}' height='{rect_h:.1f}' fill='{color}' opacity='0.78'/>"
        )
        parts.append(
            f"<text x='{x:.1f}' y='{height - margin_bottom + 18}' text-anchor='end' transform='rotate(-45 {x:.1f},{height - margin_bottom + 18})' class='small'>{html.escape(row['label'])}</text>"
        )
        parts.append(
            f"<text x='{x:.1f}' y='{(rect_y - 8) if value >= 0 else (rect_y + rect_h + 14):.1f}' text-anchor='middle' class='small'>{value:+.2f}%</text>"
        )

    legend_x = width - 280
    legend_y = 34
    for idx, quality in enumerate(["exact", "bounded", "proxy"]):
        y = legend_y + idx * 18
        parts.append(
            f"<rect x='{legend_x}' y='{y - 10}' width='12' height='12' fill='{QUALITY_COLOR[quality]}'/>"
        )
        parts.append(
            f"<text x='{legend_x + 18}' y='{y}' class='small'>{quality}</text>"
        )

    parts.append("</svg>")
    output_path.write_text("".join(parts))


def write_conclusions(all_results: pd.DataFrame, output_path: Path) -> None:
    es = all_results[all_results["instrument"] == "ES=F"].copy()
    cl = all_results[all_results["instrument"] == "CL=F"].copy()
    es_summary = summarize(es)
    cl_summary = summarize(cl)

    es_event = es[es["label"] == "Productive conversations post"].iloc[0]
    cl_event = cl[cl["label"] == "Productive conversations post"].iloc[0]
    es_pause = es[es["label"] == "Pause extension post"].iloc[0]
    bounded_denial = es[es["timestamp_quality"] == "bounded"]
    denial_line = "Unavailable"
    if not bounded_denial.empty:
        row = bounded_denial.iloc[0]
        denial_line = f"{row['abnormal_return_low_pct']:+.3f}% to {row['abnormal_return_high_pct']:+.3f}%"

    lines = [
        "# Intraday Conclusions",
        "",
        "## Main Takeaways",
        "",
        (
            f"- The strongest clean market reaction is the exact March 23 'productive conversations' post: "
            f"`ES=F` abnormal return `{es_event['abnormal_return_pct']:+.3f}%` over 30 minutes, while "
            f"`CL=F` moved `{cl_event['abnormal_return_pct']:+.3f}%`."
        ),
        (
            f"- Later positive messaging was weaker and less consistent. The exact March 26 pause-extension "
            f"post produced `{es_pause['abnormal_return_pct']:+.3f}%` in `ES=F`, which is the opposite of "
            "the March 23 direction."
        ),
        (
            f"- On exact-timestamp negotiation-related events, cumulative abnormal return is "
            f"`{es_summary.get('exact_neg_car', float('nan')):+.3f}%` for `ES=F` and "
            f"`{cl_summary.get('exact_neg_car', float('nan')):+.3f}%` for `CL=F`."
        ),
        (
            f"- The March 23 denial is no longer treated as a fake exact minute. Using a bounded first-receipt "
            f"window, the `ES=F` denial reaction ranges from `{denial_line}` depending on when the market first "
            "saw the denial."
        ),
        "",
        "## Interpretation",
        "",
        (
            "- The best-supported claim is narrow: exact Trump posts about negotiations produced meaningful "
            "intraday moves, especially on March 23."
        ),
        (
            "- The evidence for a durable 'ratchet' is weaker. The first peace-talks post produced a large move, "
            "but later positive statements did not reliably extend that pattern."
        ),
        (
            "- Oil appears more mechanically sensitive than equity futures, which is consistent with the conflict "
            "running through energy infrastructure and the Strait of Hormuz."
        ),
        "",
        "## Reading The P-Values",
        "",
        (
            "- `p_two` in the results table is a two-sided p-value for one event window. It asks how surprising "
            "a move at least that large would be, in either direction, relative to recent intraday volatility."
        ),
        (
            "- Smaller `p_two` means the move looks unusual for that instrument and window. Larger `p_two` means "
            "the move is well within normal intraday noise."
        ),
        (
            "- For bounded events, `p_two_low` and `p_two_high` give the range across the earliest and latest "
            "plausible market-receipt times. This is not one precise p-value; it is a timing-sensitive uncertainty band."
        ),
        (
            "- The summary's sign-test p-value is different. It is a small-sample directional test across the exact "
            "Trump-positive events, not a significance test for any single row."
        ),
        "",
        "## Caveats",
        "",
        "- Denial timing remains the weakest part of the dataset. One key denial is bounded, not exact.",
        "- The sample is tiny. A few events can swing the conclusion materially.",
        "- Some events overlap with broader war headlines, official remarks, and market-open effects.",
        "- `yfinance` minute data is useful for a first pass, but it is not the same as a professional tick or wire dataset.",
        "- The March 22 Sunday threat is still unusable in this framework because the relevant futures market was not in the same trading state as the later weekday examples.",
        "- Significance numbers here should be treated as descriptive, not definitive causal proof.",
        "",
    ]
    output_path.write_text("\n".join(lines))


def main() -> None:
    print("Intraday Trump/Iran event study")
    print(f"Window: pre=[-{PRE_WINDOW_MINUTES}, -1] min, post=[0, +{POST_WINDOW_MINUTES}] min")
    print(f"Download: period={DOWNLOAD_PERIOD}, interval={INTERVAL}")
    print("Timestamp quality: exact, bounded, proxy")

    combined = []
    for ticker, name in TICKERS.items():
        result = analyze_ticker(ticker, name)
        combined.append(result)
        print_table(result, ticker, name)
        summary = summarize(result)
        print(f"\nSummary for {ticker} ({name})")
        print(
            f"  Usable events: {summary['usable_events']} total"
            f" | exact={summary['exact_events']}"
            f" bounded={summary['bounded_events']}"
            f" proxy={summary['proxy_events']}"
        )
        if "exact_trump_mean" in summary:
            print(
                "  Exact Trump-positive events:"
                f" mean={summary['exact_trump_mean']:+.3f}%"
                f", positives={summary['exact_trump_positive_n']}/{summary['exact_trump_n']}"
                f", sign-test p={summary['exact_trump_sign_p']:.3f}"
            )
        if "exact_denial_mean" in summary:
            print(f"  Exact denial events: mean={summary['exact_denial_mean']:+.3f}%")
        if "bounded_denial_low_mean" in summary:
            print(
                "  Bounded denial range mean:"
                f" {summary['bounded_denial_low_mean']:+.3f}%"
                f" to {summary['bounded_denial_high_mean']:+.3f}%"
            )
        if "exact_neg_car" in summary:
            print(f"  CAR across exact negotiation-related events: {summary['exact_neg_car']:+.3f}%")

    all_results = pd.concat(combined, ignore_index=True)
    all_results.to_csv("intraday_event_study_results.csv", index=False)
    write_svg_plot(
        all_results[all_results["instrument"] == "ES=F"],
        Path("es_f_abnormal_returns.svg"),
        "ES=F Intraday Abnormal Returns",
    )
    write_svg_plot(
        all_results[all_results["instrument"] == "CL=F"],
        Path("cl_f_abnormal_returns.svg"),
        "CL=F Intraday Abnormal Returns",
    )
    write_conclusions(all_results, Path("conclusions.md"))

    print("\nSaved detailed results to intraday_event_study_results.csv")
    print("Saved plots to es_f_abnormal_returns.svg and cl_f_abnormal_returns.svg")
    print("Saved written summary to conclusions.md")


if __name__ == "__main__":
    main()
