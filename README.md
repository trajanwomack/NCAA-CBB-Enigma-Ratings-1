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

## Historical validation of team ratings

The historical replay uses the same 36 possession-weighted, no-recency fits on men's Division I games from the start of four seasons through Christmas. Each December 1–23 forecast of net efficiency is based on games completed before that game day. The main metric is absolute net margin error per 100 **realized** possessions with the same +5 home term at scoring time for every model. The replay also reports neutral games separately and repeats scoring with common home terms of 0 and 8.

The pooled December scores from 2022–23 through 2024–25 choose a setup. December 2025–26 is a separate, season-level holdout. The previously examined 2026–27 season is excluded from both. The [input notes](data/README.md#historical-validation-inputs) list the archive downloads and reproduction command.

The pooled development winner was **zero venue term during the rating fit, ridge 3, squared loss**. This is the same setup that produced the 9.95-point game-margin MAE in the separate 2026–27 test.

| Season | Games | Existing fitted-venue ratings | Historical winner |
| --- | ---: | ---: | ---: |
| 2022–23 | 849 | 14.10 | 13.73 |
| 2023–24 | 821 | 13.78 | 13.15 |
| 2024–25 | 789 | 14.21 | 13.66 |
| 2025–26 holdout | 804 | 14.42 | 13.87 |

The winning fit improved pooled development error from **14.03 to 13.51** and held-out error from **14.42 to 13.87**, in points per 100 possessions. It also improved on the existing fit under both alternate common scoring venue terms. On the holdout's 68 neutral games, it had **13.97** MAE versus **13.89** for the existing fit.

At the winning venue treatment, squared-loss ridge settings of **0, 1, 3, and 8** gave held-out MAEs of **14.51, 13.94, 13.87, and 14.65**. With ridge 3, Huber cutoffs of **15 and 25** gave **14.05 and 13.88**. Huber 25 was a near tie. The venue treatment drove most of the improvement relative to the existing fit.

See the [full grid by season](results/rating_variants_historical.csv), including the neutral subset and venue sensitivity checks.

Fitting venue jointly with ridge produced these November 30 home-court coefficients with squared loss. Units are points per 100 possessions.

| Season | Ridge 0 | Ridge 1 | Ridge 3 | Ridge 8 |
| --- | ---: | ---: | ---: | ---: |
| 2022–23 | 6.81 | 9.28 | 11.42 | 13.24 |
| 2023–24 | 5.77 | 8.92 | 11.55 | 13.71 |
| 2024–25 | 3.67 | 7.58 | 10.95 | 13.82 |
| 2025–26 | 3.74 | 7.57 | 11.05 | 14.11 |

In these opening schedules, the top quarter by November rating played roughly 78–84% of its non-neutral games at home. The bottom quarter played roughly 24–31% at home. The association helps explain why shrinking team strengths with an unpenalized venue coefficient can move more of the observed margin into the fitted venue term.

## Returning minutes and player-value priors

Both passes keep the validated no-recency team fit, squared loss, zero venue in the fit, and three-game ridge. The opening-week roster is frozen for each season after every team has completed its seven-day evidence window (November 16, 2025, or November 13, 2026). The source is the same for both evaluation seasons. This tests a roster prior available in mid-November.

- **Returning minutes** scales each previous-season team effect toward the Division I average in proportion to the fraction of prior minutes that returned. The denominator is all recorded minutes in the prior team's eligible games.
- **Player contributions** estimates each player's offensive and defensive effect jointly from the previous season's team efficiencies and player minutes. Game rows use the shares of both teams' minutes played by each athlete, and the player coefficients are regularized toward average. This uses whole-game box scores and minutes. Player effects are applied to the new team according to their shares of opening-week minutes. Players with no fitted prior-season value get average effects. The [individual estimates](results/player_contributions_2025-26.csv) are expressed per 100 possessions when on the court. The defensive column is an effect on points allowed.
- **50/50 blend** takes the simple average of those two priors. All variants update ratings from current box scores using the same ridge strength.

| Prior | Nov. 2025 (663) | Dec. 2025 (804) | Nov. 2026 (808) | Dec. 2026 (931) |
| --- | ---: | ---: | ---: | ---: |
| League-average | 14.82 | 13.87 | 15.19 | 14.36 |
| Returning minutes | 14.46 | 13.73 | 14.91 | **14.09** |
| Player contributions | **14.36** | **13.64** | **14.65** | 14.13 |
| 50/50 blend | 14.37 | 13.67 | 14.72 | 14.09 |

Scores are rolling margin MAE per 100 realized possessions. Every game uses ratings fitted before that day and the same evaluation venue term. November games begin at the roster lock. The player coefficients use only the completed previous season. The early November minutes affect estimated roles and require the opening-week lock. The two-season result leaves the incremental December value of player estimates uncertain.

Rebuild with `python evaluate_roster_priors.py`. Besides the historical replay inputs, place the SportsDataverse [2025](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_player_boxscores/player_box_2025.csv), [2026](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_player_boxscores/player_box_2026.csv) and [2027](https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_mens_college_basketball_player_boxscores/player_box_2027.csv) player box-score archives under `data/source/`.

[Validation by period and site](results/roster_prior_validation.csv) · [Team prior inputs](results/team_roster_priors_2026-27.csv) · [Returning-minutes ratings](results/team_ratings_returning_minutes.csv) · [Player-contribution ratings](results/team_ratings_player_contributions.csv)

## Player context for the validated rankings

The [no-venue team rankings](results/team_ratings_no_venue_fit.csv) use the 9.95 December game-margin setup: full-season results through December 23, no recency weighting, no venue term in the fit, squared loss, and three-game ridge around the league average. [Rankings with player context](results/team_ratings_player_support.csv) retain the same rank, offense, defense, and net values. They show which three players logged the most minutes, their combined share of player minutes, returning minutes, and the separate opening-rotation prior.

[Rotation-leader stats](results/team_player_support_details.csv) show current scoring, assists, rebounds, turnovers, steals, blocks, and true shooting in the same eligible Division I games. Each leader is selected by total minutes and per-game stats use games played. The player prior column comes from the previous season. Blank means no prior value was available. These columns describe who produced the team results and provide a roster cross-check. The score used to sort teams is the original adjusted net efficiency.

Run `python build_team_player_support.py` with the previously downloaded `data/source/player_box_2027.csv` and the roster-prior outputs.

## Experimental player influence on the team ratings

The [EvanMiya player methodology](https://blog.evanmiya.com/p/bayesian-performance-rating) uses box-score-informed priors and regularized adjusted plus-minus estimated from play-by-play. This experiment uses whole-game minutes from box scores to estimate an offensive and defensive effect for each player. A regression learned on the prior season translates individual shooting, scoring, rebounding, assists, turnovers, steals, and blocks into player priors. Current box-stat inputs use only earlier games, with small samples shrunk toward average. Returning players also carry an individual prior-season estimate.

The model estimates a team's offense and defense from the season-to-date minute shares of its players. Then it blends those estimates with the validated team-only ratings. For example, a 25% blend adds one quarter of the gap between the rotation estimate and the team-only estimate. The team-only fit and the backtest's game-conversion formula are the same as before.

| Player influence | Dec. 2025 efficiency MAE | Dec. 2026 efficiency MAE | Dec. 2025 game-margin MAE | Dec. 2026 game-margin MAE |
| ---: | ---: | ---: | ---: | ---: |
| 0% | 13.87 | 14.36 | 9.72 | 9.95 |
| 10% | 13.85 | 14.33 | 9.72 | 9.94 |
| 25% | 13.82 | 14.28 | 9.72 | 9.92 |
| 50% | 13.79 | 14.22 | 9.73 | 9.90 |

Efficiency MAE is points per 100 realized possessions. The game figures are points per game on the same existing margin test with a training-only pace and venue adjustment. December 2025 (804 games) selected the 50% weight by efficiency. December 2026 (931 games) was a later comparison. Team-only gap scaling between 1.00 and 1.15 selected 1.00 in 2025, and wider gaps alone worsened December 2026 game-margin MAE. The blend improved efficiency rating error in both samples. Its game-margin improvement was small this December and essentially flat in the earlier season.

Run `python evaluate_player_support.py` with the same archives as the roster-prior evaluation. [Experimental Christmas rankings](results/team_ratings_blended_player_support.csv) · [Weight and scaling comparison](results/player_support_validation.csv)

## Reproduce

```bash
python -m pip install -r requirements.txt
python rate_teams.py --evaluate-after 2026-11-30
python rate_teams.py --no-recency
```

The normalized input CSVs are included. The source downloads used by `build_snapshot.py` are listed in the [data notes](data/README.md).
