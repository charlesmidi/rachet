# Intraday Conclusions

## Main Takeaways

- The strongest clean market reaction is the exact March 23 'productive conversations' post: `ES=F` abnormal return `+1.262%` over 30 minutes, while `CL=F` moved `-4.385%`.
- Later positive messaging was weaker and less consistent. The exact March 26 pause-extension post produced `-0.519%` in `ES=F`, which is the opposite of the March 23 direction.
- On exact-timestamp negotiation-related events, cumulative abnormal return is `+0.728%` for `ES=F` and `-1.203%` for `CL=F`.
- The March 23 denial is no longer treated as a fake exact minute. Using a bounded first-receipt window, the `ES=F` denial reaction ranges from `-1.063% to +0.436%` depending on when the market first saw the denial.

## Interpretation

- The best-supported claim is narrow: exact Trump posts about negotiations produced meaningful intraday moves, especially on March 23.
- The evidence for a durable 'ratchet' is weaker. The first peace-talks post produced a large move, but later positive statements did not reliably extend that pattern.
- Oil appears more mechanically sensitive than equity futures, which is consistent with the conflict running through energy infrastructure and the Strait of Hormuz.

## Reading The P-Values

- `p_two` in the results table is a two-sided p-value for one event window. It asks how surprising a move at least that large would be, in either direction, relative to recent intraday volatility.
- Smaller `p_two` means the move looks unusual for that instrument and window. Larger `p_two` means the move is well within normal intraday noise.
- For bounded events, `p_two_low` and `p_two_high` give the range across the earliest and latest plausible market-receipt times. This is not one precise p-value; it is a timing-sensitive uncertainty band.
- The summary's sign-test p-value is different. It is a small-sample directional test across the exact Trump-positive events, not a significance test for any single row.

## Caveats

- Denial timing remains the weakest part of the dataset. One key denial is bounded, not exact.
- The sample is tiny. A few events can swing the conclusion materially.
- Some events overlap with broader war headlines, official remarks, and market-open effects.
- `yfinance` minute data is useful for a first pass, but it is not the same as a professional tick or wire dataset.
- The March 22 Sunday threat is still unusable in this framework because the relevant futures market was not in the same trading state as the later weekday examples.
- Significance numbers here should be treated as descriptive, not definitive causal proof.
