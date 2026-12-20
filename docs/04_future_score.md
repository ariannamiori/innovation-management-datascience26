# Technical appendix · Step 4 · Future score

> **Final results, locked 2026-12-15:** `results/` (what each file holds: `results/README.md`).

Code `src/04_future_score.py` · Parameters `config/sector.yaml` (section `future_score`) · Input `data/dataset_V6.csv` (Step 0), `outputs/tables/firm_map.csv` (`src/harmonize_firms.py`), `outputs/tables/present_scores.csv` (Step 3), PATSTAT on TIP · Output `outputs/tables/future_scores.csv`, `_all.csv`, `_evaluation.csv`, `_horizons.csv`, `_extras.csv`, `outputs/figures/step4_precision_recall.png`, `step4_importance.png`

The future score asks which firms file today the inventions that will matter tomorrow. It is the x-axis of the Magic Quadrant ("completeness of vision"). New filings have no grants or citations yet, so they are scored only with what is known on the day they are published. The method is tutorial 5 (notebook 50) and the lecture *Predicting future value*, from the patent perspective. The kickoff asks for "your own algorithm on recent filings". Ours is the notebook's supervised method, with its rule-based score alongside, and three additions from the kickoff:
- two extra ingredients, text novelty (Kelly et al., 2021) and early filing in hot subfields, kept only if they help on validation years. Text novelty from words and word pairs helps and is kept: the test years confirm it. Hot subfield does not; it is reported as tested and as a literature baseline;
- a check with the kickoff's 5-year horizon.

## How it works

1. **Families.** One row per published DOCDB family of V6 with an invention application. Its clock starts at the priority year (t0).
2. **Ingredients.** The 12 columns of notebook 50 and 2 extras from the kickoff, all known when the family is first published (table below).
3. **Target.** The forward citations from other families within H = 3 years of the priority year. y = 1 if a family is strictly above the 80th percentile of its priority year and has at least one citation: a "highly cited" family.
4. **Groups by priority year.** History 2000–2010 · train 2011–2018 · test 2019–2022 · newest 2023–2025.
5. **Models.**
   - **Extras.** Each extra ingredient is judged on the validation years 2017–2018, with the models learning on 2011–2016. It is kept only if it raises the average precision.
   - **Comparison.** The four classifiers of notebook 50 learn on the train years. If an extra was kept, so do the logistic regression and the boosted trees with it. On the test years all are compared on average precision, against two baselines and a random pick.
   - **Explanation.** The logistic regression is explained with SHAP values.
   - **Horizon check.** The same comparison with the target at H = 5.
