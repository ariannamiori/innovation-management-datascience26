# Technical appendix · Step 3 · Present score

> **Final results, locked 2026-12-15:** `results/` (what each file holds: `results/README.md`).

Code `src/03_present_score.py` · Parameters `config/sector.yaml` · Input `data/dataset_V6.csv` (Step 0), `outputs/tables/firm_map.csv` (`src/harmonize_firms.py`), PATSTAT on TIP · Output `outputs/tables/present_scores.csv`, `_robustness.csv`, `_excluded.csv`

The present score ranks the sector's main firms by what has already happened to their patents: citations, grants, the countries where they are protected. It is the y-axis of the Magic Quadrant ("ability to execute"). The method is tutorial 4 and the kickoff (Deck Step 3).

## How it works

1. **Data.** For the 28,388 families of dataset V6, PATSTAT gives the applications (`tls201`), their CPC codes (`tls224`), the applicants (`tls207`, `tls206`) and the citations between families (`tls228`).
2. **Families.** One DOCDB family = one invention. Each gets its priority year, its first publication year and its main CPC subclass.
3. **Firms.** Applicants become firms with the firm map (`docs/harmonize_firms.md`). Only firms Enel can buy or partner with are scored: the shortlist `config/firms_to_score.csv`, which holds the 10 largest in the window and Step 4's private candidates.
4. **Indicators.** Four per firm (below).
5. **Score.** Each indicator is divided by its mean over the scored firms, then weighted: **100 = the average scored firm**.
6. **Robustness.** The ranking is recomputed under other settings and compared with ours (Spearman).

| Indicator | What it captures | How it is computed (kickoff) | Source |
|---|---|---|---|
| Volume | weight in the sector | the firm's families ÷ all families of the window | Ernst (1998) |
| Influence | technological impact | per family: citing families within 5 years of first publication ÷ the mean of its priority-year × CPC-subclass cohort; mean over the firm's families | Hall, Jaffe & Trajtenberg (2001, 2005) |
| Success | quality as judged by examiners | granted ÷ filed national applications | Guellec & van Pottelsberghe (2000) |
| Globalization | breadth of protection | mean number of national offices per family | Harhoff, Scherer & Vopel (2003) |

## Every choice, and why

**Rule:** we do what tutorial 4 or the kickoff does, unless our sector gives a reason we can show with data. The script prints that data; the numbers below are from run 10, the final run (run 6 for the window and the 10 largest: unchanged).

| Choice | Value | Normal way | Same? | Why |
|---|---|---|---|---|
| Window (`window`) | 2010–2018 | tutorial: stop before the share granted drops | same | 60–67 % granted and 99–100 % complete citation windows in every year up to 2018. Both drop from 2019 (57 % and 81 %; 2020: 56 % and 45 %). Before 2010, under 200 families a year |
| Firms scored (`n_firms_to_score`, `firms_csv`) | 10 largest + 11 private firms from Step 4 | tutorial: 10 | differs | 10 fill the quadrant (5 on each side of the median). The 11 are the private firms among the 15 best investable newest portfolios of Step 4: CATL, Sungrow, Gotion (Hefei Guoxuan), Delta, Wanbang, Ginlong, Anhui Yousai (first model, run 1), and Huawei, Midea, Goldwind and NIO (final model with text novelty, after its state firms were excluded). Goldwind has no controlling shareholder: two state firms hold about 20 %. They grew after 2018, so the window alone misses them. A firm with no family in the window cannot be scored: the run prints it (Wanbang, Ginlong, Anhui Yousai) |
| Minimum portfolio (`min_families`) | 10 families | tutorial: 10 | same | with fewer, one citation or one refusal changes a rate completely. Not binding: the 10th firm has 42 |
| Who can be scored (`investable`) | no state firms, no universities | tutorial: all companies | differs | the lecturer's rule: a firm Enel cannot buy or partner with is not a target (next section) |
| Inventions only (`keep_ipr`) | `PI` | tutorial: EP applications, all inventions | same | utility models are registered without examining the inventive step: 2,331 of them, 99 % "granted" |
| Offices | all national offices | tutorial basic: EP only; kickoff: granted ÷ filed, no office named | kickoff | only 8 % of the families have an EP application, and 77 % are filed only in China |
| Citation window (`citation_window`, `last_citation_year`) | 5 years, citations up to 2025 | kickoff, tutorial | same | old and young families get the same time to be cited |
| Citation cohort (`min_cohort`) | priority year × CPC subclass; year only if the cohort has fewer than 10 families | kickoff: year × subclass; tutorial: year | both | our sector spans many subclasses (batteries, power conversion, grid control), so the field matters. A family alone in its cohort would always score 1, so small cohorts use the year. 10 = `min_families`. Concerns 368 of 4,125 families (9 %) |
| Field of a family | most frequent CPC subclass, Y tags ignored | tutorial: most frequent subclass | differs | Y02E is on almost every family, so it says nothing about the field |
| Volume scale (`log_volume`) | share, no log | tutorial, kickoff | same | tutorial 8.3: log only if one firm is far above 2–3 times the average. Largest ÷ average: 1.55 among the 10 largest, 2.62 with the 8 small private portfolios |
| Method (`method`) | ratio to the mean | tutorial 8.3: choose with its guide | same | the bank wants to know how far ahead a target is; the 10 largest have 42+ families; no indicator is far above 2–3 times the average (volume 2.62, the others at most 1.89). The 8 private firms are small: see the limitations |
| Weights (`weights`) | 0.25 each | tutorial 8.4: from the sector | – | our sector fits no single row of the tutorial's table: cells and power electronics behave like electronics, plants like engineering. So no dimension is preferred; the tutorial's other weights are in the robustness check |
| Counting | full counting, all families in the denominator | tutorial | same | a co-owned family counts for each owner; volume is a share of the whole sector |
| National applications | no WO, no kind T | tutorial | same | a PCT request is not protection; a kind-T application is an EP patent validated in a country |
| Missing value | average firm | tutorial: no rule | differs | otherwise the firm gets no score and falls out of the quadrant |
| Ties at the cut | alphabetical | tutorial: no rule | differs | every run scores the same firms |

