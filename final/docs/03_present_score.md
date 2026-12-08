# Technical appendix · Step 3 · Present score

Code: `src/03_present_score.py` · Parameters: `config/sector.yaml` · Input: `data/dataset_V6.csv` (Step 0), `outputs/tables/firm_map.csv` (`src/harmonize_firms.py`), PATSTAT on TIP · Output: `outputs/tables/present_scores.csv`, `outputs/tables/present_scores_robustness.csv`, `outputs/tables/present_scores_excluded.csv`

## What it does

The present score ranks the sector's main firms by the value of their patents today (the y-axis of the Magic Quadrant, "ability to execute"). It follows tutorial 4 and the four criteria of Clarivate's *Top 100 Global Innovators*.

1. **Data.** For the 28,388 families of the sector (dataset V6), the script queries PATSTAT for:
   - the applications (`tls201`)
   - their CPC codes (`tls224`)
   - the applicants (`tls207` with `applt_seq_nr > 0`, joined to `tls206`)
   - the forward citations between families (`tls228`), each dated by the first publication year of the citing family
2. **Families.** The unit is the DOCDB family, so each invention counts once. Each family gets:
   - its earliest priority year;
   - its first publication year;
   - its main CPC subclass, the most frequent one, ignoring the Y tags.
3. **Window.** Only families with a priority year in the window are scored.
4. **Firms.** Applicants that are companies are mapped to firms with `firm_of` (the firm map). A family filed by two firms counts fully for each (full counting).
5. **Who is scored.** Only firms that Enel can buy or partner with: no state firms and no universities (the lecturer's rule for the client). The Step 2 shortlist; while it does not exist, the largest such firms with at least `min_families` families in the window (next section but one: *Firms Enel can buy or partner with*).
6. **Indicators.** Four per firm (next section).
7. **Score.** Each indicator is divided by its mean over the scored firms and the results are combined with the weights: **100 = the average scored firm**.
8. **Robustness.** The ranking is recomputed under other choices and compared with ours (Spearman rank correlation).

## The four indicators

The definitions are the kickoff's (Deck Step 3) and the basics of tutorial 4.

| Indicator | What it captures | How it is computed | Source |
|---|---|---|---|
| Volume | weight in the sector | the firm's families ÷ all sector families in the window | Ernst (1998) |
| Influence | technological impact | per family: distinct citing families within 5 years of its first publication ÷ the mean of its priority-year × CPC-subclass cohort; the firm's value is the mean over its families | Hall, Jaffe & Trajtenberg (2001, 2005) |
| Success | quality as judged by examiners | granted ÷ filed applications, at all national offices, on filings old enough to have been decided | Guellec & van Pottelsberghe (2000) |
| Globalization | breadth of protection | mean number of distinct national offices per family | Harhoff, Scherer & Vopel (2003) |

## Every choice, and why

**The rule.** The default is always what tutorial 4 or the kickoff does (the *normal way*). We differ only where our sector gives a reason we can show with data; the run prints that data. Each row says which case it is.

| Choice (`config/sector.yaml`) | Value | Normal way | Why |
|---|---|---|---|
| `families_csv` | `data/dataset_V6.csv` | the Step 0 output | the sector's 28,388 families, one row per family |
| `patstat.env` | `PROD` | tutorial 4: PROD | TEST is a small sample with almost no citations between patents |
| `patstat.chunk` | 5000 | – (technical) | keeps each `IN (...)` query small enough for TIP; it does not change any result |
| `investable.*` | see *Firms Enel can buy or partner with* | tutorial: all companies | **differs**: the lecturer's rule for the client, a firm Enel cannot buy or partner with is not a target |
| `competition.n_firms_to_score` | 10 | tutorial: `N_FIRMS = 10` | **same**. Kickoff: "you select how many, according to the story". Ten fill the quadrant (five on each side of the median), and Step 4 adds its Visionaries to the list |
| `competition.min_families` | 10 | tutorial: `MIN_FAMILIES = 10` | **same**: with fewer families, one citation or one refusal changes a rate completely |
| `present_score.firms_csv` | `config/firms_to_score.csv` (missing) | tutorial: the largest firms | **same while the file is missing**. The file comes back after Step 4 on V6, to add its Visionaries; the old one was built on the v4 data and held 5 state firms |
| `present_score.window` | 2010–2018 | tutorial 2.1: 2010–2018, stop before the share granted drops | **same**. The run prints, per priority year, the share of applications granted and the share of families with a complete citation window. These numbers are the check on our sector (see *Results*) |
| `present_score.last_citation_year` | 2025 | tutorial: `LAST_YEAR = 2025` | **same**: the PATSTAT edition has the citations up to 2025 |
| `present_score.citation_window` | 5 | kickoff and tutorial: 5 years | **same**: old and young families get the same time to be cited |
| `present_score.min_cohort` | 10 | kickoff: CPC subclass × priority year; tutorial: priority year only | **combines the two**. The kickoff's cohort is needed, because our sector spans many CPC subclasses (batteries, power conversion, grid control), and the tutorial says to compare within field and year. A family alone in its cohort would always score exactly 1, so cohorts smaller than 10 use the tutorial's year mean. Ten is the same threshold as `min_families`. The run prints how many families this concerns |
| `present_score.keep_ipr` | `[PI]` | tutorial: EP applications, which are all inventions | **same idea**. Utility models (frequent in China) are registered without examining the inventive step, so their grant is not an examiner's judgment. The run prints how many there are and their share granted |
| `present_score.ep_only` | `false` | tutorial basic: EP applications only | **differs**: only 8 % of the V6 families have an EP application, and 77 % are filed only in China. EP-only would drop most of the sector |
| `present_score.success_offices` | `null` (all national offices) | kickoff: granted ÷ filed applications; tutorial basic: at the EPO | **kickoff**, for the same reason as `ep_only`: with EP only, success would rest on 8 % of the families |
| `present_score.log_volume` | `false` | tutorial and kickoff: volume as a share | **same**. Tutorial 8.3: transform an indicator (e.g. log of volume) only when one firm is far above 2–3 times the average. The run prints the largest firm ÷ average firm for each indicator |
| `present_score.weights` | 0.25 each | tutorial 8.4: weights from the sector | Our sector fits no single row of the tutorial's table. Cells and power electronics behave like electronics (volume and globalization), plants like engineering. So we do not prefer any dimension. The tutorial's "impact first" and "size first" weights are run as robustness checks, and they show what a different view would change |
| `present_score.method` | `mean` | tutorial 8.3: choose with its guide | Mean, by the guide: the bank wants to know how far ahead a target is, every scored firm has at least 10 families, and no indicator is skewed (printed). RRF is reported as a check |

## Choices fixed in the code

All of these are tutorial 4 unless noted.

- **Unit and time.** The DOCDB family is the unit, so each invention counts once, and its year is the earliest priority year, the date closest to the invention. PATSTAT dummy applications (`appln_id` ≥ 900,000,000) are not real applications and are dropped.
- **Firms.** Co-owned families count fully for each owner (full counting). The denominator of volume is every family of the window, including those of state firms, individuals and universities: volume is a share of the whole sector.
- **Influence.**
  - A family citing itself is dropped; citations from the same firm count, as in the OECD indicators.
  - A family whose 5-year window is not complete by `last_citation_year` is left out of the mean, not counted as 0: a low count would only mean it is young.
  - The field of a family is its most frequent CPC subclass, ignoring the Y tags. **Differs** from the tutorial, whose sample has no Y tags: Y02E is on almost every family of our sector, so it says nothing about the field.
- **Success and globalization.** Both count national applications only. PCT requests (WO) are not protection in a country, and EP translations (kind T) are the EP patent validated in a country, not a second examination. Pending applications count as not granted, which is why the window must stop before the share granted drops.
- **Missing values.** **Differs**: a firm without a value for an indicator gets the average of the scored firms, so a missing value counts as neutral. In the tutorial the firm would get no score at all and fall out of the quadrant. `success_n_apps` shows how many decisions each success rate rests on.
- **Ties at the cut.** Firms with the same number of families are taken in alphabetical order, so every run scores the same firms. The run prints the last scored firm and the next three.

## Firms Enel can buy or partner with

The lecturer's rule for the client: a firm that Enel cannot buy or partner with is not a target, so it is not scored. This leaves out **universities** and **state firms**.

- **Universities and public bodies.** PATSTAT gives each applicant a sector (`psn_sector`). Only COMPANY is kept. Universities were already out; the change to "exactly COMPANY" also drops mixed labels such as COMPANY UNIVERSITY or COMPANY GOV NON-PROFIT.
- **State firms.** PATSTAT does not say who owns a company: State Grid is tagged COMPANY like Panasonic. Two simple rules find them:
  1. **A word in the firm label.** STATE GRID, POWER GRID, POWER SUPPLY BUREAU and ELECTRIC POWER RESEARCH appear only in the names of the Chinese state grids, their branches and their institutes. Only the firm label is read: some applicant names of private firms contain these words (ABB POWER GRIDS, SUNGROW POWER SUPPLY). POWER SUPPLY on its own is not used, because it also names private makers such as GOODWE POWER SUPPLY TECHNOLOGY.
  2. **A short list** (`investable.state_firms`), for state groups whose name does not show it. We checked the owner of every firm that would otherwise be scored. These are NARI and Global Energy Interconnection (State Grid), Xuji and Xuchang XJ Software (China Electrical Equipment Group), Huaneng, State Grid Shanghai (SHANGHAI MUNICIPAL ELECTRIC POWER), KEPCO (KOREA ELECTRIC POWER) and PowerChina (a Step 4 candidate).
- **What changes.** The excluded firms still count in the sector: they stay in the denominator of volume and in the citation cohorts. They are only never scored. `present_scores_excluded.csv` lists them with their families and the reason.
- **Effect on dataset V6** (run 5, 2010–2019): 43 state firms with 897 families (summed over firms) are left out. Three of them were among the 15 largest portfolios: State Grid (584), NARI (52) and KEPCO (36). The next largest are Xuji (33) and Guangdong Power Grid (27). Their places go to Sungrow, TMEIC and SMA Solar.

## Results on dataset V6 (run 6)

To add after the run on TIP.

## How the configuration was chosen

Runs 1–4 used the earlier family list (v4, 6,838 families); runs 5–6 use dataset V6. Run 5 kept the v4 settings. Run 6 starts again from the normal way (tutorial 4, kickoff) and keeps only the differences we can explain (table above).

| Run | Settings | Families in window | Firms scored | What we saw |
|---|---|---:|---:|---|
| 1 | 2010–2018, success on EP, min 10, linear volume | 924 | 6 | Only 13 % of the families fall in the window, because the sector grew after 2019. Only 5 % of families have an EP filing, so success rested on 0–22 decisions: State Grid had none, LSIS had 0 of 6. Without volume, the ranking correlates only 0.60 with ours. |
| 2 | 2010–2019, all offices, min 5, linear volume | 1,162 | 15 | Success now rests on 8–185 decisions per firm. State Grid scored 261, about 190 points of it from volume. LS Electric appeared three times, which led to a manual merge in the firm map (`docs/harmonize_firms.md`). |
| 3 | run 2 + log volume + LS merge | 1,162 | 15 | Samsung SDI 1st, Kobe Steel 2nd, State Grid 3rd (120 points instead of 261); LS ELECTRIC is one firm (30 families, 6th). The ranking is robust: Spearman 0.83–0.98 against every variant (without each indicator, rrf, linear volume). Bosch now appeared twice (its Chinese name at 4th), which led to the Bosch and GS Yuasa merges. |
| 4 | run 3 + Bosch and GS Yuasa merges | 1,162 | 15 | Each company now appears once. Bosch and GS Yuasa keep exactly their run-3 values: their Chinese- and Japanese-name filings belong to the same families, so the merges remove duplicates without adding data. Sanyo Electric enters at 13th. Spearman 0.84–0.98 against every variant. |
| 5 | dataset V6, firm map without manual merges, no state firms; v4 settings otherwise (2010–2019, 15 firms, min 5, log volume, min cohort 5) | 5,310 | 15 | Samsung SDI 1st (125), Panasonic 2nd, TMEIC 3rd; Sungrow (6th) the only Chinese firm. The reasons for the v4 settings no longer held. Log volume was there to tame State Grid, which is now excluded: the largest firm (Panasonic, 105) is only 1.9 times the average. With log, volume moved the score by 9 points against 36 for influence, so it counted almost nothing (Spearman without volume 0.95). The 15th firm had 23 families, and in the name export five firms had 23, so the cut could depend on the sort order. |
| 6 (current) | run 5, but the normal way: 2010–2018, 10 firms, min 10, linear volume, min cohort 10; tutorial weight schemes in the robustness check | | 10 | To add after the run on TIP. |

## Outputs

`outputs/tables/present_scores.csv` has one row per scored firm:

| Column | Meaning |
|---|---|
| `firm` | firm label from the firm map |
| `families` | families of the firm in the window |
| `volume` | share of the sector's window families |
| `influence` | mean normalised forward citations (1 = cohort average) |
| `success` | share of decided applications granted |
| `success_n_apps` | applications the success rate rests on |
| `globalization` | mean national offices per family |
| `score` | present score (100 = average scored firm) |
| `rank` | rank by score |

`outputs/tables/present_scores_excluded.csv` has one row per state firm left out: `firm`, `families` (in the window), `why` (the word in its name, or the owner from the config list).

`outputs/tables/present_scores_robustness.csv` gives the rank of each firm under nine settings:
- ours;
- without each of the four indicators in turn;
- the tutorial's other weights (section 9): "impact first" (influence 0.40, globalization 0.25, success 0.20, volume 0.15) and "size first" (volume 0.40, influence 0.15);
- the other combination method (`rrf`);
- the other volume scale (log).

The run prints the Spearman correlation of each with our ranking.

## Limitations

- **Relative scores.** The score is relative to the scored set: adding or removing a firm moves everyone's baseline of 100.
- **Success across offices.** Success at all offices mixes the grant practices of different offices. EP alone would be one standard, but only 8 % of the V6 families have an EP application.
- **Firm map.** The firm map sees only names; it has no manual merges.
  - The manual merges of runs 2–3 (LS ELECTRIC, Bosch, GS Yuasa) were removed for dataset V6. A rename or a name written only in Chinese or Japanese now stays a separate firm, e.g. LSIS and LS ELECTRIC.
  - Subsidiaries whose names do not show their owner are scored as separate firms, e.g. Sanyo Electric (Panasonic) (`docs/harmonize_firms.md`).
- **Thin portfolios.** The smallest scored firms are less stable than the largest. `min_families` keeps every firm at 10 families or more, and `success_n_apps` shows how many decisions each success rate rests on.
- **State firms.** The word rule and the list find the state firms among the largest portfolios. Smaller state firms below the cut were not checked one by one, and are only left out if their label has a state word. The word rule also has one probable false positive: *JIANGSU DAHANG MICRO POWER GRID TECHNOLOGY* (1 family) looks like a private microgrid firm. It is far below the cut, so no score changes. KEPCO is listed: the Korean state holds the majority, although part of it trades on the stock market.
- **Recent families.** Families first published after 2020 have no complete citation window. They count for volume, success and globalization, but not for influence.
- **Equal weights are a choice.** With the mean, an indicator weighs as much as its values differ between firms, not only as much as its weight. The run prints the points each indicator gives (tutorial 8.5), so the deck can show what drives each score.

## How to run

From `final/` on TIP, after `src/export_firm_names.py` and `src/harmonize_firms.py`:

```
python src/03_present_score.py                       # parameters from config/sector.yaml
python src/03_present_score.py --volume log          # one-off variant, the config is unchanged
```
