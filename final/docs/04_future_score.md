# Technical appendix · Step 4 · Future score

Code `src/04_future_score.py` · Parameters `config/sector.yaml` (section `future_score`) · Input `data/dataset_V6.csv` (Step 0), `outputs/tables/firm_map.csv` (`src/harmonize_firms.py`), `outputs/tables/present_scores.csv` (Step 3), PATSTAT on TIP · Output `outputs/tables/future_scores.csv`, `_all.csv`, `_evaluation.csv`, `outputs/figures/step4_precision_recall.png`, `step4_importance.png`

The future score asks which firms file today the inventions that will matter tomorrow. It is the x-axis of the Magic Quadrant ("completeness of vision"). New filings have no grants or citations yet, so they are scored only with what is known on the day they are published. The method is tutorial 5 (notebook 50) and the lecture *Predicting future value*, from the patent perspective. The kickoff asks for "your own algorithm on recent filings": ours is the notebook's supervised method, with its rule-based score alongside.

## How it works

1. **Families.** One row per published DOCDB family of V6 with an invention application. Its clock starts at the priority year (t0).
2. **Ingredients.** The 12 columns of notebook 50, all known when the family is first published (table below).
3. **Target.** The forward citations from other families within H = 3 years of the priority year. y = 1 if a family is strictly above the 80th percentile of its priority year and has at least one citation: a "highly cited" family.
4. **Groups by priority year.** History 2000–2010 · train 2011–2018 · test 2019–2022 · newest 2023–2025.
5. **Models.** The four classifiers of notebook 50 learn on the train years. On the test years they are compared on average precision, against two baselines and a random pick. The logistic regression is explained with SHAP values.
6. **Newest families.** The best model is retrained on train + test and gives each newest family the probability of becoming highly cited.
7. **Firms.** The predictions of each firm's newest families are aggregated (top 3). 100 = the average firm of the quadrant. The firms are the 10 of Step 3, and a firm with no newest family gets 0. The rule-based score of notebook 50 (section 5) is computed for the same firms.
8. **Preview.** Present (Step 3) against future, cut at the medians. The figure and the advice (target or partner) are Step 5.

| Ingredient | Column | Why it may anticipate value (notebook 50, 4) | Source |
|---|---|---|---|
| Team | `n_inventors`, `n_applicants`, `academic` | larger teams combine more knowledge; co-applicants share costs; universities bring science | |
| Family at publication | `family_size_pub`, `pct_pub` | the applicant pays for more countries only if it expects value; a PCT request buys time | Harhoff, Scherer & Vopel (2003) |
| Backward citations | `backward_pat` | how much prior art the invention builds on (search phase only) | |
| Closeness to science | `backward_npl` | it builds on non-patent literature, mostly papers | |
| Originality | `originality` | prior art from many fields: 1 − Σ s² over the cited patents' CPC subclasses | Trajtenberg, Henderson & Jaffe (1997) |
| Recombination | `new_pair`, `new_pair_far` | a pair of CPC main groups never seen before in the sector (across two CPC sections) | Fleming (2001), Verhoeven et al. (2016) |
| Breadth | `n_groups`, `n_subclasses` | the invention spans many technologies | Lerner (1994) |

## Every choice, and why

**Rule:** we do what notebook 50 or the lecture does, unless our sector gives a reason we can show with data. The script prints that data.

