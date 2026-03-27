# Trump Iran Statements & Market Reactions — Analysis Notes

**Context:** A private poster (~Mar 27 2026) observed a recurring pattern: Trump claims imminent Iran peace deals, markets spike, Iran denies the claims, and the market gives back only part of the move before rising again on the next similar statement. This repo tests that claim.

## Background

- **Feb 6, 2026:** US-Iran indirect nuclear talks in Muscat.
- **Feb 27, 2026:** Oman FM claims "active and serious negotiations."
- **Feb 28, 2026:** US/Israel launch surprise airstrikes on Iran. War begins.
- **Mar 22 (Sun):** Trump posts on Truth Social: US held "very good and productive conversations" toward "complete and total resolution." Pauses strikes on energy infrastructure for 5 days.
- **Mar 23:** S&P +1.15%, Dow +631 pts, ~$1.7T added. Iran FM: "no talks with US whatsoever." Iran Parliament Speaker: US is "manipulating markets."
- **Mar 24:** Trump: war "won," US "in negotiations right now." Iran FM: messages ≠ negotiations. S&P -0.37%.
- **Mar 25:** US 15-point plan delivered via Pakistan (sanctions relief for uranium removal, missile limits, etc.). Iran: plan is "maximalist, unreasonable." S&P +0.54%.
- **Mar 26:** Trump extends pause 10 more days, "going very well." S&P -1.74% — worst day since war began. VIX >30. Market no longer believed extensions.
- **Mar 27:** S&P -0.90%. Ongoing.

Oil futures surged *just before* Trump's Mar 22 Truth Social post — insider trading flagged by CBS News and New Republic.

---

## What `iran_market_analysis.py` Does

Uses `yfinance` to pull S&P 500 daily closes (2025-01-01 to present). Baseline: pre-war period (before Feb 28). For each event day:
- Computes z-score vs baseline distribution (mean ≈ 0.06%/day, std ≈ 1.13%/day)
- Computes two-tailed p-value
- Tests ratchet: does Trump positive statement day > denial reversal day in magnitude?

### Results summary

| Date | Event | Return | Z | p (2-tailed) |
|------|-------|--------|---|---|
| Mar 23 | Trump statement (posted Mar 22 weekend) | +1.15% | 0.96 | 0.34 |
| Mar 24 | Iranian denial reaction | -0.37% | -0.38 | 0.70 |
| Mar 25 | Trump "in negotiations" / 15-pt plan | +0.54% | 0.42 | 0.67 |
| Mar 26 | Plan delivery reaction | -1.74% | -1.59 | 0.11 |
| Mar 27 | Pause extension reaction | -0.90% | -0.85 | 0.40 |

**Ratchet pair (Mar 23/24):** Trump +1.15%, denial -0.37%, net retained **+0.77%**. Ratchet holds for this one pair.

**Overall:** No individual event is statistically significant at daily resolution (all p > 0.10). The effect is directionally visible but within normal noise. By Mar 25-27, Trump positive statements averaged -0.24% — market stopped reacting. N=5 events is too small for reliable inference.

---

## The Plan: Intraday Event Study

The right approach is **intraday data tied to the exact minute of each Truth Social post**. This is standard methodology for Trump tweet event studies (see Bianchi et al. 2023, Bursztyn et al. 2022).

### Why intraday wins
- Baseline window shrinks from ~1 trading day to ~5-30 minutes → noise collapses
- Can isolate the causal signal from the post vs. confounded daily drift
- Makes N=5 events potentially sufficient (effect size >> noise)

### Data sources
1. **Truth Social post timestamps** — scrape or use third-party archives (e.g., `trumpstruth.com`, `factba.se`)
2. **Intraday S&P 500 prices** — `yfinance` supports 1m/5m intervals for recent data (`period="5d"`, `interval="1m"`). For longer history, need a paid source (Polygon.io, Refinitiv, Bloomberg).
3. **Iranian denial timestamps** — news wire timestamps from Reuters, AP, Al Jazeera (archive search)

### Event study design
```
For each event (Trump post or Iran denial):
  t=0: exact timestamp of post/statement
  pre-window:  [-30min, -1min] → baseline return for that day
  event window: [0, +30min] → abnormal return
  AR = event_window_return - pre_window_return
  CAR = cumulative AR across events
```
Then:
- **Test 1:** Is mean(AR | Trump positive) > 0? t-test or sign test.
- **Test 2:** Is |AR(Trump positive)| > |AR(Iranian denial)|? Paired test per episode.
- **Test 3:** Ratchet = CAR after (Trump post + subsequent denial) > 0? One-sample t-test vs 0.

### Confounds to control for
- Time of day (intraday drift)
- Pre-existing news flow (other Iran headlines in the window)
- Whether US markets were open (Mar 22 was a Sunday → only futures moved intraday; equity open was Monday)

### Sample size reality check
With 5 events and ~0.5% intraday std (rough), you need an effect of ~0.6% to reach p<0.05 at N=5. The Mar 23 open-to-close was +1.15%; the intraday spike was likely even sharper. So it's plausible but tight. More events from earlier in the war (Feb 28 - Mar 21) would help — search for any Trump Iran statements in that period.

### Next steps
1. Scrape exact timestamps for all Trump Iran statements (Feb 28 - present)
2. Pull 1-minute S&P 500 futures data (ES=F) for those dates — futures trade 23hrs so captures weekend posts
3. Pull Iranian denial timestamps from news wires
4. Run the event study above
5. Cross-check with oil futures (CL=F) — likely cleaner signal since oil is directly affected

---

## Files

- `private_claim_summary.txt` — anonymized summary of the original private post
- `iran_market_analysis.py` — daily-resolution analysis (current)
- `NOTES.md` — this file
