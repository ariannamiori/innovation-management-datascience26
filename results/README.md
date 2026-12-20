# Results of the submitted run

- **Steps 3–5** are in this folder, locked on 2026-12-15. The full run on TIP of 2026-12-20 gave the same files again, byte for byte.
- **Steps 0, 1, 2 and 6** are in [`step0/`](step0/), [`step1/`](step1/), [`step2/`](step2/) and [`step6/`](step6/), from the run of 2026-12-20.

What every column means: [`docs/data_dictionary.md`](../docs/data_dictionary.md).

## Steps 3–5 (locked 2026-12-15)

A copy of the final run on TIP (PATSTAT PROD). No script writes to this folder. **Use these files for Step 6, the deck and the appendix**, not your own `outputs/`. `tests/test_indicators.py` fails if the code or the config no longer gives these results.

**Start with `quadrant.csv`** and `step5_magic_quadrant.png`.

| File | What it holds | Explained in |
|---|---|---|
| `quadrant.csv` | one row per firm (18): both scores, families, quadrant, first advice, stability | `docs/05_quadrant.md` |
| `quadrant_stability.csv` | the quadrant of each firm in each of the 54 settings | `docs/05_quadrant.md` |
| `step5_magic_quadrant.png` | the full figure (docs, appendix) | `docs/05_quadrant.md` |
| `step5_magic_quadrant_deck.png` | the same quadrant at slide size, for the deck, drawn from `quadrant.csv` (added 2026-12-16, results unchanged) | `docs/05_quadrant.md` |
| `present_scores.csv` | Step 3: the four indicators, score, rank | `docs/03_present_score.md` |
| `step3_present_score.png` | the ranking as a bar chart, drawn from `present_scores.csv` (added 2026-12-16, scores unchanged) | `docs/03_present_score.md` |
| `present_scores_robustness.csv`, `present_scores_excluded.csv` | ranks under other settings · state firms left out, and why | `docs/03_present_score.md` |
| `future_scores.csv` | Step 4: prediction-based and rule-based score of the 18 firms | `docs/04_future_score.md` |
| `future_scores_all.csv` | every investable firm with 5 or more families in 2023–25 | `docs/04_future_score.md` |
| `future_scores_evaluation.csv`, `_extras`, `_horizons`, `_text_check` | the tests of the model | `docs/04_future_score.md` |
| `step4_precision_recall.png`, `step4_importance.png` | figures of the model | `docs/04_future_score.md` |
| `step4_top10.png`, `step4_future_score.png` | the model against single indicators and a random pick · the future ranking; drawn from the CSV files (added 2026-12-16, scores unchanged) | `docs/04_future_score.md` |
| `run_step3.txt`, `run_step4.txt`, `run_step5.txt` | everything the final run printed | |

**Before quoting a firm, read its `few_patents` and `stability` columns.** "acquisition target?" and "partner?" are first hints from the position on the quadrant; the decision is Step 6.

## Steps 0, 1, 2 and 6 (run of 2026-12-20)

| Folder | What it holds | Used in the deck on |
|---|---|---|
| `step0/` | families kept at each stage of the search, families per technology, recovery of the 191 known families | slide 3 |
| `step1/` | volume, growth, technology mix, filing offices, applicant countries, protection of Chinese families abroad; figures | slides 4 and 5 |
| `step2/` | overview of the applications (`A…`), concentration, top applicants, entry and growing subfields (`B…`), Enel in the sector (`C…`); figures; `answers.md` sums them up | slides 7 and 8 |
| `step6/` | `core_signals*.csv`: scope, size, experience and new combinations; `step6_enel_*.csv`: Enel's patents and what each company shares with them; `step6_specialisation.csv`: RTA and number of families in power conversion, batteries and inverters | slides 8, 17 and 19 |

Step 6 ran a second time on TIP the same day, to add `step6_enel_subfields.csv`, `step6_specialisation.csv` and the two `…_all_years` columns of `step6_enel_overlap.csv`. Everything else came out the same.

Added after the run: `step2/appendix_A1…A3_*.png`, figures A1–A3 of the appendix, drawn with `src/02_competition.py` from the tables `B02`, `B03` and `B05` of the run.

The family-level tables from PATSTAT are not here: this repository is public. For the same reason, two tables of Step 2 are left out: all applicants (`B03_all_applicants`, which can name private persons) and the list of Enel's families (`C06_client_families_summary`).
