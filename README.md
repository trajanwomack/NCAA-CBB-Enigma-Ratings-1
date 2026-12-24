# CBB Model 1, Sprint 1

Weighted opponent-adjusted ratings for all 365 men's Division I teams through December 23, 2026. The fit uses 2,229 games between Division I teams with internally consistent box scores. [Recency-weighted rankings](results/team_ratings.csv) · [No-recency rankings](results/team_ratings_no_recency.csv) · [Data and sources](data/README.md)

## Christmas rankings with recency weighting

| Rank | Team | Adj. offense | Adj. defense | Adj. net |
| ---: | --- | ---: | ---: | ---: |
| 1 | Illinois | 131.75 | 97.66 | +34.09 |
| 2 | Vanderbilt | 119.83 | 94.07 | +25.76 |
| 3 | UCLA | 119.66 | 95.51 | +24.15 |
| 4 | Utah State | 123.02 | 99.33 | +23.69 |
| 5 | Houston | 117.78 | 94.18 | +23.60 |

Ratings are points per 100 possessions against average Division I competition on a neutral court. Lower adjusted defense is better. The overall ranking sorts teams by adjusted offense minus adjusted defense.

## Method

Each game provides two observations of points scored per 100 estimated possessions, one for each team. A weighted ridge regression fits an additive model with the national scoring baseline, the scoring team's offensive effect, the opposing team's defensive points-allowed effect, and a venue effect. A non-neutral game's home team gets half the estimated home-court margin added to its scoring rate and its visitor gets half subtracted. Neutral games receive zero venue adjustment.

Game weight is estimated possessions divided by the training-set average possessions, multiplied by 2 raised to the power of minus the game's age in days divided by 45. The 45-day half-life is a first-pass setting. The ridge penalty shrinks each offense and defense toward average with a weight of three average-sized, current games. Published model ratings use game box scores as inputs.

## Christmas rankings without recency weighting

This fit uses the same 2,229 games from November 1 through December 23, the same possession adjustment, and the same ridge penalty and venue model. Each game's weight is its estimated possessions divided by the sample average. The date contributes no weight.

| Rank | Team | Adj. offense | Adj. defense | Adj. net |
| ---: | --- | ---: | ---: | ---: |
| 1 | Illinois | 134.64 | 95.21 | +39.43 |
| 2 | Vanderbilt | 121.15 | 92.17 | +28.98 |
| 3 | Houston | 120.12 | 91.66 | +28.46 |
| 4 | UCLA | 120.97 | 93.91 | +27.06 |
| 5 | Utah State | 124.66 | 98.33 | +26.33 |

## Initial checks

The weighted fit estimated a scoring baseline of **107.06** and a home-court margin of **+8.93 per 100 possessions**, about **+6.3 points at 70 possessions**. The venue estimate comes from the games through December 23 and needs validation across longer samples.

A time-ordered check fit all three weighting options on 1,298 games through November 30 and evaluated scores on 931 games from December 1–23. All three used the same ridge penalty and converted efficiency margins to game margins with one pace estimate derived from the training games, 70.0 possessions rounded to one decimal. Margin MAE was **10.91** points with possession and recency weighting, **10.71** with possession weighting alone, and **10.73** with equal game weights. The holdout covers December games before the Christmas break.

## Day-by-day December backtest

For each game day from December 1 through 23, fit on eligible games completed through the prior date. Convert the rating difference and estimated venue effect to a margin using the mean possessions of the training games available that day. The frozen baseline uses both ratings and estimated pace through November 30 throughout December.

| Forecast | MAE, all 931 games | MAE, 824 matched games |
| --- | ---: | ---: |
| Frozen, no recency | 10.71 | 10.88 |
| Daily, no recency | **10.24** | **10.38** |
| Daily, 45-day recency | 10.46 | 10.62 |
| Market spread | | 9.26 |
| TeamRankings | | 9.37 |
| ESPN BPI | | 9.47 |
| Massey | | 9.66 |

All MAEs are in game points. The 824-game comparison uses the games with all four archived public forecasts. Games are matched by date and both final scores, with repeated matches confirming the team-name aliases. External forecasts and final scores are used for matching and evaluation only. The December test estimates performance of the rating method through Christmas. The final December 23 snapshot can be evaluated on subsequent games.

