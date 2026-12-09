# Technical appendix · Step 4 · Future score

Code `src/04_future_score.py` · Parameters `config/sector.yaml` (section `future_score`) · Input `data/dataset_V6.csv` (Step 0), `outputs/tables/firm_map.csv`, `outputs/tables/present_scores.csv` (Step 3), PATSTAT on TIP · Output `outputs/tables/future_scores.csv`, `_all.csv`, `_evaluation.csv`, `outputs/figures/step4_precision_recall.png`, `step4_quadrant.png`

The future score asks which firms file today the inventions that will matter tomorrow. It is the x-axis of the Magic Quadrant ("completeness of vision"). Grants and citations do not exist yet for new filings, so they are scored with what is known on the day they are published. The method is tutorial 5 (notebook 50) and the lecture *Predicting future value*.

## How it works

1. **Families.** One row per DOCDB family of V6 with an invention application (not only utility models), from the patent perspective of notebook 50. Its clock starts at the priority year (t0).
2. **Ingredients.** The 12 columns of notebook 50, all known when the family is first published (table below).
3. **Target.** The forward citations from other families within H = 3 years of the priority year. y = 1 if a family is strictly above the 80th percentile of its priority year and has at least one citation.
4. **Groups by priority year.** Train 2008–2015, test 2016–2019, newest 2023–2025. Earlier years are history.
5. **Experiments.** Each extra measure is added to the tutorial's ingredients and judged on validation years inside the training years (2014–2015). The best set of ingredients is kept. The test years are not looked at.
6. **Models.** The four classifiers of notebook 50 learn on the training years. They are compared on the test years with average precision, against the baselines and a random pick.
7. **Newest families.** The best model is retrained on every labelled family and gives each newest family the probability of becoming highly cited.
8. **Firms.** The predictions of each firm's newest families are aggregated (top 3). 100 = the average firm of the quadrant. The firms are the 10 of Step 3, a firm with no newest family gets 0.
9. **Quadrant.** Present score (Step 3) against future score, cut at the medians.

| Ingredient | Column | Why it may anticipate value (notebook 50, 4) | Source |
|---|---|---|---|
| Team | `n_inventors`, `n_applicants`, `academic` | larger teams combine more knowledge; co-applicants share costs; universities bring science | |
| Family at publication | `family_size_pub`, `pct_pub` | the applicant pays for more countries only if it expects value | Harhoff, Scherer & Vopel (2003) |
| Backward citations | `backward_pat` | how much prior art the invention builds on (search phase only) | |
| Closeness to science | `backward_npl` | it builds on non-patent literature, mostly papers | |
| Originality | `originality` | prior art from many fields: 1 − Σ s² over the cited patents' subclasses | Trajtenberg, Henderson & Jaffe (1997) |
| Recombination | `new_pair`, `new_pair_far` | a pair of CPC main groups never seen before in the sector (across CPC sections) | Fleming (2001) |
| Breadth | `n_groups`, `n_subclasses` | the invention spans many technologies | Lerner (1994) |

## Every choice, and why

**Rule:** we do what notebook 50 or the lecture does, unless our sector gives a reason we can show with data. The script prints that data.

| Choice | Value | Normal way | Same? | Why |
|---|---|---|---|---|
| Perspective | patent (family) | notebook 50: patent | same | the model learns family by family; firms only at the end |
| Inventions only (`keep_ipr`) | `PI` | Step 3 | same | utility models are registered without examination of the inventive step (Step 3 appendix) |
| Offices | all | notebook: EP | differs | only 8 % of V6 families have an EP application (Step 3) |
| Target (`horizon`, `top_share`) | citations within 3 years of priority, top 20 % of the year | notebook 6.1–6.3 | same | the client's question is yes/no ("is this a future winner?"). The share of families with no citation at H = 3 and H = 5 is printed |
| Last citation year | 2025 | notebook | same | a family is labelled only if priority + 3 ≤ 2025 |
| Train / test (`train_years`, `test_years`) | 2008–2015 / 2016–2019 | notebook 6.2 | same | V6 has 2,144 and 3,870 families in them |
| History | before 2008 | notebook: 2000–2007 | same | only 183 V6 families: the share with a new pair per year is printed (burn-in check) |
| Newest (`newest_years`) | 2023–2025 | notebook: 2020–2022 | differs | the notebook scores its last 3 published priority years; its sample stops at 2022 because of the target, which newest families do not need. In V6, 2023–2025 hold 14,343 families, half of the sector; 2020–2022 filings are 3–6 years old. 2026 has 1,001 families, most not yet published (18-month lag) |
| Final training | train + test + 2020–2022 | notebook 6.9: train + test | extended | the notebook's own reason: the most recent known years are the closest to the newest filings. 2020–2022 are labelled (2022 + 3 = 2025) |
| CPC tags | indexing codes and section Y left out | notebook: indexing codes (group ≥ 2000) left out | differs | Y is the CPC's tagging section, not a technology. Y02E is on most V6 families (share printed): every new group would form a "far" pair with it, and it would add a fake field to originality |
| Originality undefined | missing, 0 in the models | notebook 4.4, 6.4 | same | with fewer than 2 cited patents |
| Models | logistic regression, SVM, random forest, boosted trees, notebook settings | notebook 6.5 | same | |
| Metric | average precision, lift, ROC AUC, precision@K and recall@K (K = 10 %) | notebook 6.6 | same | rare positives: accuracy rewards "always no" |
| Baselines | family size at publication, originality alone, random | notebook 6.6 | same | plus the patent count at firm level (lecture) |
| Model choice | best average precision on the test years | notebook 6.6 | same | |
| Extra measures | judged on 2014–2015, trained on 2008–2013 | notebook: none tried | added | see "Trying more measures" |
| Aggregation (`aggregation`) | top 3 | notebook 7: top 3 | same | Enel looks for a technology to buy or partner with: breakthrough potential. Size is already in the patent count, the leaderboard compares them |
| Firms of the quadrant | the 10 of Step 3 | notebook: the same firms as the present score | same | every investable firm with 5+ newest families is in `future_scores_all.csv` (lecture: about 5 families before a share means anything) |
| No newest family | future score 0 | notebook 5.2, 7 | same | no sign of where the firm is going |
| Rule-based weights (`rule_weights`) | 0.2 each | notebook: an example for coffee capsules | differs | the notebook says the weights come from the sector and the client. Nothing gives a reason to prefer one dimension, as in Step 3 |
| x-axis (`future`) | prediction-based | notebook 8 | same | the rule-based score is in the same table |
| Large groups (`large_groups`) | the 10 Step 3 firms | notebook: `LARGE` | same rule | each is a listed multinational group, or part of one (Sanyo, Panasonic); Enel cannot buy one, so a Visionary among them is a partner |
| Who can be scored | Step 3 rule, more state groups | lecturer | same | below |