6. **Newest families.** The best model is retrained on train + test and gives each newest family the probability of becoming highly cited.
7. **Firms.** The predictions of each firm's newest families are aggregated (top 3). 100 = the average firm of the quadrant. The firms are those of Step 3 (its 10 largest and the private candidates of this step), and a firm with no newest family gets 0. The rule-based score of notebook 50 (section 5) is computed for the same firms.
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
| *Extra:* text novelty | `text_novelty` | the abstract is unlike the sector's earlier abstracts: 1 − mean TF-IDF cosine similarity to the 5 most similar earlier ones, over words and word pairs (the 15,000 most frequent), weights learnt on earlier abstracts only, as a percentile within the priority year | kickoff; Kelly, Papanikolaou, Seru & Taddy (2021) |
| *Extra:* hot subfield | `hot_subfield` | the family enters a CPC group whose share of the sector grew in the 5 years before its priority year, against the 5 years before those (log2 of the ratio, its fastest group) | kickoff ("early filing in hot subfields"); tutorial 1, 5.3 |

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
| Year split (`train_years`, `test_years`, `newest_years`) | train 2011–18, test 2019–22, newest 2023–25 | notebook 6.2: train 8 years, test the 4 labelled years right before the newest 3 (2008–15, 2016–19, 2020–22) | same structure, our years | V6 is young: 2,144 families in 2008–15, 3,870 in 2016–19, 6,847 in 2020–22, 14,343 in 2023–25. The notebook's own years would leave 2020–22 unused, and test the model on years unlike the newest, mostly Chinese, families. With the notebook's structure on our data: 4,300 train, 8,209 test, 14,343 newest in V6; after PATSTAT (inventions, published) 3,950 · 7,343 · 13,381 |
| Newest | the last 3 published priority years, 2023–25 | notebook: the last 3 years of its sample | same | 2026 is incomplete (18-month lag): its 983 published families are printed as `later` and left out. The kickoff asks for "the last 1–2 years of published applications": 85 % of these families were first published in 2024 or later. Priority years are used because the target and the groups are defined on them |
| History | 2000–2010 | notebook: 2000–2007, history only | same rule | 569 families (2 of them from 1999). A pair of groups is "new" only against earlier years: the share with a new pair per year is printed, and it should fall over the history years (burn-in) |
| CPC used for pairs and breadth | main groups, no indexing codes (group ≥ 2000), no section Y | notebook: no indexing codes | differs | Y is the CPC's tagging section, not a technology. Y02E is on most V6 families (share printed): every new group would form a "far" pair with it, and it would add a fake field to originality. Step 3 ignores Y for the same reason |
| First year of a pair | over all V6 families | notebook: over the sector sample | same | a stricter check on all of PATSTAT is a heavier query (notebook 4.5) |
| Originality undefined | missing; 0 in the models | notebook 4.4, 6.4 | same | with fewer than 2 cited patents |
| Backward citations | search phase only (no EXA, OPP) | notebook 4.3 | same | examination and opposition citations come years later: leakage |
| Models | logistic regression, SVM, random forest, boosted trees, the notebook's settings | notebook 6.5 | same | XGBoost (in `requirements.txt`); without it, the notebook's fallback `HistGradientBoosting`. The run prints which one ran |
| Metric | average precision, lift, ROC AUC, precision@K and recall@K (K = 10 % of test) | notebook 6.6 | same | rare positives: accuracy rewards "always no" (printed) |
| Horizon check | the same models with H = 5, on the test years with a complete 5-year window (2019–2020) | kickoff: "5-year later activity" | added | the kickoff measures what happened 5 years after T, notebook 50 uses 3. H = 3 stays the target: it labels all 4 test years (7,343 families, against 2,624 at H = 5). The check shows the result does not depend on it |
| Extra ingredients (`extras`) | text novelty, hot subfield | kickoff: "text-based novelty", "early filing in hot subfields" | added | the kickoff's forward-looking signals that notebook 50 leaves out. Generality is not added: it needs forward citations, which recent filings do not have (kickoff) |
| Judging the extras (`validation_years`) | kept if they raise the mean average precision of the logistic regression and the boosted trees on 2017–2018, the models learning on 2011–2016 | earlier version of this step (`66ba006`) | – | the test years play no part in this choice: the claim "the extras help" is not tuned on them |
| Text novelty method (`text_neighbours`, `text_ngrams`, `text_max_features`) | TF-IDF over words and word pairs, 15,000 terms, 5 nearest earlier abstracts, percentile within the year | notebook 4.6: surprise of a language model, on examples only | differs | the language model needs about a second per abstract on TIP's CPU: 26k abstracts would take hours. TF-IDF similarity is the kickoff's own source (Kelly et al., single words). Word pairs with a 15,000-term cap were the best of 4 variants on the validation years (text check below). Only earlier abstracts, and word weights learnt on them only: no leakage. The prior art grows about 20 times over the years, so the raw value falls with the year (printed): the percentile within the year removes that |
| Text: missing | the middle of its year (0.5) | – | – | no English abstract in PATSTAT (`tls203`), or fewer than 50 earlier abstracts. The share is printed |
| Hot subfield method (`hot_window`) | shares of the sector, two 5-year windows before the priority year | tutorial 1, 5.3: growth of a CPC group between two 5-year periods | same idea | only earlier years count (known at filing). Shares instead of counts, because the sector itself grows about 20 times: with counts every group would look hot. Missing (no family in the earlier window, growth undefined as in tutorial 1) = 0, no growth |
| Baselines | family size at publication, originality alone, random; with the extras' caches also text novelty alone and hot subfield alone | notebook 6.6 | same | if the best model does not beat them, the run warns. Notebook: then use the baseline |
| Model choice | best average precision on the test years | notebook 6.6 | same | the winner is picked on the same years that give its 0.294, so that number is slightly optimistic. The claim "beats the baselines" does not depend on the pick: all six models (0.257–0.294) beat the best baseline (0.210) |
| Explanation | mean \|SHAP\| of the logistic regression | notebook 6.7 (`shap`) | same values | for a linear model the SHAP value is the coefficient × (value − training mean), exactly what `shap.LinearExplainer` gives. Computed directly, without the extra package |
| Regression (6.8) | not used | notebook: "if your target is continuous" | – | our target is binary |
| Final model | retrained on train + test | notebook 6.9 | same | the most recent known years are the closest to the newest filings |
| Aggregation (`aggregation`) | top 3 | notebook 7: top 3 | same | Enel looks for a technology to buy or partner with: breakthrough potential. Size is already in the patent count, which the leaderboard compares |
| Firms of the quadrant | the firms of Step 3: its 10 largest + the private candidates below | notebook: the same firms as the present score | same | every investable firm with 5+ newest families is in `future_scores_all.csv` (lecture: about 5 new families before a share means anything). The private firms among its 15 best are added to Step 3's shortlist `config/firms_to_score.csv` |
| No newest family | future score 0 | notebook 5.2, 7 | same | no sign of where the firm is going |
| Rule-based dimensions | novelty, far novelty, originality, science, growth | notebook 5.2 | same | |
| Rule-based weights (`rule_weights`) | 0.2 each | notebook: an example for coffee capsules | differs | the notebook says the weights come from the sector and the client. Nothing gives a reason to prefer one dimension, as in Step 3 |
| x-axis (`future`) | prediction-based | notebook 8 | same | tested against what really happened; the rule-based score is in the same table |
| Quadrant cut | medians of the quadrant's firms | notebook 8 | same | config `quadrant.split` for Step 5 |

