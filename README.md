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

## Reproduce

```bash
python -m pip install -r requirements.txt
python rate_teams.py --evaluate-after 2026-11-30
python rate_teams.py --no-recency
```

The normalized input CSVs are included. The source downloads used by `build_snapshot.py` are listed in the [data notes](data/README.md).
