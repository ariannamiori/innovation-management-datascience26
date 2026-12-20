# Data dictionary

What each column means in the data the pipeline reads and writes. "Family" always means a DOCDB patent family: one invention, however many countries it is filed in. All data come from PATSTAT on the EPO Technology Intelligence Platform (TIP).

## 1. The cleaned dataset · `data/dataset_V6.csv`

Written by `src/00_dataset.py` and read by every later step. One row per family: 28,388 rows, 17 columns. The file stays on TIP, because PATSTAT extracts are not committed.

**`data/sample.csv`** shows 20 real rows with the same columns. They include at least one family for each of the 13 technologies, and the rest were drawn at random. Abstracts are cut to about 200 characters. The sample only shows the format; it is not representative, so do not calculate results from it.

Each family is shown through one representative application: preferably one with an English abstract, then one with an English title, then the earliest filed.

| Column | Type | Meaning |
|---|---|---|
| `docdb_family_id` | integer | The family's PATSTAT ID. Unique in this file, and the only column that every later step needs. |
| `appln_id` | integer | PATSTAT ID of the representative application |
| `appln_auth` | text | Patent office of the representative application: `CN`, `US`, `EP` (European Patent Office), `WO` (international PCT application), ... |
| `appln_nr` | text | Application number at that office. Read it as text, because it can start with 0. |
| `appln_kind` | text | Kind of application: `A` patent, `U` utility model, `W` PCT application. PATSTAT adds a trailing space. |
| `ipr_type` | text | `PI` patent of invention, `UM` utility model (2,214 rows). Steps 1–6 analyse inventions only; a few overview tables of Step 2 also count utility models. |
| `appln_filing_date` | date | Filing date of the representative application (YYYY-MM-DD) |
| `appln_filing_year` | integer | Year of that date |
| `title_language` | text | Language of the title (`en`, `ko`); empty if there is no title |
| `appln_title` | text | Title; empty for 2 families |
| `abstract_language` | text | Language of the abstract; empty if there is no abstract |
| `appln_abstract` | text | Abstract; empty for 10 families |
| `matched_technologies` | text | The technology routes of the search that the family passed, separated by `; ` (list below) |
| `family_first_filing_year` | integer | First known filing year among all applications of the family, 2000 or later. The later steps date a family by its priority year, which they read from PATSTAT. |
| `family_has_title` | true/false | Any application of the family has a title |
| `family_has_abstract` | true/false | Any application of the family has an abstract |
| `family_has_usable_text` | true/false | Either of the two; true for every row |

**Technologies:** Battery-network arrangements · Battery systems/components · Compressed air · Flow batteries — other · Flow batteries — redox · Flywheels · Lead-acid · Lithium · Nickel/alkaline · Pumped hydro · Sodium-ion · Sodium-sulfur · Supercapacitors

## 2. Company names

**`outputs/tables/firm_map.csv`** (in Git): one row per applicant name, written by `src/harmonize_firms.py`.

| Column | Meaning |
|---|---|
| `psn_name` | Applicant name as standardised in PATSTAT |
| `firm` | Harmonised company name, used in every later step |
| `step` | The rule that merged the name: `0 kept` (not merged), `1 same key`, `2 variant`, `3 shared id`, `4 group name` |
| `evidence` | Why the name was merged |
| `families`, `families_in_window` | Families under this name: in total, and with priority year 2010–2018 |

**`config/firms_to_score.csv`** (in Git): `firm` lists the 21 companies proposed for scoring. Three have no family in 2010–2018 and cannot be scored, which leaves the 18 companies of the quadrant.

## 3. Step 1 · Sector description · `outputs/step1/tables/`

Shared columns: `level` (`family` or `application`), `scope` (the sector or all patents), `year` (priority year for families, filing year for applications). `n` counts units. `n_frac` counts each unit once in total, split equally over its classes or over its applicants or inventors with a known country. Years after 2022 are incomplete.

| File | Content |
|---|---|
| `volume.csv` | Families and applications per year; `series` is `all` or `via PCT` |
| `growth.csv` | Counts in 2000 and 2022 and the growth in %, sector against all patents |
| `cpc_mix.csv`, `cpc_display.csv` | CPC subclasses per year, and their overall shares in % |
| `offices.csv`, `office_display.csv` | Filing offices per year, and their overall shares in % |
| `countries.csv`, `country_shares.csv` | Countries of applicants and inventors (`role`) per year, and their overall shares in % |
| `country_coverage.csv` | How many families and applications have a known country |
| `cn_summary.csv`, `cn_yearly_shares.csv`, `cn_foreign_offices.csv` | Families with a Chinese filing: where else they are filed |

## 4. Step 2 · Competition · `outputs/step2/tables/`