## Firms Enel can buy or partner with

The same as Step 3 (`state_firms` of `src/03_present_score.py`): only applicants whose `psn_sector` is exactly COMPANY, and no state firms (state words in the label, or the config list). State firms are filtered when scoring, not in the cache, so a change to the list needs no rebuild. Their families still count in the sector: in the citation cohorts, the new pairs and the top-decile cut.

## Results

Two runs on TIP on 2026-12-09, from PATSTAT PROD, on the same cache:
- **Run 1:** with Step 3's 10 largest firms. It found the candidates.
- **Run 2:** with XGBoost and Step 3's shortlist, which adds the private candidates.

The family and model results are the same in both runs.

- **Runs 3–6** (2026-12-09 to 2026-12-14): the extras (run 3, text from single words), the extras as literature baselines (run 4), text novelty from words and word pairs (run 5), and the horizon check with the final model (run 6, otherwise identical to run 5).
- **Runs 7–9** (2026-12-14 and 15): the same model on a longer shortlist (Huawei and Midea, then Goldwind, then NIO). Run 9 is the final run. Every model number is identical to run 6; only the firm tables change. The data, groups and drift are the same in all runs. The test table, the baselines, the importance and the newest families below are from **run 5**, the quadrant's firms from **run 9**.

**Data.** 26,226 families have an invention application. 2,331 applications that are not inventions were dropped, which left 2,162 families out. Y02E is on 42 % of the families. Backward citations come mostly from search reports (SEA 125,764, APP 71,836, ISR 21,902); EXA (2,269) and OPP (25) were dropped.

| Group | Years | Families | Highly cited |
|---|---|---|---|
| history | 1999–2010 | 569 | (18.8 %) |
| train | 2011–2018 | 3,950 | 17.0 % (671) |
| test | 2019–2022 | 7,343 | 18.4 % (1,350) |
| newest | 2023–2025 | 13,381 | – |
| later | 2026 | 983 | – (left out) |

- **Target.** The year threshold is 4–5 citations within 3 years (3 in 2022). The highly cited share is 14–19 % per year, just below 20 % because of the ties. 23–39 % of the families have no citation at all.
- **Burn-in.** The share of families with a new pair falls from 92 % (2000) to 22 % (2011) and 7 % (2025). The history is short but the curve has settled by the train years.
- **Drift (notebook 6.4).**
  - The newest families look different from the past: 2.4 backward patent citations against 12.4 in train, 0.3 non-patent against 2.3, originality 0.19 against 0.37, family size 1.04 against 1.64, PCT 4 % against 28 %.
  - Part of the gap is truncation: search reports and later filings are not in PATSTAT yet for the newest families. The model's probabilities for 2023–25 are therefore lower, and they rank the families better than they measure them. The firm score is relative (100 = average firm), so it uses only the ranking.
- **Offices.** CN-only families are more often highly cited (20.3 %) than the others (13.7 %). 77 % of the families are CN-only.

**Test years (notebook 6.6, run 5), K = 734 (10 % of test).**

