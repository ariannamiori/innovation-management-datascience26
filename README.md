# Team 27 · Utility-scale energy storage for Enel

Code of the project work for *Innovation Management*, Politecnico di Torino, A.Y. 2026/27.

The pipeline works with PATSTAT on the EPO Technology Intelligence Platform (TIP). It:

- builds the sector's patent families;
- describes the sector and its competition;
- scores the companies on how strong they are today and how promising their new inventions are;
- places them on a Magic Quadrant;
- gathers the evidence behind the recommendation to Enel.

Every number and figure in the deck comes from this repository. Every choice is explained in the technical appendix, and the files in `docs/` repeat these explanations next to the code.

## Run everything

On TIP, in a terminal:

```bash
git clone https://github.com/ariannamiori/innovation-management-datascience26.git
cd innovation-management-datascience26
git checkout v1.0-submission      # the submitted version
pip install -r requirements.txt
python run_all.py
```

`run_all.py` runs the steps of the [pipeline](#pipeline) in order, starting from the cleaned extract `data/dataset_V6.csv`. Run every command from the top folder of the repository.

| Command | What it does |
|---|---|
| `python run_all.py` | Runs harmonisation and Steps 1–6 from the cleaned extract, then the appendix checks and the tests |
| `python run_all.py --step0` | Rebuilds the extract from PATSTAT first (Step 0; slow) |
| `python run_all.py --steps 3 4 5` | Runs only the steps you name |
| `python run_all.py --list` | Lists the steps, their scripts and whether they are ready |

The run stops at the first step that fails, because later steps read the outputs of earlier ones. Step 3 reads its companies from `config/firms_to_score.csv`.

A run writes to `outputs/`, which is not in Git. The results of the submitted run are in [`results/`](results/README.md).

**Without TIP.** PATSTAT can only be reached on TIP, and the extract is not in this repository (see [Data](#data)). Without TIP you can still:

- read the submitted results in `results/`;
- check that the code still gives them, with `pytest tests/`.

## Pipeline

| Step | Script | Runs on | Main output | Explained in |
|---|---|---|---|---|
| 0 · Dataset | `src/00_dataset.py` | TIP | the cleaned extract: one row per patent family | appendix 1–3 |
| 1 · Sector description | `src/01_description.py` | TIP | `step1/`: volume, growth, technology mix, filing offices, applicant countries | appendix 4 |
| Harmonisation | `src/export_firm_names.py`, then `src/harmonize_firms.py` | TIP, then anywhere | `outputs/tables/firm_map.csv`: applicant name → company | `docs/harmonize_firms.md`, appendix 5 |
| 2 · Competition | `src/02_competition.py` | TIP | `step2/`: top applicants, concentration, entry and exit, growing subfields, Enel's own profile | top of the script |
| 3 · Present score | `src/03_present_score.py` | TIP | `present_scores.csv`, `step3_present_score.png` | `docs/03_present_score.md`, appendix 6 |
| 4 · Future score | `src/04_future_score.py` | TIP the first time (builds a cache), then anywhere | `future_scores.csv`, `step4_*.png` | `docs/04_future_score.md`, appendix 7 |
| 5 · Magic Quadrant | `src/05_quadrant.py` | anywhere | `quadrant.csv`, `step5_magic_quadrant*.png` | `docs/05_quadrant.md`, appendix 8 |
| 6 · Recommendation | `src/06_recommendation.py` | TIP | `core_signals.csv`: scope, size, experience and new combinations of the compared companies; `step6_*.csv`: Enel's patents and what each company shares with them | top of the script, appendix 6 |
| Appendix checks | `src/appendix_checks.py` | anywhere (some parts need the TIP caches) | `docs/appendix/appendix_checks.txt` | appendix 5–8 |

The PEST analysis (Step 2) is desk research with cited sources. It is in the deck and the appendix and has no code.

Each script describes its inputs, outputs and options at the top of the file. Harmonisation and Steps 3–5 also print the numbers behind their choices, and the printouts of the submitted run for Steps 3–5 are in `results/run_step*.txt`.

## Still to add before the `v1.0-submission` tag

<!-- Delete this section once everything is in. -->

- [ ] **Full run on TIP:** run `python run_all.py` once from start to end. Steps 1, 2 and 6 were moved into `src/` and have not run on TIP from there yet.
- [ ] **Slide 5 figure:** Step 1 draws the technology mix of all subclasses for 2000–2025. If the H02J figure on the slide (2015–2022) was made elsewhere, add its code to `src/01_description.py`.
- [ ] **Companies of Step 6 in the config:** move the list in the CONFIG block of `06_recommendation.py` to `config/sector.yaml`.
- [ ] **Step 6 specialisation:** add the code behind the specialisation scores (RTA) of appendix 6.2 and 6.3 and the inverter counts (H02M7) on slide 19. No script calculates them yet.
- [ ] **Step 0 query in the config:** move the CPC codes and keywords from `00_dataset.py` to `config/sector.yaml`. The kickoff asks for query, windows and weights in one file.
- [ ] **Step 0 validation file:** commit the hand-labelled sample of 100 families (`dataset_from2000_semantic_random_100.csv`; Step 0 reads it from `outputs/step0/supporting/`), because the precision cannot be reproduced without it.
- [ ] **Shared helpers:** remove the unused stubs in `src/common.py`, or fill them in.

## Data

PATSTAT extracts stay on TIP and are not committed.

| File | In Git | What it is |
|---|---|---|
| `data/dataset_V6.csv` | no | The cleaned extract from Step 0. It has one row per DOCDB family (28,388 families, first filed in 2000 or later), with one representative application and its title and abstract. Later steps only need the column `docdb_family_id`. |
| `data/sample.csv` | yes | 20 real rows of the extract with shortened abstracts, to show the format |
| `data/families.csv` | no | An earlier family list (v4, 6,838 families), kept for comparison |
| `outputs/tables/step4_*.csv` | no | Step 4's cache from PATSTAT. With it, Steps 4–5 and the appendix checks run without TIP. |
| `outputs/tables/firm_map.csv` | yes | Applicant name → company, with the rule and the evidence for each merge |
| `config/firms_to_score.csv` | yes | The 21 companies proposed for scoring; 18 have families in 2010–2018 and are in the quadrant |
| `data/PATSTAT_500_label_datav4.csv` | yes | The course's gold standard for company names, used to check the harmonisation |
| `results/` | yes | The results of the submitted run for Steps 3–5 |

**What every column means:** [`docs/data_dictionary.md`](docs/data_dictionary.md).

## Configuration

The choices of harmonisation and Steps 3–5 live in `config/sector.yaml`, with a comment on their reason: the PATSTAT environment, the time windows, the rule for which companies Enel can buy or partner with, and the indicator weights. The path of the dataset, which every step reads, is there too. Steps 0, 1, 2 and 6 keep their other choices near the top of their script.

## Tests

```bash
pytest tests/
```

The tests check two things:

- the indicator functions of harmonisation and Steps 3–5, on small hand-made data with known answers;
- that the code and config still give the results in `results/`.

They run without TIP.

## Folders

```
├── README.md
├── run_all.py            one command for the whole pipeline
├── requirements.txt      versions of the final run (Python 3.12 on TIP)
├── config/               sector.yaml (every choice), firms_to_score.csv
├── data/                 sample and gold standard; the cleaned extract goes here (not in Git)
├── src/                  one script per step, numbered in run order
├── tests/                unit tests and the check of the submitted results
├── docs/                 every choice and its reason, per step; appendix/ = sections of the technical appendix
├── outputs/              what a run writes (not in Git, except firm_map.csv)
├── results/              the submitted results of Steps 3–5
└── notebooks/            each member's exploration; not part of the pipeline
```

## Notebooks and credits

[`notebooks/`](notebooks/) holds the team's own work from the tutorials, before the code moved into `src/`. The pipeline does not use it. Some of these notebooks start from the course notebooks, which build on the EPO TIP training materials; see the [terms of use](notebooks/LICENSE.md). The gold standard in `data/` also comes from the course.

## Use of generative AI

The contributions of each member and the use of generative AI are described in the technical appendix, section 10.