## Firms Enel can buy or partner with

- **Universities.** Only applicants whose `psn_sector` is exactly COMPANY are kept. This also drops mixed labels such as COMPANY UNIVERSITY.
- **State firms.** PATSTAT does not say who owns a company: State Grid is tagged COMPANY like Panasonic. A firm is a state firm if:
  1. its label contains STATE GRID, POWER GRID, POWER SUPPLY BUREAU or ELECTRIC POWER RESEARCH, words used only by the Chinese state grids and their branches and institutes. Only the label is read, because some applicant names of private firms contain these words (ABB POWER GRIDS, SUNGROW POWER SUPPLY). POWER SUPPLY alone is not used: it also names private makers (GOODWE POWER SUPPLY TECHNOLOGY);
  2. or it is in the config list of state groups whose name does not show it, with its owner: NARI, Xuji, Huaneng, KEPCO, PowerChina and others. On 2026-12-09 the state firms found among Step 4's best candidates were added (Three Gorges, State Grid and SOE units, see `docs/04_future_score.md`), and 8 more on 2026-12-14 from its final model, and 4 on 2026-12-15 from the final check.
- **Effect.** 51 state firms with 621 families are left out (run 10; 34 with 591 before the additions of Step 4) (`present_scores_excluded.csv`). Only State Grid (384 families) would have been among the 10 largest. Excluded firms still count in the sector: in the denominator of volume and in the citation cohorts.

## Results (run 10, final)

Run 10 scores the shortlist `config/firms_to_score.csv`: run 6's 10 largest and 8 of the 11 private firms from Step 4. Wanbang, Ginlong and Anhui Yousai have no family in 2010–2018 and are not scored.

| Rank | Firm | Families | Influence | Success | Globalization | Score |
|---:|---|---:|---:|---:|---:|---:|
| 1 | Panasonic | 98 | 1.11 | 0.76 | 2.48 | 154 |
| 2 | Samsung SDI | 47 | 1.84 | 0.60 | 3.04 | 139 |
| 3 | General Electric | 56 | 1.00 | 0.71 | 2.66 | 124 |
| 4 | Toshiba | 54 | 0.98 | 0.67 | 2.94 | 123 |
| 5 | NEC | 73 | 1.05 | 0.58 | 2.00 | 123 |
| 6 | LSIS | 76 | 0.48 | 0.76 | 2.22 | 121 |
| 7 | Hitachi | 68 | 0.82 | 0.66 | 2.07 | 118 |
| 8 | Delta Electronics | 4 | 1.66 | 0.90 | 2.50 | 112 |
| 9 | Kyocera | 42 | 0.74 | 0.73 | 2.74 | 109 |
| 10 | Siemens | 61 | 0.53 | 0.39 | 2.77 | 103 |
| 11 | Sungrow | 18 | 1.38 | 0.71 | 2.17 | 102 |
| 12 | Huawei | 9 | 1.19 | 0.79 | 2.44 | 98 |
| 13 | Sanyo Electric | 59 | 0.71 | 0.44 | 1.83 | 97 |
| 14 | CATL | 3 | 1.39 | 0.67 | 1.67 | 85 |
| 15 | NIO | 3 | 0.68 | 0.50 | 2.00 | 64 |
| 16 | Goldwind (Beijing Goldwind) | 1 | 0.28 | 1.00 | 1.00 | 61 |
| 17 | Gotion (Hefei Guoxuan) | 1 | 0.84 | 0.00 | 1.00 | 34 |
| 18 | Midea | 1 | 0.84 | 0.00 | 1.00 | 34 |