| | Average precision | ROC AUC | Precision@K | Recall@K | Lift |
|---|---|---|---|---|---|
| **Boosted trees (XGBoost) + text novelty** | **0.294** | 0.648 | 0.364 | 0.198 | **1.60** |
| Logistic regression + text novelty | 0.286 | 0.647 | 0.347 | 0.189 | 1.55 |
| Boosted trees (XGBoost) | 0.276 | 0.638 | 0.334 | 0.181 | 1.50 |
| Logistic regression | 0.271 | 0.629 | 0.294 | 0.160 | 1.47 |
| SVM | 0.262 | 0.623 | 0.328 | 0.179 | 1.42 |
| Random forest | 0.257 | 0.630 | 0.274 | 0.149 | 1.40 |
| Baseline: hot subfield alone | 0.210 | 0.533 | 0.267 | 0.145 | 1.14 |
| Baseline: originality alone | 0.188 | 0.528 | 0.176 | 0.096 | 1.02 |
| Random ranking | 0.184 | 0.500 | 0.184 | 0.100 | 1.00 |
| Baseline: family size at publication | 0.175 | 0.492 | 0.139 | 0.076 | 0.95 |
| Baseline: text novelty alone (Kelly et al.) | 0.144 | 0.390 | 0.108 | 0.059 | 0.79 |

- **The models beat the baselines and random.** Among the 10 % of test families the best model flags, 36 % are highly cited, against 18 % at random (lift 1.6). It beats the best of the four literature indicators (hot subfield) by 40 % (0.294 against 0.210).
- **Text novelty helps both models it was added to**, on years it was not chosen on: the boosted trees gain +0.018, the logistic regression +0.015. The validation gain (+0.010) holds on new years. It is a small gain: without it, the boosted trees would still lead and still beat the baselines.
- **All models are close.** The signal is in the ingredients, not in the choice of model.
- **Family size and originality are no better than random.** The notebook's "a family worth more countries is worth more" does not hold on V6: almost every family is filed in one office at publication.
- **Accuracy would mislead.** "Always no" is right 82 % of the time and finds no highly cited family. The logistic regression cut at 0.5 is right 63 % of the time and finds 726.

**Horizon check (kickoff: "5-year later activity", run 6).** The same models, with the final model's 13 ingredients (text novelty included), on the test years with a complete 5-year window (2019–2020, 2,624 families), with the target at H = 3 and at H = 5:

| | H = 3 | H = 5 |
|---|---|---|
| Boosted trees + text novelty | **0.295** | **0.295** |
| Logistic regression + text novelty | 0.275 | 0.283 |
| Baseline: hot subfield alone | 0.181 | 0.172 |
| Baseline: originality alone | 0.175 | 0.186 |
| Baseline: family size at publication | 0.170 | 0.180 |
| Baseline: text novelty alone (Kelly et al.) | 0.144 | 0.135 |
| Random (base rate) | 0.178 | 0.166 |
| Lift of the best model | 1.65 | 1.77 |
| ROC AUC of the best model | 0.656 | 0.652 |

- 79 % of the families highly cited at 3 years are highly cited at 5 years too.
- The models beat every baseline at both horizons, by more at 5 years (lift 1.77 against 1.65). The 3-year target is not what makes the result.
- With notebook 50's 12 ingredients only (runs 3–5), the lift was 1.51 and 1.61: text novelty helps at both horizons.
- Up to run 5 the check used the 12 ingredients even when text novelty was kept. A teammate's fix makes it test the final model, and report the best model's lift and ROC AUC (a baseline can never be picked as "best").

**Extra ingredients (run 3, text from single words, validation years 2017–2018).**
- **Data.** PATSTAT has an English abstract for 26,061 of the 26,226 families (99 %), and 65,700 family–group links.
- **Coverage.** Text novelty is defined for 99–100 % of the train, test and newest families (90 % of history: the first years have too little prior art). Hot subfield is defined for 88–94 %.
- **Decision.** Average precision on 2017–2018 (1,694 families, base rate 17.5 %), the models learning on 2011–2016:

| Ingredients | Logistic regression | Boosted trees | Mean |
|---|---|---|---|
| notebook 50 | 0.297 | 0.272 | **0.284** |
| + text novelty | 0.298 | 0.271 | 0.284 |
| + hot subfield | 0.295 | 0.263 | 0.279 |
| + both | 0.295 | 0.262 | 0.279 |

- **Neither was kept in run 3.**
  - Text novelty from single words changes the average precision by less than 0.001.
  - Hot subfield lowers it. It also drifts: its mean is 0.45 in train and 1.18 in the newest years, because the CPC groups of storage grew fastest after 2018.
  - The test years were not used for this decision.

**Text check (`--text-check`, validation years 2017–2018).** A teammate built text novelty from words and word pairs (like "battery pack"), with the 15,000 most frequent terms. The check compares the 2×2, judged as above:

| Text novelty from | Logistic regression | Boosted trees | Mean | Alone |
|---|---|---|---|---|
| notebook 50, no text | 0.297 | 0.272 | 0.284 | |
| words (Kelly et al., run 3) | 0.298 | 0.271 | 0.284 | 0.177 |
| words, 15,000 terms | 0.298 | 0.271 | 0.284 | 0.177 |
| words + pairs | 0.303 | 0.265 | 0.284 | 0.161 |
| **words + pairs, 15,000 terms** | 0.303 | 0.286 | **0.294** | 0.160 |