| File | Content |
|---|---|
| `A01`–`A25` | Checks of the PATSTAT attributes: offices, types of right, dates, family size, grants, citations, languages, names |
| `B01_sector_concentration_six_measures.csv` | Concentration of the sector: `CR4`, `CR8` (share of the 4 and 8 largest applicants), `HH` (Herfindahl index, 0–1), `1/HH` (equivalent number of equal-sized firms), `CV`, `Lotka L`, `Gini` |
| `B02_concentration_over_time.csv` | `HH`, `1/HH` and `CR4` per three-year window |
| `B03_top_applicants.csv` | Largest applicants: type, country, families, first and last year; `status` is `incumbent` (first family before 2015) or `entrant` |
| `B04_entry_and_exit_by_year.csv` | Applicants active, new to the sector, new to patenting and leaving, per year |
| `B05_subfield_growth.csv` | Families per CPC group in 2013–2017 and 2018–2022, and the growth in % |
| `B06_china_share.csv` | Share of families with a Chinese applicant, and with a filing in China |
| `C01`–`C06` | Enel's own patents in the sector: names, rank, timing, technologies. `rta` above 1 means Enel is more specialised in a subfield than the sector. |

Figures A1–A3 of the appendix (`outputs/step2/figures/appendix_A*.png`) are drawn from `B02`, `B03` and `B05`.

## 5. Step 3 · Present score · `present_scores.csv`

One row per company, based on families with priority year 2010–2018. This file and those of Steps 4–5 in sections 6 and 7 are in `results/`.

| Column | Meaning |
|---|---|
| `firm` | Harmonised company name |
| `families` | The company's families in the window |
| `volume` | Its share of all families in the window (0–1) |
| `influence` | Citing families within 5 years of publication, divided by the average of similar families (same priority year and CPC subclass); 1 = average |
| `success` | Share of its national applications that were granted (0–1) |
| `success_n_apps` | Number of applications behind `success` |
| `globalization` | Average number of national offices per family |
| `score` | Each indicator divided by its average over the companies, weighted 25% each; 100 = average company |
| `rank` | 1 = highest score |

`present_scores_robustness.csv` gives each company's rank under other weights and methods. `present_scores_excluded.csv` lists the state-owned companies left out, with the reason (`why`).

## 6. Step 4 · Future score

**`future_scores.csv`**: one row per company of the quadrant, based on families with priority year 2023–2025.

| Column | Meaning |
|---|---|
| `newest_families` | The company's families in 2023–2025 |
| `mean`, `sum`, `top_decile`, `max`, `top3` | The model's probabilities of becoming highly cited, combined per company: average, sum, share of its families in the sector's top 10%, highest, average of the three highest |
| `prediction_based` | `top3`, scaled so that 100 = average company. **This is the future score.** |
| `novelty`, `far_novelty` | Share of its newest families with a technology combination new to the sector, and with one across two CPC sections |
| `originality` | Average originality of its newest families (0–1) |
| `science` | Share of its newest families that cite non-patent literature |
| `growth` | Its newest families against its families of the four years before, relative to the sector; 1 = grows like the sector |
| `rule_based` | The five columns above combined with equal weights, as a comparison |
| `present`, `future`, `quadrant` | Present score, future score and the resulting quadrant |

`future_scores_all.csv` has the same combined probabilities for every investable company with at least 5 newest families; `score` is on the same scale and `in_quadrant` marks the companies of the quadrant.

**`future_scores_evaluation.csv`**: the test of the models on 2019–2022.

| Column | Meaning |
|---|---|
| first column | Model or baseline |
| `average_precision`, `roc_auc` | Quality of the ranking; higher is better |
| `k` | Number of top picks: 10% of the test families |
| `precision_at_k`, `recall_at_k` | Share of the top picks that became highly cited, and share of all highly cited families among the top picks |
| `lift` | `average_precision` against a random pick |
| `best` | The model used for the score |

`future_scores_horizons.csv`, `_extras.csv` and `_text_check.csv` hold the average precision of further checks, explained in the technical appendix, sections 4.3 and 4.5.

**`outputs/tables/step4_families.csv`** (not in Git): one row per family, the input of the model.

| Column | Meaning |
|---|---|
| `docdb_family_id`, `priority_year`, `published` | Family ID, earliest priority year, year of first publication |
| `n_inventors`, `n_applicants` | Number of distinct inventors and applicants |
| `academic` | 1 if a university or public research body is an applicant |
| `family_size_pub`, `pct_pub` | Offices where the family was filed by its first publication; 1 if it had a PCT application by then |
| `backward_pat`, `backward_npl` | Patents and non-patent documents it cites (search phase only) |
| `originality` | Spread of the cited patents over CPC subclasses (0–1); empty with fewer than 2 cited patents |
| `new_pair`, `new_pair_far` | 1 if it combines two CPC main groups for the first time in the sector, and across two CPC sections |
| `n_groups`, `n_subclasses` | Number of CPC main groups and subclasses |
| `cn_only`, `y02e` | Filed only in China; carries the climate tag Y02E |
| `fwd_h3`, `fwd_h5` | Citing families within 3 and 5 years of the priority year |