| Choice | Value | Normal way | Same? | Why |
|---|---|---|---|---|
| Perspective | patent (family); firms only at the end | notebook: patent | same | |
| Offices | all offices | notebook: EP applications | differs | only 8 % of V6 families have an EP application, 77 % are filed only in China (Step 3) |
| Inventions only (`keep_ipr`) | `PI` | Step 3 | same | utility models are registered without examination of the inventive step (Step 3 appendix) |
| Target | top 20 % of the priority year by citations within 3 years | notebook 6.1–6.3 | same | Enel asks a yes/no question ("is this a future winner?"), and the quadrant needs a ranking. Citations measure technological impact: what others build on |
| Horizon (`horizon`) | H = 3 | notebook | same | storage moves fast: cells, power electronics and controls follow product cycles of a few years. H = 5 is in the cache for a check |
| Last citation year (`last_citation_year`) | 2025 | notebook, Step 3 | same | a family is labelled only if priority + 3 ≤ 2025 |
| Strictly above, at least 1 citation (`top_share`) | > 80th percentile | notebook 6.3 | same | ties at 0 or 1 citation would otherwise count as highly cited. The share per year is printed (often a bit below 20 %) |
| Year split (`train_years`, `test_years`, `newest_years`) | train 2011–18, test 2019–22, newest 2023–25 | notebook 6.2: train 8 years, test the 4 labelled years right before the newest 3 (2008–15, 2016–19, 2020–22) | same structure, our years | V6 is young: 2,144 families in 2008–15, 3,870 in 2016–19, 6,847 in 2020–22, 14,343 in 2023–25. The notebook's own years would leave 2020–22 unused, and test the model on years unlike the newest, mostly Chinese, families. With the notebook's structure on our data: 4,300 train, 8,209 test, 14,343 newest (V6 counts; the run prints the final ones) |
| Newest | the last 3 published priority years, 2023–25 | notebook: the last 3 years of its sample | same | 2026 has 1,001 families, mostly not yet published (18-month lag) |
| History | 2000–2010 | notebook: 2000–2007, history only | same rule | 535 families. A pair of groups is "new" only against earlier years: the share with a new pair per year is printed, and it should fall over the history years (burn-in) |
| CPC used for pairs and breadth | main groups, no indexing codes (group ≥ 2000), no section Y | notebook: no indexing codes | differs | Y is the CPC's tagging section, not a technology. Y02E is on most V6 families (share printed): every new group would form a "far" pair with it, and it would add a fake field to originality. Step 3 ignores Y for the same reason |
| First year of a pair | over all V6 families | notebook: over the sector sample | same | a stricter check on all of PATSTAT is a heavier query (notebook 4.5) |
| Originality undefined | missing; 0 in the models | notebook 4.4, 6.4 | same | with fewer than 2 cited patents |
| Backward citations | search phase only (no EXA, OPP) | notebook 4.3 | same | examination and opposition citations come years later: leakage |
| Models | logistic regression, SVM, random forest, boosted trees, the notebook's settings | notebook 6.5 | same | XGBoost (in `requirements.txt`); without it, the notebook's fallback `HistGradientBoosting`. The run prints which one ran |
| Metric | average precision, lift, ROC AUC, precision@K and recall@K (K = 10 % of test) | notebook 6.6 | same | rare positives: accuracy rewards "always no" (printed) |
| Baselines | family size at publication, originality alone, random | notebook 6.6 | same | if the best model does not beat them, the run warns. Notebook: then use the baseline |
| Model choice | best average precision on the test years | notebook 6.6 | same | the test years are used once, so the "beats the baseline" claim stays honest |
| Explanation | mean \|SHAP\| of the logistic regression | notebook 6.7 (`shap`) | same values | for a linear model the SHAP value is the coefficient × (value − training mean), exactly what `shap.LinearExplainer` gives. Computed directly, without the extra package |
| Regression (6.8) | not used | notebook: "if your target is continuous" | – | our target is binary |
| Final model | retrained on train + test | notebook 6.9 | same | the most recent known years are the closest to the newest filings |
| Aggregation (`aggregation`) | top 3 | notebook 7: top 3 | same | Enel looks for a technology to buy or partner with: breakthrough potential. Size is already in the patent count, which the leaderboard compares |
| Firms of the quadrant | the 10 of Step 3 | notebook: the same firms as the present score | same | every investable firm with 5+ newest families is in `future_scores_all.csv` (lecture: about 5 new families before a share means anything): the candidate Visionaries |
| No newest family | future score 0 | notebook 5.2, 7 | same | no sign of where the firm is going |
| Rule-based dimensions | novelty, far novelty, originality, science, growth | notebook 5.2 | same | |
| Rule-based weights (`rule_weights`) | 0.2 each | notebook: an example for coffee capsules | differs | the notebook says the weights come from the sector and the client. Nothing gives a reason to prefer one dimension, as in Step 3 |
| x-axis (`future`) | prediction-based | notebook 8 | same | tested against what really happened; the rule-based score is in the same table |
| Quadrant cut | medians of the quadrant's firms | notebook 8 | same | config `quadrant.split` for Step 5 |