- **Words + pairs with the cap is the only variant that raises the mean** (+0.010), so it is the text method from now on (`text_ngrams`, `text_max_features`). By the rule above it is kept as an ingredient.
- **The cap matters only with pairs.** Single words stay under 15,000 terms in these years, so the cap changes nothing for them.
- **The gain is small and comes mostly from the boosted trees** (+0.014); the logistic regression gains +0.006. Four variants were tried on the same years, so part of it could be luck: the test years, unseen by this choice, decide.
- **Run 5 keeps it, and the test years confirm it.** The full run gives the same validation table (+ text novelty 0.294, + hot subfield 0.279, + both 0.289) and keeps text novelty only. On the test years both models gain with it (above). The final model has notebook 50's 12 ingredients and text novelty.
- **Alone, text novelty is no better than random** (0.160–0.177, base rate 0.175): it helps only together with the other ingredients.
- **Used alone, as baselines on the test years (run 5):**

| Literature indicator alone | Average precision | ROC AUC | Lift |
|---|---|---|---|
| Hot subfield | 0.210 | 0.533 | 1.14 |
| Originality | 0.188 | 0.528 | 1.02 |
| Random ranking | 0.184 | 0.500 | 1.00 |
| Family size at publication | 0.175 | 0.492 | 0.95 |
| Text novelty (Kelly et al.) | 0.144 | 0.390 | 0.79 |
| **Boosted trees (12 ingredients + text novelty)** | **0.294** | **0.648** | **1.60** |

- **What it means.**
  - **Hot subfield is the best single indicator** of the literature: families entering fast-growing CPC groups are cited more (lift 1.14). Added to the model it brings nothing, because the model already reads the same signal through its other ingredients.
  - **Text novelty points the other way.** Abstracts close to earlier ones are cited more within 3 years (ROC AUC 0.39: reversed, it would be 0.61). The model uses it that way: its weight is negative (below). In this sector the quickly cited inventions are improvements in established topics, not texts unlike anything before. Within 3 years, others build on what they already know. Kelly et al. find breakthroughs over decades, not 3 years.
  - **The model beats all four literature indicators**, the best by 40 % (0.294 against 0.210). That is the kickoff's "compare with baselines from the literature, beat the baselines".

**What the logistic regression reads (with text novelty, mean |SHAP|, `step4_importance.png`).**

| Rank | Ingredient | Effect on the chance |
|---|---|---|
| 1 | `pct_pub` | lowers it |
| 2 | `academic` | raises it |
| 3 | `n_inventors` | raises it |
| 4 | `originality` | raises it |
| 5 | `n_applicants` | raises it |
| 6 | `text_novelty` | lowers it |
| 7 | `backward_pat` | raises it |
| 8 | `n_groups` | lowers it |
| 9 | `backward_npl` | raises it |

- Recombination (`new_pair`, `new_pair_far`), `n_subclasses` and family size add almost nothing.
- **A PCT request lowers the chance, against the notebook's intuition.** PCT families are seldom CN-only, and CN-only families are cited more within 3 years (above). `pct_pub` partly marks the office, not the value: a limitation of citations as the target.

**Newest families.** The top 10 p_future (0.84–0.90, run 5) are:
- 5 of State Grid and its design institutes
- 2 of Anhui Yousai with the Three Gorges design institute
- 1 each of Sungrow and Beijing Xiqing Energy
- 1 with no company applicant

32 % of the newest families have a state firm among their applicants (56 % of those with a company applicant).

**How the shortlist was built (run 1).** Run 1 scored Step 3's 10 largest firms. They are the incumbents of 2010–18, almost all Japanese, Korean or European:
- 164 of the 176 investable firms with 5+ newest families scored above their average.
- The newest filings with the highest predictions are Chinese: part of that is the office effect above.

The 15 best investable firms outside the quadrant in run 1 (`future_scores_all.csv`), each checked by hand on 2026-12-09. Co-filed = the share of its 2023–25 families with a state firm among the applicants. The owner comes from company sources; where none was found, from the co-filing and the name (marked *data*).