`outputs/tables/step4_family_firms.csv` (not in Git) links each `docdb_family_id` to its `firm`.

## 7. Step 5 · Magic Quadrant · `quadrant.csv`

| Column | Meaning |
|---|---|
| `firm` | Harmonised company name |
| `present`, `future` | The scores of Steps 3 and 4; 100 = average company |
| `past_families`, `newest_families`, `families` | Families in 2010–2018, 2023–2025 and 2010–2025 |
| `quadrant` | `Leader`, `Challenger`, `Visionary` or `Niche player`, cut at the median of both scores |
| `large` | Too large for Enel to buy (list in `config/sector.yaml`) |
| `advice` | First hint from the position: `acquisition target?`, `partner?` or empty. The decision is Step 6. |
| `few_patents` | The position rests on few families: 1–4 newest, or fewer than 10 in 2010–2018 |
| `stability` | Share of the 54 alternative settings in which the company stays in the same quadrant (0–1) |
| `other_quadrant` | The quadrant it moves to most often otherwise |

`quadrant_stability.csv` gives the quadrant in each of the 54 settings (present setting | future setting).

## 8. Step 6 · Core signals and fit with Enel

**`outputs/tables/core_signals.csv`**: one row per compared company, families with priority year 2000–2025.

| Column | Meaning |
|---|---|
| `families` | The company's families |
| `cpc_subclasses`, `cpc_effective_number` | Number of CPC subclasses, and the equivalent number if all were used equally |
| `families_per_year_complete` | Average families per year from the company's first family to 2022 |
| `families_recent`, `inventors` | Families in 2023–2025; number of inventor records (one person can have several) |
| `first_family_year`, `years_active` | First priority year in the sector; years from then to 2022 |
| `left_censored` | True if the first year is 2000–2004, so the company may have started earlier |
| `recent_testable` | Recent families with at least two CPC subclasses |
| `recent_with_new_pair`, `share_recent_with_new_pair_(firm)` | Of these, how many combine two subclasses for the first time for this company, and their share |

`core_signals_top_subclasses.csv` lists each company's five main CPC subclasses, with families and share. `core_signals_robustness.csv` has the columns above again, with Sungrow's name variants added to Sungrow.

**`outputs/tables/step6_enel_classes.csv`**: Enel's whole patent portfolio, all technologies and years. `cpc_class` is the CPC subclass; `families` and `applns` are Enel's families and applications in it.

**`outputs/tables/step6_enel_subfields.csv`**: Enel's families and applications in the five subfields of slide 8 (`cpc_code`), counted over all its patents, not only those in the storage dataset.

**`outputs/tables/step6_enel_overlap.csv`**: one row per company of the quadrant, families with priority year 2010–2025.

| Column | Meaning |
|---|---|
| `firm`, `quadrant` | Harmonised company name and its quadrant (Step 5) |
| `advice_detail` | Step 5's first hint, with a note if the position rests on few patents |
| `quad_families`, `step4_fam_win` | The company's families in Step 5 and in this comparison; the two are equal |
| `n_groups_win` | CPC main groups of the company's families |
| `shared_enel_all_years`, `added_to_enel_all_years` | How many of them Enel also has in any of its patents, and how many it does not have (appendix 6.2) |
| `shared_enel_tot_2010`, `cov_enel_tot_pct` | How many of them Enel also has in any patent filed since 2010, and their share in % |
| `shared_enel_quad_2010`, `cov_enel_quad_pct`, `shared_quad_group_ids` | The same, counting only Enel's storage families; the list of shared groups |
| `avg_priority_year` | Average priority year of the company's families |

**`outputs/tables/step6_firm_groups.csv`**: one row per CPC main group (`group`) of the recommended company, with its `category` in the appendix. The other columns say whether Enel has the group in any patent (`in_enel_all_years`), in patents filed since 2010 (`in_enel_since_2010`) and in its storage families (`in_enel_sector_families`).

**`outputs/tables/step6_specialisation.csv`**: one row per company of the quadrant and technology, families with priority year 2010–2025.

| Column | Meaning |
|---|---|
| `cpc` | `H02M` power conversion, `H01M` batteries, `H02M7` inverters (AC/DC conversion, a main group of H02M) |
| `firm`, `firm_families` | Harmonised company name and its families |
| `families_in_class`, `share_of_firm_pct` | The company's families in this technology, and their share in % |
| `share_of_sector_pct` | The share of this technology in all the sector's families, in % |
| `active_years` | Number of priority years with at least one such family |
| `rta` | Revealed Technological Advantage: the company's share divided by the sector's share. Above 1 = specialised. |
| `rank_companies` | Rank by `families_in_class` among all companies of the sector, also those outside the quadrant; empty if the company has none |