## Trying more measures

The earlier Step 4 rested on the old family list (v4). Here every measure is tried again, from the tutorial's starting point. One ingredient set at a time is added to the 12:

| Variant | Columns | Why it may anticipate value |
|---|---|---|
| at publication | the 10 non-office ingredients read only from the applications filed by the first publication | notebook 50's rule: an ingredient must exist when the family is published. Later applications (a US filing at 30 months) add citations and codes that a newest family has not had time to collect. The mean of each ingredient by group is printed |
| + offices at publication | `us_pub`, `ep_pub`, `cn_pub` | which offices the applicant chose first. Caution: US search reports cite many US patents, so part of the effect is citation practice, not value |
| + X/Y citations | `backward_xy`: share of the cited documents the search report marks X or Y (`tls215`) | prior art that questions novelty marks an incremental invention |
| + hot group | `hot_group`: growth of the family's fastest CPC group in the sector, t−3..t−1 against t−6..t−4, relative to the sector | a growing field has more followers to cite it |
| + experience | `applicant_prior`: earlier sector families of its most experienced applicant | known, experienced applicants are watched and cited; it is the patent count of the lecture, per family |
| + text novelty | `text_novelty`: 1 − mean TF-IDF similarity of the abstract to its 5 closest abstracts of earlier years | the lecture's text-based novelty, backward half of Kelly et al. (2021) |
| + all extras | all of the above | |

**How a variant is kept** (fixed before the run): train on 2008–2013, validate on 2014–2015, all four models. The variant whose best model has the highest average precision is kept; on a tie, the tutorial's. Then the test years are used once, for the tutorial's ingredients and the kept variant. Picking among 8 variants on the test years would make the test result optimistic: the "beat the baseline" claim would no longer hold.

## Firms Enel can buy or partner with

Step 3's rule: applicants whose `psn_sector` is exactly COMPANY, no state firms. The state words now also name the central state groups of generators, engineering and nuclear (Three Gorges, State Power Investment / SPIC, PowerChina, China Energy Engineering / CEEC, China Power Engineering Consulting, China General Nuclear / CGN), and the list adds Xi'an Thermal Power Research Institute (Huaneng). In V6 these words match only those groups' own firms. With them, 151 firm labels with 7,612 families are state firms. Step 3's ranking does not change: the newly matched firms have at most 5 families in its window. Names that also belong to firms of unclear ownership (HUADIAN, DATANG, GUODIAN) are not words: each firm entering the quadrant is checked by hand.

## Results

To be filled from the TIP run: groups and base rates, validation table and the kept variant, test table (models, baselines, the interval of the gain), firm check, leaderboard, quadrant.

## Earlier runs

Runs 1–6 (one on V6) used our own method: percentiles of 7 ingredients, weights learned by least squares on three outcomes (citations, new offices, grant), a rolling back-test. On V6 it beat the best baseline on grant only, and its choices had been tuned on v4. It is replaced by the tutorial's method, whose choices are explained above; the code is in git (`ac450a8`).

## Outputs

- `future_scores.csv`: the quadrant's firms: `families` (newest), the five aggregations, the rule-based dimensions and score, the prediction-based score, `present`, `quadrant`, `advice`.
- `future_scores_all.csv`: every investable firm with 5+ newest families, `score` on the same scale, `in_quadrant`.
- `future_scores_evaluation.csv`: each variant × model and baseline on validation and test, and the firm check.
- `step4_precision_recall.png`, `step4_quadrant.png`: figures for the deck.
- Cache (not in git): `step4_families.csv` (one row per family: ingredients, both readings, citations at H = 3 and 5), `step4_family_firms.csv`.

## Limitations

- **Citations are a proxy.** The target is technological impact as others see it (lecture: every target is a proxy). Citation habits differ by office, and 77 % of V6 families are filed only in China.
- **Recombination is "new to the sector",** with a short history before 2008.
- **Text novelty** uses the vocabulary of all abstracts, later ones included (a small leak, the same for every family).
- **State firms.** Smaller state firms whose name shows no group are not caught.

## How to run

On TIP, from `final/`, after Step 3:

```
python src/04_future_score.py            # first run: builds the cache from PATSTAT
python src/04_future_score.py --build    # rebuild the cache
```

With the cache files copied to `outputs/tables/`, the same command runs locally.