| Firm | Newest families | Score | Co-filed | Main co-applicant | Owner | Decision |
|---|---|---|---|---|---|---|
| CATL (Contemporary Amperex) | 132 | 303 | 1 % | | private, listed | quadrant (partner: too large to buy) |
| Anhui Yousai Technology | 19 | 282 | 89 % | Three Gorges (16) | private, small listed firm in Wuhu (安徽佑赛科技): a supplier of Three Gorges | quadrant |
| Shanghai Investigation, Design and Research Institute | 46 | 279 | 26 % | Three Gorges (12) | controlled by China Three Gorges since 2013 | state |
| Jiangxi Tengda Electric Power Design Institute | 5 | 275 | 100 % | State Grid (5) | State Grid Jiangxi (*data*) | state |
| Sungrow | 90 | 270 | 2 % | | private, listed | quadrant |
| Gotion (Hefei Guoxuan) | 27 | 267 | 0 % | | listed, Volkswagen the largest shareholder | quadrant |
| Changzhou NR Electric Power Electronics | 23 | 264 | 87 % | NARI (20) | NARI group, State Grid (*data*) | state |
| Pinggao | 18 | 264 | 0 % | | State Grid, since 2021 China Electrical Equipment Group | state |
| Beijing Electric Power Economic Technology Research Institute | 10 | 253 | 100 % | State Grid (10) | State Grid Beijing (*data*) | state |
| Wanbang Digital Energy (Star Charge) | 14 | 249 | 0 % | | private | quadrant |
| Inner Mongolia Electric Power Science Research Institute (branch) | 43 | 239 | 0 % | Inner Mongolia Power (2) | Inner Mongolia Power Group, owned by the region | state |
| Ginlong (Solis) | 21 | 238 | 0 % | | private, listed | quadrant |
| Delta Electronics | 20 | 236 | 0 % | | private, listed (Taiwan) | quadrant |
| China EPRI Electric Power Engineering | 5 | 234 | 60 % | NARI, State Grid | fully owned by China Electric Power Research Institute (State Grid) | state |
| Electric Power Planning and Engineering Institute | 22 | 233 | 5 % | | China Energy Engineering group | state |

- **Step 3's word rule missed 8 of the 15**: state firms whose name shows no group. They are now in `investable.state_firms`, with their owner (no rebuild needed).
- **Firms further down the list.** Removing them moves other firms up. The state firms that then appear in the top 15 were added too:
  - China Yangtze Power and Changjiang Institute (Three Gorges, Changjiang Water Resources Commission)
  - East Inner Mongolia Electric Power and Hunan Xiangdian (State Grid)
  - Beijing Kedong (NARI)
  - Nanjing SAC (Huadian)
  - China Construction Second Engineering Bureau, PetroChina, CRRC Zhuzhou and China Salt Jintan
- **What stayed open in run 1.** Zhongneng Zhixin, which co-files only with EPPEI: settled on 2026-12-15 (below). Firms below the 15 best are not checked one by one.
- **The 7 private firms join the quadrant through Step 3's shortlist `config/firms_to_score.csv`.**
  - Step 3 can score CATL, Sungrow, Gotion and Delta: they have families in its window 2010–18 (3, 18, 1 and 4).
  - Wanbang, Ginlong and Anhui Yousai filed nothing before 2019. Step 3 prints them as not scored, and they stay in `future_scores_all.csv` only.
  - Next in line in run 1 were Midea and Huawei (231 and 226): added later, see below.