## Firms Enel can buy or partner with

The same as Step 3 (`state_firms` of `src/03_present_score.py`): only applicants whose `psn_sector` is exactly COMPANY, and no state firms (state words in the label, or the config list). State firms are filtered when scoring, not in the cache, so a change to the list needs no rebuild. Their families still count in the sector: in the citation cohorts, the new pairs and the top-decile cut.

## Results

To be filled from the TIP run:

- groups, base rates and the per-year table
- the test table (models, baselines, random) and the best model
- the SHAP ranking of the ingredients
- the top newest families
- the leaderboard and the future score of the 10 firms
- the candidate Visionaries (each checked by hand: who owns it, is it investable, is it small enough to buy)

## Earlier runs

- **Runs 1–6** (commit `ac450a8`): our own method (percentiles of 7 ingredients, weights learned by least squares, a rolling back-test). On V6 it beat the best baseline on grant only, and its choices had been tuned on the earlier v4 list.
- **Commit `66ba006`**: notebook 50, plus 7 extra-measure variants judged on validation years, and a bootstrap of the gain. It was never run on TIP. It was replaced by this version: notebook 50 only, with the test right before the newest years.

## Possible next steps

Each one is to be tried only on validation years inside the training years, so the test years stay unseen:

- X/Y citations in the search report (`tls215`)
- applicant experience in the sector
- the growth of the family's CPC group
- the offices chosen first
- text novelty of the abstract: the TF-IDF similarity to earlier abstracts, or the surprise of a language model (notebook 4.6, too slow on TIP's CPU for 28k families)
- closeness to science through *Reliance on Science* instead of raw non-patent citations

## Outputs

- `future_scores.csv`, the quadrant's firms:
  - `newest_families`
  - the five aggregations: `mean`, `sum`, `top_decile`, `max`, `top3`
  - `prediction_based` (100 = average firm)
  - the rule-based dimensions and `rule_based`
  - `present`, `future` (the x-axis), `quadrant`
- `future_scores_all.csv`: every investable firm with 5+ newest families, `score` on the same scale, `in_quadrant`.
- `future_scores_evaluation.csv`: each model, baseline and the random ranking on the test years, `best`.
- `step4_precision_recall.png`, `step4_importance.png`: figures for the deck and the appendix.
- Cache (not in git):
  - `step4_families.csv`: one row per family, with its ingredients, `cn_only`, `y02e` and the citations at H = 3 and 5
  - `step4_family_firms.csv`: family → firm, companies only

## Limitations

- **Citations are a proxy.** The target is technological impact as others see it (lecture: every target is a proxy). Citation habits differ by office, and 77 % of V6 families are filed only in China: the run prints the base rate of CN-only families against the others.
- **"New to the sector"** is measured against V6 only, with a short history before 2011.
- **Non-patent citations** are free text: books, standards and papers mixed together (notebook 4.3).
- **Relative scores.** 100 is the average of the quadrant's firms: adding or removing a firm moves everyone.
- **State firms.** Smaller state firms whose name shows no group are not caught (Step 3).

## How to run

On TIP, from `final/`, after Step 3:

```
python src/04_future_score.py            # first run: builds the cache from PATSTAT, then scores
python src/04_future_score.py --build    # rebuild the cache
```

With the two cache files copied to `outputs/tables/` (and `present_scores.csv`), the same command runs locally.