Run `python evaluate_daily.py` for the full slate. To reproduce the public comparison, download the [Prediction Tracker 2026–27 CSV](https://www.thepredictiontracker.com/ncaabb26.csv) and pass its path to `python evaluate_daily.py --tracker PATH`.

## Sprint 2: Sagarin-style margin correction

This experimental ranking adds a team margin correction to the no-recency efficiency model. Starting on the second game day, generate a baseline forecast using only prior dates. Fit **actual margin minus predicted margin** as the home team's correction minus the away team's correction. Every residual has equal weight regardless of date or pace. The ridge penalty is three game equivalents per team. Opening day's two games inform the efficiency model and lack in-season pregame forecasts for the correction.

The Christmas fit includes **2,229 games** in the efficiency model and **2,227 pregame residuals** in the correction. The published correction is in game points. The overall ranking converts it to points per 100 possessions at the snapshot's **69.57-possession reference pace** and adds it to the baseline net rating.

| Rank | Team | Corrected net per 100 |
| ---: | --- | ---: |
| 1 | Illinois | +60.80 |
| 2 | Houston | +40.85 |
| 3 | Vanderbilt | +40.14 |
| 4 | Texas | +39.79 |
| 5 | Arizona | +39.77 |

In the December daily backtest, the correction raised margin MAE from **10.24 to 10.69 points** across 931 games. On the common 824-game benchmark slate, it raised MAE from **10.38 to 10.74**. The uncorrected efficiency ranking remains the better-performing model on this split. Large positive corrections are possible when the team repeatedly beat early-season projections as the baseline was still learning its strength.

Run `python rank_sagarin.py` to reproduce the [corrected rankings](results/team_ratings_sagarin_adjusted.csv). Pass `--tracker PATH` to include the public forecasts for the matched games.

## Team-rating sensitivity tests

The 36 combinations cross three venue treatments (fit a home effect, fix it at zero, or fix it at +5 points per 100 possessions), four ridge strengths (0, 1, 3, or 8 game equivalents), and three losses (squared error or Huber with a cutoff of 15 or 25 points per 100 possessions). Huber limits each team's scoring-rate residual while keeping the ridge penalty quadratic. Every fit uses possession weights and no recency weighting.

For each test day, the model sees only earlier games. The primary score is net margin MAE per 100 possessions using realized possessions to measure the outcome. Every setup gets the same +5 venue term on non-neutral games at scoring time. This keeps changes to the rating fit distinct from changes to a forecast's venue term. Neutral-court MAE uses no venue term.

Model selection uses November 16–30. December 1–23 is a later check. This is one season, and the baseline's December performance had already been examined earlier in the project. The next independent check is a different season or games after Christmas.

| Setup | Nov. 16–30 (662 games) | Dec. 1–23 (931 games) | December neutral (92 games) |
| --- | ---: | ---: | ---: |
| Existing fit (estimated home court, ridge 3, squared) | 15.94 | 15.05 | 13.61 |
| Fit without home court, ridge 3, squared | 15.09 | 14.36 | 13.55 |
| Estimated home court, ridge 1, squared | 15.74 | 14.37 | 13.84 |
| Estimated home court, ridge 3, Huber 25 | 15.94 | 15.12 | 13.61 |
| November-selected fit (no home term, ridge 3, Huber 25) | **15.08** | **14.41** | **13.48** |

The selected combination improved over the existing fit by 0.64 points per 100 possessions in December. Removing the home term alone produced a slightly lower December error than the selected combination on the full slate. The neutral-site advantage for the selected combination was 0.14 points per 100 across 92 games. All models used the same evaluation venue term, so the findings concern how venue is handled **when fitting team ratings**. A zero venue coefficient in that fit says nothing by itself about the actual magnitude of home advantage.

Run `python evaluate_rating_variants.py` to reproduce the [comparison of all combinations](results/rating_variant_comparison.csv) and the [Christmas rankings for the November-selected setup](results/team_ratings_selected_variant.csv).

## Reproduce

```bash
python -m pip install -r requirements.txt
python rate_teams.py --evaluate-after 2026-11-30
python rate_teams.py --no-recency
```

The normalized input CSVs are included. The source downloads used by `build_snapshot.py` are listed in the [data notes](data/README.md).