- **Same order for the 10 largest.** Run 6's ranking holds, except that LSIS and Hitachi swap. The scores are higher because the 8 small portfolios pull the average down.
- **The 8 private firms are small in 2010–2018.** Their volume is close to 0, so they rank on the rates of very few families.
  - Delta Electronics is 8th on 4 families (10 applications): cited 1.7 times its cohort, 90 % granted.
  - Sungrow, with 18 families, is the only one above Step 3's own minimum of 10 (`min_families`); Huawei has 9. The shortlist skips that minimum.
  - CATL and NIO rest on 3 families each, Goldwind, Gotion and Midea on 1. Goldwind is ahead of the other two only because its one application was granted and theirs were not.
  - These rates are fragile, which is the reason for `min_families`. Delta is 1st without volume and 11th without influence. Read them as "small in the past", the Visionary's side of the quadrant.
- **Two leaders, two ways.** Panasonic has the largest portfolio and is at or above the average on all four indicators. Samsung SDI is half its size, but its families are cited 1.8 times as often as their cohort.
- **Volume counts most** (65 points between the best and the worst firm, success 41, influence 40, globalization 24): the small private portfolios widen the gap. Without volume, the ranking correlates 0.64 with ours.

**Robustness** (Spearman with our ranking): without volume 0.64 · without influence 0.92 · without success 0.95 · without globalization 0.95 · tutorial "impact first" weights 0.89 · "size first" 0.92 · RRF 0.82 · log volume 0.86.

## Earlier runs

Runs 1–4 used the earlier family list (v4) and manual merges in the firm map. Run 5 was the first on V6 with the state firms out, but it still had the v4 settings: 2010–2019, 15 firms, at least 5 families, log volume. Their reasons no longer held:
- Log volume was there to tame State Grid, which is now excluded. With log, volume counted almost nothing (9 points between best and worst firm).
- 2019 had been added for coverage, which is not the tutorial's test.
- The 15th place fell on a tie at 23 families.

Run 6 starts again from the normal way: the 10 largest only, in the same order as run 10 except Hitachi 6th and LSIS 7th. Influence counted most there (37 points between best and worst firm); without it, the ranking correlated 0.67 with ours. No Chinese firm was among the 10: the largest Chinese applicants of 2010–2018 are state firms, and the private ones grew later (inventions: CATL 3 families in 2010–2018 and 170 from 2019, Sungrow 18 and 182). Run 7 adds CATL, Sungrow, Gotion and Delta through the shortlist, run 8 Huawei and Midea, run 9 Goldwind, run 10 NIO (table above).

## Outputs

- `present_scores.csv`, one row per scored firm: `families`, `volume`, `influence` (1 = cohort average), `success`, `success_n_apps` (national applications the rate rests on, pending ones included), `globalization`, `score`, `rank`.
- `present_scores_robustness.csv`: the rank of each firm in each robustness setting.
- `present_scores_excluded.csv`: each state firm left out, its families in the window and why.
- `outputs/figures/step3_present_score.png`: the ranking as a bar chart, for the deck. Blue = the 10 largest firms, orange = the 8 recently growing ones. `--plot` redraws it from the saved scores, without PATSTAT.

## Limitations

- **Relative scores.** 100 is the average of the scored firms: adding or removing a firm moves everyone.
- **Small portfolios.** The 8 private firms of the shortlist have 1–18 families in the window (3 of them a single one): their rates rest on very few decisions.
- **Success mixes offices.** Each office has its own grant practice. EP alone would be one standard, but it covers only 8 % of the families.
- **Firm map.** It sees only names. A rename stays two firms (LSIS and LS ELECTRIC), and a subsidiary whose name does not show its owner is a firm of its own (Sanyo Electric, owned by Panasonic).
- **State firms.** Only the largest were checked by hand. Smaller state firms are left out only if their label has a state word. One probable false positive: JIANGSU DAHANG MICRO POWER GRID TECHNOLOGY (1 family, outside the window). KEPCO is majority state-owned but partly listed on the stock market.
- **Recent families.** Families first published after 2020 have no complete citation window: they count for volume, success and globalization, not for influence.

## How to run

On TIP, from the top folder of the repo, after `src/export_firm_names.py` and `src/harmonize_firms.py`:

```
python src/03_present_score.py
python src/03_present_score.py --volume log       # one-off variant, the config is unchanged
```