- **Small enough to buy:** Step 5 (`quadrant.large_groups`).
- **The final model (run 5) changes the 15 best.** Two private firms Step 3 can score enter: Huawei (164, 9 families in 2010–18) and Midea (161, 1 family). Both join the shortlist. Four state firms enter too and are added to `investable.state_firms`: SPIC Huanghe Hydropower, Beijing Smartchip (State Grid), Inner Mongolia Power and Guodian United Power (CHN Energy).
- **Run 7, with the four state firms out:** Goldwind (Beijing Goldwind, 6 newest families, 1 in 2010–18) becomes 15th and joins the shortlist. It has no controlling shareholder: Xinjiang Wind Power and Three Gorges, both state-owned, hold about 20 % together. China XD (2 firms), CSG EHV (China Southern Power Grid) and Hubei Fangyuan (co-filed 10 of 10 with State Grid) appear just below and are added to `state_firms`. The order of the firms is fixed by their top 3, so adding firms to the quadrant does not change who is in the 15 best. Next in line is NIO (16th).
- **Final check of the 15 best (2026-12-15).**
  - **Zhongneng Zhixin is a state firm:** [a subsidiary controlled by EPPEI](http://www.epise.cn/col/col51035/index.html), [100 % owned by it until 2021](https://finance.sina.com.cn/stock/stockzmt/2021-08-11/doc-ikqciyzm0886623.shtml); Three Gorges Energy and Sifang joined as minority investors in 2022. It is added to `state_firms`, with three state firms just below the 15 best (China Huadian Engineering, the Hunan design institute of China Energy Engineering, Hunan Disaster Prevention: co-filed 5 of 5 with State Grid).
  - **NIO becomes 15th and joins the shortlist** (6 newest families, 3 in 2010–18). It is private and listed. Its largest shareholder, an Abu Dhabi fund, holds about 17 %; the founder keeps control through shares with more votes.
  - **Hainan Jinpan is private**, listed in Shanghai and controlled by its founding family. It has no family in 2010–18.
  - **Not established:** the owners of Shandong Hoteam (possibly linked to Shandong University), Xian Topology and Hangzhou Vmhstar. None has a family in 2010–18, so none can be on the quadrant. Removing one or two of them would not change the shortlist's scored firms either: the next in line, Guandong Midea HVAC and Solax, have no family in 2010–18.

**The quadrant's firms (run 9, final), top 3, 100 = average firm of the quadrant.**

| Firm | Newest families | Top 3 | Prediction-based | Rule-based | Present | Quadrant |
|---|---|---|---|---|---|---|
| CATL | 132 | 0.80 | 171 | 93 | 85 | Visionary |
| Sungrow | 90 | 0.79 | 168 | 49 | 102 | Visionary |
| General Electric | 1 | 0.74 | 157 | 399 | 124 | Leader |
| Gotion (Hefei Guoxuan) | 27 | 0.72 | 152 | 170 | 34 | Visionary |
| Huawei | 33 | 0.69 | 146 | 45 | 98 | Visionary |
| Midea | 25 | 0.67 | 143 | 101 | 34 | Visionary |
| Delta Electronics | 20 | 0.65 | 137 | 76 | 112 | Leader |
| Goldwind (Beijing Goldwind) | 6 | 0.63 | 134 | 129 | 61 | Visionary |
| NIO | 6 | 0.62 | 131 | 64 | 64 | Visionary |
| Toshiba | 8 | 0.46 | 99 | 40 | 123 | Challenger |
| Siemens | 15 | 0.43 | 90 | 97 | 103 | Niche player |
| Samsung SDI | 9 | 0.34 | 73 | 137 | 139 | Challenger |
| Hitachi | 19 | 0.33 | 70 | 28 | 118 | Challenger |
| Panasonic | 22 | 0.32 | 68 | 35 | 154 | Challenger |
| Kyocera | 3 | 0.28 | 60 | 16 | 109 | Challenger |
| NEC | 0 | 0.00 | 0 | 0 | 123 | Challenger |
| LSIS | 0 | 0.00 | 0 | 0 | 121 | Challenger |
| Sanyo Electric | 0 | 0.00 | 0 | 0 | 97 | Niche player |

- **Text novelty did not move any firm across a median.** Compared on the same 14 firms (run 2 without it, run 5 with it), scores moved by up to 21 points (Samsung SDI 61 → 82). The changes of quadrant since then come from the 4 added firms, which move the medians.
- **Present and future point in opposite directions** (Spearman −0.42). The incumbents lead in 2010–18 and file little since. The private Chinese firms are small in 2010–18 and lead the newest filings. Part of this is how the firms were chosen: the 8 private firms are on the list because of their future score.
- **The Visionaries are the 7 private Chinese firms:** CATL, Sungrow, Gotion, Huawei, Midea, Goldwind and NIO. The first five have 25–132 newest families, the most among the 18; Goldwind and NIO have 6 each.
- **The Leaders are General Electric and Delta**, both on few patents.
  - General Electric leads on one newest family. Top 3 of 1 is that one family: the notebook's rule, kept, but not evidence.
  - Delta's present score rests on 4 families (Step 3).
- **The Challengers are Panasonic, Samsung SDI, Toshiba, NEC, LSIS, Hitachi and Kyocera.**
  - Toshiba (99) is the first firm left of the future line (115, halfway between Toshiba and NIO).
  - NEC, LSIS and Sanyo (absorbed by Panasonic) have no newest family: they no longer file in the sector.
- **The leaderboard.** CATL and Sungrow are 1st and 2nd on the patent count, the sum and the top 3. General Electric is 1st on the mean and the top decile, on its single family. Panasonic is 6th by patent count and 14th by top 3: it files a lot, but not what gets cited.
- **The rule-based score disagrees** most on General Electric (400 against 157) and Sungrow (49 against 168). It rewards novelty and growth, the model rewards what was cited.
- **The investable firms outside the quadrant.** The best are Anhui Yousai (180) and Wanbang (149), which Step 3 cannot score.

**Check: the fallback model.**
- Run 1 had no xgboost and used `HistGradientBoosting`.
- The test table hardly changes: average precision 0.275 against 0.276, lift 1.49 against 1.50.
- At firm level, Samsung SDI and Panasonic swapped quadrants between the two models: both sit near the median cut.
- Run 2 used XGBoost, the notebook's model.

## Earlier runs

- **Runs 1–6** (commit `ac450a8`): our own method (percentiles of 7 ingredients, weights learned by least squares, a rolling back-test). On V6 it beat the best baseline on grant only, and its choices had been tuned on the earlier v4 list.
- **Commit `66ba006`**: notebook 50, plus 7 extra-measure variants judged on validation years, and a bootstrap of the gain. It was never run on TIP. It was replaced by notebook 50 only, with the test right before the newest years (runs 1 and 2 above).
- **2026-12-09, later**: the horizon check and the two extras from the kickoff were added, judged as in `66ba006` on validation years (runs 3 and 4: neither kept).
- **2026-12-14**: a teammate's text novelty from words and word pairs won the `--text-check` and was kept in run 5 (above).
- **2026-12-14 and 15**: Huawei, Midea, Goldwind and NIO joined the shortlist, 12 state firms were excluded (runs 7–9).

## Possible next steps

Each one is to be tried only on validation years inside the training years, so the test years stay unseen:

- X/Y citations in the search report (`tls215`)
- applicant experience in the sector
- the offices chosen first
- the surprise of a language model as text novelty (notebook 4.6), on a GPU
- "high similarity to what comes after" (Kelly et al.): it needs later filings, so it can only be a target, not an ingredient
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
- `future_scores_horizons.csv`: average precision at H = 3 and H = 5 on the test years with a complete 5-year window.
- `future_scores_extras.csv`: average precision on the validation years with notebook 50's ingredients, with each extra, and with both.
- `future_scores_text_check.csv` (`--text-check` only): the four text variants on the validation years.
- `step4_precision_recall.png`, `step4_importance.png`: figures for the appendix.
- `step4_top10.png`, `step4_future_score.png`: the two simple figures for the deck. `--plot` redraws them from the saved results, without the cache.
- Cache (not in git):
  - `step4_families.csv`: one row per family, with its ingredients, `cn_only`, `y02e` and the citations at H = 3 and 5
  - `step4_family_firms.csv`: family → firm, companies only
  - `step4_abstracts.csv`: one English abstract per family (`tls203`)
  - `step4_groups.csv`: family → CPC main group (no indexing codes, no section Y)

## Limitations

- **Citations are a proxy.** The target is technological impact as others see it (lecture: every target is a proxy). Citation habits differ by office, and 77 % of V6 families are filed only in China: the run prints the base rate of CN-only families against the others.
- **"New to the sector"** is measured against V6 only, with a short history before 2011.
- **English abstracts.** Text novelty reads only English abstracts. For CN-only families these are translations, and their wording follows the translator as well as the invention. The share without one is printed.
- **Non-patent citations** are free text: books, standards and papers mixed together (notebook 4.3).
- **Relative scores.** 100 is the average of the quadrant's firms: adding or removing a firm moves everyone.
- **State firms.** Smaller state firms whose name shows no group are not caught (Step 3): 8 of the 15 best candidates above.
- **Drift.** The newest families have fewer backward citations and family members only because PATSTAT has not caught up yet: the probabilities are low for 2023–25, only their ranking is used.
- **Few newest families.** Top 3 of a firm with 1–3 families rests on those few (General Electric, Kyocera).
- **Few past families.** The private firms' present scores rest on 1–18 families in 2010–18 (Step 3).

## How to run

On TIP, from the top folder of the repo, after Step 3:

```
pip install xgboost                       # once: the notebook's boosted trees (else the fallback runs)
python src/04_future_score.py            # first run: builds the caches from PATSTAT, then scores
python src/04_future_score.py --build    # rebuild the caches
python src/04_future_score.py --text-check   # only: text novelty from words vs word pairs (needs step4_abstracts.csv)
```

`--text-check` compares four ways to build text novelty, on the validation years as the extras check: single words (ours, Kelly et al.), single words capped at 15,000 terms, words and word pairs, and words and word pairs capped at 15,000 terms. It writes `future_scores_text_check.csv` and changes nothing else.

A missing cache is fetched on its own: with `step4_families.csv` already there, the first run after this change fetches only the abstracts and CPC groups. With the four cache files copied to `outputs/tables/` (and `present_scores.csv`), the same command runs locally. Without the two extras caches and without PATSTAT, it runs with notebook 50's ingredients only.
