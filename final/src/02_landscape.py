#!/usr/bin/env python
"""
Step 2 of the PW · Competitive landscape (final script, merged from tutorial notebooks 10 and 11)

Part A  Patent attributes      : checks of the PATSTAT attributes behind Steps 0-1 (notebook 10)
Part B  Competitive landscape  : applicants, concentration, entry/exit, subfields, PEST (notebook 11)
Part C  Client profile         : where the bank's client sits in the sector (no longer in notebook 11: off by default)
Optional  gold-standard name harmonisation test and replication of Liston-Heyes & Pilkington (2004)

Figures A1-A3 of the technical appendix (section 2) are appendix_A1_*, appendix_A2_* and appendix_A3_*.png.

Run on TIP (needs the epo.tipdata package), from the folder that contains dataset_V6.csv:
    python 02_landscape.py
Optionally ENV can be set from the command line:   python 02_landscape.py TEST

Everything that changes between teams or sectors is in the CONFIG block below.
All tables are saved to outputs/step2/tables and all figures to outputs/step2/figures.
Develop with ENV = "TEST", switch to "PROD" for the final numbers.
"""
from __future__ import annotations

import os
import re
import sys
import unicodedata
from datetime import date
from math import comb
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no display on TIP: figures are saved, not shown
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter
from scipy import stats
from sqlalchemy import case, func, or_

from epo.tipdata.patstat import PatstatClient
from epo.tipdata.patstat.database.models import (
    TLS201_APPLN,        # applications
    TLS202_APPLN_TITLE,  # titles
    TLS203_APPLN_ABSTR,  # abstracts
    TLS206_PERSON,       # persons: standardised name, sector, country
    TLS207_PERS_APPLN,   # person <-> application links (applicant / inventor)
    TLS209_APPLN_IPC,    # IPC classification (replication only)
    TLS211_PAT_PUBLN,    # publications: grants and their dates (replication only)
    TLS224_APPLN_CPC,    # CPC classification
)

try:  # optional: only needed for NAME_METHOD = "cleanco" and for the gold-standard test
    from cleanco import basename
except ImportError:  # pip install cleanco
    basename = None

# =====================================================================================
# CONFIG
# =====================================================================================
ENV = "PROD"                         # "TEST" while developing, "PROD" for final numbers

# ---- what to run -------------------------------------------------------------------
RUN_ATTRIBUTES = True                # Part A (descriptive checks, notebook 10)
RUN_GOLD_STANDARD = False            # optional: test name-harmonisation methods (needs GOLD_STANDARD_FILE)
RUN_REPLICATION = False              # optional: replicate Liston-Heyes & Pilkington (2004) on fuel cells
RUN_CLIENT_PROFILE = False           # Part C (client in the sector): the Enel cells were removed from notebook 11
RUN_EXTRA_FIGURES = True             # the three appendix figures extra_01/03/04, drawn from the saved tables (see make_extra_figures)

# ---- sector and data ---------------------------------------------------------------
SECTOR_NAME = "Utility-Scale Energy Storage"
DATASET_FILE = "dataset_V6.csv"      # merged Step 0/1 CSV with at least docdb_family_id and a first-filing-year column
CLIENT_NAME = "Enel"                 # the bank's client for this sector
CLIENT_PATTERN = r"\bENEL\b"         # regex on harmonised applicant names (ENEL SPA, ENEL GREEN POWER, ...)

YEAR_MIN, YEAR_MAX = 2000, 2025
LAST_COMPLETE_YEAR = YEAR_MAX - 3    # the last 3 priority years are incomplete (18-month publication lag)
IPR_TYPE = "PI"                      # patents of invention only for the Step 2 analysis
PI_ONLY_SCOPE = False                # Part A scope: False keeps utility models (UM), as in notebook 10
SPLIT_YEAR = 2015                    # incumbents file before SPLIT_YEAR, entrants from SPLIT_YEAR on
WINDOW = 3                           # years per window when following concentration over time
TOP_N = 15                           # rows in the tables of top applicants
DUMMY_APPLN_ID = 900_000_000         # appln_id >= this are PATSTAT dummy applications
IP5 = ["CN", "EP", "JP", "KR", "US"]
GRANT_MATURE_MAX = LAST_COMPLETE_YEAR - 3   # grant rates only on filings old enough to have been decided
EXAMPLE_CPC_PREFIX = "F02C6/16"      # example subfield for the Part A time series / universities (blanks removed)
MIN_CLIENT_FAMILIES = 5              # minimum client families in a subfield to compute its RTA

# ---- applicant names ---------------------------------------------------------------
NAME_METHOD = "dictionary"           # fallback if the team map is missing: "psn", "dictionary" or "cleanco"
HARMONIZE_SRC = os.environ.get("HARMONIZE_SRC", "/home/jovyan/innovation-management-datascience26/final/src")  # folder with harmonize_firms.py (also searched: this script's folder)
GOLD_STANDARD_FILE = "PATSTAT_500_label_datav4.csv"

# ---- replication of Liston-Heyes & Pilkington (2004) -------------------------------
REPL_OFFICE = "US"
REPL_GRANTED = (date(1976, 1, 1), date(2002, 12, 31))
REPL_KEYWORDS = ("fuel cell",)
REPL_CLASSES = ("H01M8",)
REPL_SELECTION = "keywords or classes"   # "keywords", "classes" or "keywords or classes"
COUNTRY_NAMES = {"AU": "Australia", "CA": "Canada", "FR": "France", "DE": "Germany", "IL": "Israel",
                 "IT": "Italy", "JP": "Japan", "NL": "Netherlands", "SE": "Sweden", "CH": "Switzerland",
                 "GB": "UK", "US": "USA"}

# ---- outputs -----------------------------------------------------------------------
OUTPUT_DIR = Path("outputs/step2")
TABLE_DIR = OUTPUT_DIR / "tables"
FIG_DIR = OUTPUT_DIR / "figures"
for _d in (TABLE_DIR, FIG_DIR):
    _d.mkdir(parents=True, exist_ok=True)

ANSWERS: list[str] = []              # filled by answer_box(), written to outputs/step2/answers.md


# =====================================================================================
# GENERIC HELPERS
# =====================================================================================
def show(name: str, df: pd.DataFrame, index: bool = True) -> pd.DataFrame:
    """Print a table and save it as CSV in outputs/step2/tables."""
    print(f"\n--- {name} ---")
    with pd.option_context("display.max_columns", 50, "display.width", 200, "display.max_colwidth", 80):
        print(df.to_string(max_rows=60, index=index))
    df.to_csv(TABLE_DIR / f"{name}.csv", index=index)
    return df


def save_fig(fig, name: str) -> None:
    path = FIG_DIR / f"{name}.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"[figure saved] {path}")


def answer_box(title: str, *paragraphs: str) -> None:
    """Print (and store) the short written answer to a Step 2 question."""
    text = f"**{title}**\n\n" + "\n\n".join(paragraphs)
    print("\n" + "=" * 90 + f"\n{title}\n" + "\n".join(paragraphs) + "\n" + "=" * 90)
    ANSWERS.append(text)


def fid_filter(ids):
    """OR-of-chunks filter on docdb_family_id, so lists of >1,000 ids never exceed SQL limits."""
    ids = [int(i) for i in ids]
    chunks = [ids[i:i + 1000] for i in range(0, len(ids), 1000)]
    return or_(*(TLS201_APPLN.docdb_family_id.in_(c) for c in chunks))


# =====================================================================================
# APPLICANT NAMES (notebook 11, section 2)
# =====================================================================================
LEGAL_FORMS = {
    "INC", "INCORPORATED", "CORP", "CORPORATION", "CO", "COMPANY", "LTD", "LIMITED", "LLC", "LP", "PLC",
    "GMBH", "AG", "KG", "MBH", "SE", "SA", "SAS", "SPA", "SRL", "BV", "NV", "AB", "AS", "ASA", "OY", "OYJ",
    "KK", "KABUSHIKI", "KAISHA", "LTDA", "PTY", "THE", "AKTIENGESELLSCHAFT", "GESELLSCHAFT",
}


def clean_with_dictionary(name):
    """Method A: upper-case, letters and digits only, drop legal-form words at the start and the end."""
    words = re.sub(r"[^A-Z0-9 ]", " ", str(name).upper()).split()
    while words and words[-1] in LEGAL_FORMS:
        words.pop()
    while words and words[0] in LEGAL_FORMS:
        words.pop(0)
    return " ".join(words)


def clean_with_cleanco(name):
    """Method B: cleanco removes legal forms (also 'S.p.A.', 'N.V.'), then method A."""
    if basename is None:
        raise ImportError("cleanco is not installed: pip install cleanco")
    return clean_with_dictionary(basename(str(name)))


def get_name_function():
    """The team harmonisation map (harmonize_firms.firm_of) if available, else NAME_METHOD."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))          # harmonize_firms.py next to this script
    if HARMONIZE_SRC and Path(HARMONIZE_SRC).exists():
        sys.path.insert(0, str(HARMONIZE_SRC))
    try:
        from harmonize_firms import firm_of
        print("Applicant names: using the team map harmonize_firms.firm_of")
        return firm_of
    except ImportError:
        print(f"WARNING: harmonize_firms not found, falling back to NAME_METHOD = '{NAME_METHOD}'")
        return {"dictionary": clean_with_dictionary, "cleanco": clean_with_cleanco}.get(NAME_METHOD, lambda n: n)


def applicant_type(psn_sector):
    """Translate the PATSTAT psn_sector into the types used in the deck."""
    s = str(psn_sector).upper()
    if "UNIVERSITY" in s:
        return "university"
    if "COMPANY" in s:
        return "firm"
    if "GOV" in s:
        return "government / non-profit"
    if "HOSPITAL" in s:
        return "hospital"
    if "INDIVIDUAL" in s:
        return "individual"
    return "unknown"


def prepare_applicants(raw: pd.DataFrame, name_fn) -> pd.DataFrame:
    """From (unit_id, year, person) rows to one row per (unit_id, applicant) with type and country."""
    df = raw.copy()
    df["applicant"] = df["psn_name"].map(name_fn)                  # 1. consolidated name
    df["type"] = df["psn_sector"].map(applicant_type)              # 2. type of applicant
    df["ctry"] = df["ctry"].replace("", np.nan)                    # 3. most frequent known country
    known = df.dropna(subset=["ctry"]).drop_duplicates(["unit_id", "applicant", "ctry"])
    main_country = known.groupby("applicant")["ctry"].agg(lambda c: c.value_counts().index[0])
    df["ctry"] = df["applicant"].map(main_country)
    return df[["unit_id", "year", "applicant", "type", "ctry"]].drop_duplicates(["unit_id", "applicant"])


# =====================================================================================
# CONCENTRATION MEASURES (notebook 11, section 3)
# =====================================================================================
def concentration_ratio(patents_per_firm, k):
    largest_first = np.sort(patents_per_firm)[::-1]
    return largest_first[:k].sum() / largest_first.sum() * 100


def herfindahl(patents_per_firm):
    shares = np.asarray(patents_per_firm) / np.sum(patents_per_firm)
    return np.sum(shares ** 2)


def coefficient_of_variation(patents_per_firm):
    x = np.asarray(patents_per_firm, dtype=float)
    return x.std(ddof=1) / x.mean()


def lorenz_curve(patents_per_firm):
    x = np.sort(patents_per_firm)
    share_of_firms = np.arange(0, len(x) + 1) / len(x)
    share_of_patents = np.concatenate([[0], np.cumsum(x) / x.sum()])
    return share_of_firms, share_of_patents


def gini(patents_per_firm):
    share_of_firms, share_of_patents = lorenz_curve(patents_per_firm)
    widths = np.diff(share_of_firms)
    heights = (share_of_patents[1:] + share_of_patents[:-1]) / 2
    return (0.5 - np.sum(widths * heights)) / 0.5


def lotka(patents_per_firm):
    """Slope (and p-value) of log f(n) on log n, f(n) = number of firms with n patents."""
    f = pd.Series(patents_per_firm).value_counts().sort_index()
    if len(f) < 3:
        return np.nan, np.nan
    fit = stats.linregress(np.log(f.index), np.log(f.values))
    return fit.slope, fit.pvalue


def six_measures(patents_per_firm):
    lotka_slope, lotka_pvalue = lotka(patents_per_firm)
    return {
        "firms": len(patents_per_firm),
        "patents (sum over firms)": int(np.sum(patents_per_firm)),
        "CV": coefficient_of_variation(patents_per_firm),
        "CR4 (%)": concentration_ratio(patents_per_firm, 4),
        "CR8 (%)": concentration_ratio(patents_per_firm, 8),
        "HH": herfindahl(patents_per_firm),
        "1/HH": 1 / herfindahl(patents_per_firm),
        "Lotka L": lotka_slope,
        "Lotka p-value": lotka_pvalue,
        "Gini": gini(patents_per_firm),
    }


# =====================================================================================
# PART A · PATENT ATTRIBUTES (notebook 10)
# =====================================================================================
def load_dataset():
    """Read the merged Step 1 CSV and report the family counts by year BEFORE any cutoff."""
    df_raw = pd.read_csv(DATASET_FILE, low_memory=False)
    year_col = "family_first_filing_year" if "family_first_filing_year" in df_raw.columns else "appln_filing_year"
    df_raw["docdb_family_id"] = pd.to_numeric(df_raw["docdb_family_id"], errors="coerce")
    df_raw[year_col] = pd.to_numeric(df_raw[year_col], errors="coerce")
    yearly = (df_raw.dropna(subset=["docdb_family_id", year_col])
              .groupby(year_col)["docdb_family_id"].nunique().sort_index())
    print("=== UNIQUE FAMILIES BY FIRST-FILING YEAR (LAST 10 YEARS) ===")
    print(yearly.tail(10).to_string())
    return df_raw, year_col


def attribute_scope(df_raw, year_col):
    """Family ids in scope for Part A (YEAR_MIN..LAST_COMPLETE_YEAR, optionally patents of invention only)."""
    mask = df_raw[year_col].between(YEAR_MIN, LAST_COMPLETE_YEAR)
    if PI_ONLY_SCOPE and "ipr_type" in df_raw.columns:
        mask &= df_raw["ipr_type"].str.strip().eq("PI")
    fam = df_raw[mask].dropna(subset=["docdb_family_id"]).drop_duplicates(subset=["docdb_family_id"])
    ids = fam["docdb_family_id"].astype(int).tolist()
    print(f"\nPart A scope: {len(ids):,} unique DOCDB families ({YEAR_MIN}-{LAST_COMPLETE_YEAR}, PI_ONLY={PI_ONLY_SCOPE})")
    return ids


def run_attributes(patstat, db, family_ids):
    ff = fid_filter(family_ids)
    real = TLS201_APPLN.appln_id < DUMMY_APPLN_ID            # exclude dummy applications
    pi = TLS201_APPLN.ipr_type == "PI"
    n_fam = len(family_ids)

    # ---- 3.1 identifiers: dummy applications and PI share ------------------------------
    q = (db.query(
        func.count(func.distinct(TLS201_APPLN.docdb_family_id)).label("unique_families"),
        func.count(TLS201_APPLN.appln_id).label("all_applications"),
        func.sum(case((TLS201_APPLN.ipr_type == "PI", 1), else_=0)).label("pi_applications"),
        func.sum(case((TLS201_APPLN.appln_id >= DUMMY_APPLN_ID, 1), else_=0)).label("dummy_applications"),
    ).filter(ff))
    show("A01_applications_overview", patstat.df(q), index=False)

    # ---- 3.2 filing offices ---------------------------------------------------------------
    q = (db.query(
        TLS201_APPLN.appln_auth,
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.count(func.distinct(TLS201_APPLN.docdb_family_id)).label("families"),
        func.sum(case((TLS201_APPLN.ipr_type == "PI", 1), else_=0)).label("pi_applications"),
        func.sum(case((TLS201_APPLN.ipr_type == "UM", 1), else_=0)).label("um_applications"),
    ).filter(ff, real).group_by(TLS201_APPLN.appln_auth)
        .order_by(func.count(func.distinct(TLS201_APPLN.docdb_family_id)).desc()).limit(20))
    by_auth = patstat.df(q)
    by_auth["share_of_families_%"] = (by_auth["families"] / n_fam * 100).round(1)
    show("A02_filing_offices_top20", by_auth, index=False)
    ax = by_auth.plot.bar(x="appln_auth", y="families", legend=False, figsize=(10, 4))
    ax.set(xlabel="Filing office (appln_auth)", ylabel="DOCDB families",
           title=f"Top 20 filing markets in {SECTOR_NAME} ({YEAR_MIN}-{LAST_COMPLETE_YEAR})")
    plt.tight_layout()
    save_fig(ax.figure, "A02_filing_offices_top20")

    # ---- 3.3 kind of right ------------------------------------------------------------------
    q = (db.query(
        TLS201_APPLN.ipr_type, TLS201_APPLN.appln_kind,
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.count(func.distinct(TLS201_APPLN.docdb_family_id)).label("families"),
    ).filter(ff, real).group_by(TLS201_APPLN.ipr_type, TLS201_APPLN.appln_kind)
        .order_by(func.count(TLS201_APPLN.appln_id).desc()).limit(15))
    show("A03_ipr_type_and_kind", patstat.df(q), index=False)

    q = (db.query(
        TLS201_APPLN.appln_auth, TLS201_APPLN.ipr_type,
        func.count(TLS201_APPLN.appln_id).label("applications"),
    ).filter(ff, real, TLS201_APPLN.appln_auth.in_(IP5)).group_by(TLS201_APPLN.appln_auth, TLS201_APPLN.ipr_type))
    ipr = patstat.df(q)
    ipr_share = ipr.pivot(index="appln_auth", columns="ipr_type", values="applications").fillna(0)
    show("A04_ipr_share_by_ip5_office", ipr_share.div(ipr_share.sum(axis=1), axis=0).round(3))

    # ---- 3.4 dates: priority year distribution + filing vs priority year ----------------------
    q = (db.query(
        TLS201_APPLN.earliest_filing_year,
        func.count(func.distinct(TLS201_APPLN.docdb_family_id)).label("families"),
    ).filter(ff, real, TLS201_APPLN.earliest_filing_year < 9999)
        .group_by(TLS201_APPLN.earliest_filing_year).order_by(TLS201_APPLN.earliest_filing_year))
    year_dist = patstat.df(q)
    print(f"Min year: {year_dist['earliest_filing_year'].min()}, Max year: {year_dist['earliest_filing_year'].max()}")
    show("A05_families_by_priority_year", year_dist, index=False)

    q1 = (db.query(TLS201_APPLN.appln_filing_year, func.count(TLS201_APPLN.appln_id).label("applications"))
          .filter(ff, real, pi, TLS201_APPLN.appln_filing_year.between(YEAR_MIN, LAST_COMPLETE_YEAR))
          .group_by(TLS201_APPLN.appln_filing_year))
    by_filing = patstat.df(q1).set_index("appln_filing_year")
    q2 = (db.query(
        TLS201_APPLN.earliest_filing_year,
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.count(func.distinct(TLS201_APPLN.docdb_family_id)).label("families"),
    ).filter(ff, real, pi, TLS201_APPLN.earliest_filing_year.between(YEAR_MIN, LAST_COMPLETE_YEAR))
        .group_by(TLS201_APPLN.earliest_filing_year))
    by_priority = patstat.df(q2).set_index("earliest_filing_year")
    years = pd.DataFrame({
        "Apps by appln_filing_year": by_filing["applications"],
        "Apps by earliest_filing_year": by_priority["applications"],
        "Unique families (earliest_filing_year)": by_priority["families"],
    }).sort_index()
    show("A06_filings_vs_families_by_year", years)
    ax = years.plot.bar(figsize=(12, 4.5))
    ax.set(xlabel="Year", ylabel="Count",
           title=f"{SECTOR_NAME} (PI, {YEAR_MIN}-{LAST_COMPLETE_YEAR}): filings vs unique families")
    plt.tight_layout()
    save_fig(ax.figure, "A06_filings_vs_families_by_year")

    # ---- 3.6 DOCDB vs INPADOC families -------------------------------------------------------
    q = (db.query(
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.count(TLS201_APPLN.docdb_family_id.distinct()).label("docdb_families"),
        func.count(TLS201_APPLN.inpadoc_family_id.distinct()).label("inpadoc_families"),
    ).filter(ff, real, pi))
    show("A07_docdb_vs_inpadoc", patstat.df(q), index=False)

    # ---- 3.7 family size ----------------------------------------------------------------------
    q = (db.query(TLS201_APPLN.docdb_family_id,
                  func.max(TLS201_APPLN.docdb_family_size).label("docdb_family_size"))
         .filter(ff, real, pi).group_by(TLS201_APPLN.docdb_family_id))
    fam = patstat.df(q)
    show("A08_family_size_describe", fam["docdb_family_size"].describe().to_frame())
    sizes = fam["docdb_family_size"].clip(upper=10).value_counts().sort_index()
    ax = sizes.plot.bar(figsize=(8, 3.5))
    ax.set(xlabel="docdb_family_size (10 = 10 or more)", ylabel="families",
           title=f"{SECTOR_NAME}: families by size ({YEAR_MIN}-{LAST_COMPLETE_YEAR})")
    plt.tight_layout()
    save_fig(ax.figure, "A08_family_size_distribution")

    # ---- 3.8 grant rate by IP5 office (mature filings only) ------------------------------------
    q = (db.query(
        TLS201_APPLN.appln_auth,
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.sum(case((TLS201_APPLN.granted == "Y", 1), else_=0)).label("granted"),
    ).filter(ff, real, pi, TLS201_APPLN.appln_auth.in_(IP5),
             TLS201_APPLN.appln_filing_year.between(YEAR_MIN, GRANT_MATURE_MAX))
        .group_by(TLS201_APPLN.appln_auth))
    grants = patstat.df(q)
    grants["grant_rate"] = (grants["granted"] / grants["applications"]).round(3)
    show("A09_grant_rate_ip5", grants.sort_values("grant_rate", ascending=False), index=False)

    # ---- 3.9 forward citations by priority year ------------------------------------------------
    q = (db.query(
        TLS201_APPLN.docdb_family_id, TLS201_APPLN.earliest_filing_year,
        func.max(TLS201_APPLN.nb_citing_docdb_fam).label("nb_citing_docdb_fam"),
    ).filter(ff, real, pi).group_by(TLS201_APPLN.docdb_family_id, TLS201_APPLN.earliest_filing_year))
    cit = patstat.df(q)
    summary = cit.groupby("earliest_filing_year")["nb_citing_docdb_fam"].agg(
        families="count", mean="mean", median="median", max="max",
        share_cited=lambda s: (s > 0).mean()).round(2)
    show("A10_forward_citations_by_year", summary)

    # ---- 3.10 applicants / inventors recorded in TLS201 -----------------------------------------
    q = (db.query(
        TLS201_APPLN.appln_auth,
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.sum(case((TLS201_APPLN.nb_applicants == 0, 1), else_=0)).label("zero_applicants"),
        func.avg(TLS201_APPLN.nb_inventors).label("avg_inventors"),
    ).filter(ff, real, TLS201_APPLN.appln_auth.in_(IP5)).group_by(TLS201_APPLN.appln_auth))
    team = patstat.df(q)
    team["share_zero_applicants"] = (team["zero_applicants"] / team["applications"]).round(3)
    show("A11_zero_applicants_by_office", team, index=False)

    # ---- 4 CPC classification -------------------------------------------------------------------
    symbol_no_blanks = func.replace(TLS224_APPLN_CPC.cpc_class_symbol, " ", "")
    q = (db.query(TLS201_APPLN.docdb_family_id, TLS201_APPLN.earliest_filing_year,
                  symbol_no_blanks.label("cpc_symbol"))
         .select_from(TLS224_APPLN_CPC)
         .join(TLS201_APPLN, TLS224_APPLN_CPC.appln_id == TLS201_APPLN.appln_id)
         .filter(ff, real, pi).distinct())
    cpc_df = patstat.df(q)
    cpc_df["cpc_main_group"] = cpc_df["cpc_symbol"].str.split("/").str[0]
    total_pi_families = cpc_df["docdb_family_id"].nunique()
    top_cpc = (cpc_df.groupby("cpc_main_group")["docdb_family_id"].nunique()
               .sort_values(ascending=False).head(15).reset_index(name="families"))
    top_cpc["share_of_dataset_%"] = (top_cpc["families"] / total_pi_families * 100).round(1)
    show("A12_top_cpc_main_groups", top_cpc, index=False)

    q = (db.query(TLS224_APPLN_CPC.appln_id,
                  func.count(TLS224_APPLN_CPC.cpc_class_symbol).label("n_symbols"))
         .join(TLS201_APPLN, TLS201_APPLN.appln_id == TLS224_APPLN_CPC.appln_id)
         .filter(ff, real, pi).group_by(TLS224_APPLN_CPC.appln_id))
    show("A13_cpc_symbols_per_application", patstat.df(q)["n_symbols"].describe().to_frame())

    q = (db.query(TLS224_APPLN_CPC.cpc_class_symbol,
                  func.count(TLS224_APPLN_CPC.appln_id).label("applications"))
         .join(TLS201_APPLN, TLS201_APPLN.appln_id == TLS224_APPLN_CPC.appln_id)
         .filter(ff, real, pi).group_by(TLS224_APPLN_CPC.cpc_class_symbol)
         .order_by(func.count(TLS224_APPLN_CPC.appln_id).desc()).limit(15))
    show("A14_top_cpc_symbols", patstat.df(q), index=False)

    q = (db.query(TLS201_APPLN.earliest_filing_year,
                  func.count(TLS201_APPLN.docdb_family_id.distinct()).label("families"))
         .select_from(TLS224_APPLN_CPC)
         .join(TLS201_APPLN, TLS224_APPLN_CPC.appln_id == TLS201_APPLN.appln_id)
         .filter(ff, real, pi, symbol_no_blanks.like(f"{EXAMPLE_CPC_PREFIX}%"))
         .group_by(TLS201_APPLN.earliest_filing_year).order_by(TLS201_APPLN.earliest_filing_year))
    show(f"A15_example_subfield_{EXAMPLE_CPC_PREFIX.replace('/', '_')}_by_year", patstat.df(q), index=False)

    # ---- 5 titles and abstracts ----------------------------------------------------------------
    q = (db.query(TLS202_APPLN_TITLE.appln_title_lg, func.count(TLS202_APPLN_TITLE.appln_id).label("applications"))
         .join(TLS201_APPLN, TLS201_APPLN.appln_id == TLS202_APPLN_TITLE.appln_id)
         .filter(ff, real).group_by(TLS202_APPLN_TITLE.appln_title_lg)
         .order_by(func.count(TLS202_APPLN_TITLE.appln_id).desc()).limit(10))
    title_lg = patstat.df(q)
    q = (db.query(TLS203_APPLN_ABSTR.appln_abstract_lg, func.count(TLS203_APPLN_ABSTR.appln_id).label("applications"))
         .join(TLS201_APPLN, TLS201_APPLN.appln_id == TLS203_APPLN_ABSTR.appln_id)
         .filter(ff, real).group_by(TLS203_APPLN_ABSTR.appln_abstract_lg)
         .order_by(func.count(TLS203_APPLN_ABSTR.appln_id).desc()).limit(10))
    abstract_lg = patstat.df(q)
    show("A16_title_abstract_languages", pd.concat([title_lg, abstract_lg], axis=1, keys=["titles", "abstracts"]))

    q = (db.query(
        TLS201_APPLN.appln_auth,
        func.count(TLS201_APPLN.appln_id).label("applications"),
        func.count(TLS202_APPLN_TITLE.appln_id).label("with_title"),
        func.sum(case((TLS202_APPLN_TITLE.appln_title_lg == "en", 1), else_=0)).label("with_english_title"),
    ).outerjoin(TLS202_APPLN_TITLE, TLS202_APPLN_TITLE.appln_id == TLS201_APPLN.appln_id)   # keep applications without title
        .filter(ff, real, TLS201_APPLN.appln_auth.in_(IP5)).group_by(TLS201_APPLN.appln_auth))
    titles = patstat.df(q)
    titles["share_english"] = (titles["with_english_title"] / titles["applications"]).round(3)
    show("A17_english_title_share_by_office", titles, index=False)

    # ---- 6 persons on applications -----------------------------------------------------------------
    is_applicant = TLS207_PERS_APPLN.applt_seq_nr > 0
    is_inventor = TLS207_PERS_APPLN.invt_seq_nr > 0
    q = (db.query(
        TLS207_PERS_APPLN.appln_id,
        func.count(case((is_applicant, 1))).label("n_applicants"),
        func.count(case((is_inventor, 1))).label("n_inventors"),
    ).join(TLS201_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
        .filter(ff, real, pi).group_by(TLS207_PERS_APPLN.appln_id))
    per_appln = patstat.df(q)
    show("A18_applicants_inventors_per_application", per_appln[["n_applicants", "n_inventors"]].describe().round(2))
    print("Share of applications with 2+ applicants:", round((per_appln["n_applicants"] > 1).mean(), 3))

    role = case(
        ((TLS207_PERS_APPLN.applt_seq_nr > 0) & (TLS207_PERS_APPLN.invt_seq_nr > 0), "applicant and inventor"),
        (TLS207_PERS_APPLN.applt_seq_nr > 0, "applicant only"),
        (TLS207_PERS_APPLN.invt_seq_nr > 0, "inventor only"),
        else_="neither")
    q = (db.query(role.label("role"), func.count().label("person_application_links"))
         .join(TLS201_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
         .filter(ff, real, pi).group_by(role))
    show("A19_person_roles", patstat.df(q), index=False)

    # ---- 7 persons: names, country, sector, NUTS ------------------------------------------------------
    missing_ctry = TLS206_PERSON.person_ctry_code == "  "   # two blanks = missing
    q = (db.query(
        TLS201_APPLN.appln_auth,
        func.count().label("person_links"),
        func.sum(case((missing_ctry, 1), else_=0)).label("missing_country"),
        func.sum(case((TLS206_PERSON.person_address.is_(None), 1), else_=0)).label("missing_address"),
    ).select_from(TLS207_PERS_APPLN)
        .join(TLS206_PERSON, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
        .join(TLS201_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
        .filter(ff, TLS201_APPLN.appln_auth.in_(IP5 + ["WO"])).group_by(TLS201_APPLN.appln_auth))
    ctry = patstat.df(q)
    ctry["share_missing_country"] = (ctry["missing_country"] / ctry["person_links"]).round(3)
    ctry["share_missing_address"] = (ctry["missing_address"] / ctry["person_links"]).round(3)
    show("A20_missing_country_by_office", ctry.sort_values("share_missing_country", ascending=False), index=False)

    q = (db.query(TLS206_PERSON.psn_sector, func.count(TLS207_PERS_APPLN.appln_id.distinct()).label("applications"))
         .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
         .join(TLS201_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
         .filter(ff, real, pi, is_applicant).group_by(TLS206_PERSON.psn_sector)
         .order_by(func.count(TLS207_PERS_APPLN.appln_id.distinct()).desc()))
    show("A21_applicant_sector_psn_sector", patstat.df(q), index=False)

    q = (db.query(TLS206_PERSON.nuts_level, func.count(TLS206_PERSON.person_id.distinct()).label("persons"))
         .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
         .join(TLS201_APPLN, TLS201_APPLN.appln_id == TLS207_PERS_APPLN.appln_id)
         .filter(ff, real).group_by(TLS206_PERSON.nuts_level).order_by(TLS206_PERSON.nuts_level))
    show("A22_nuts_level_coverage", patstat.df(q), index=False)

    # ---- 7.5 top applicants (raw psn_name x country: Step 2 consolidates them) ----------------------------
    q = (db.query(TLS206_PERSON.psn_name, TLS206_PERSON.person_ctry_code, TLS206_PERSON.psn_sector,
                  func.count(TLS201_APPLN.docdb_family_id.distinct()).label("families"))
         .select_from(TLS207_PERS_APPLN)
         .join(TLS206_PERSON, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
         .join(TLS201_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
         .filter(ff, real, pi, is_applicant)
         .group_by(TLS206_PERSON.psn_name, TLS206_PERSON.person_ctry_code, TLS206_PERSON.psn_sector)
         .order_by(func.count(TLS201_APPLN.docdb_family_id.distinct()).desc()).limit(25))
    show("A23_top25_applicants_raw_psn", patstat.df(q), index=False)

    # ---- Your turn 3: families owned by Chinese applicants (lower bound, country often missing) -------------
    q = (db.query(func.count(TLS201_APPLN.docdb_family_id.distinct()).label("families_with_chinese_applicant"))
         .select_from(TLS201_APPLN)
         .join(TLS207_PERS_APPLN, TLS201_APPLN.appln_id == TLS207_PERS_APPLN.appln_id)
         .join(TLS206_PERSON, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
         .filter(ff, real, pi, is_applicant, TLS206_PERSON.person_ctry_code == "CN"))
    show("A24_families_with_CN_applicant_lower_bound", patstat.df(q), index=False)

    # ---- Your turn 4 adapted: top universities in the example subfield ---------------------------------------
    q = (db.query(TLS206_PERSON.psn_name, func.count(TLS201_APPLN.docdb_family_id.distinct()).label("families"))
         .select_from(TLS224_APPLN_CPC)
         .join(TLS201_APPLN, TLS224_APPLN_CPC.appln_id == TLS201_APPLN.appln_id)
         .join(TLS207_PERS_APPLN, TLS201_APPLN.appln_id == TLS207_PERS_APPLN.appln_id)
         .join(TLS206_PERSON, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
         .filter(ff, real, pi, symbol_no_blanks.like(f"{EXAMPLE_CPC_PREFIX}%"), is_applicant,
                 TLS206_PERSON.psn_sector == "UNIVERSITY")
         .group_by(TLS206_PERSON.psn_name)
         .order_by(func.count(TLS201_APPLN.docdb_family_id.distinct()).desc()).limit(10))
    show(f"A25_top_universities_{EXAMPLE_CPC_PREFIX.replace('/', '_')}", patstat.df(q), index=False)


# =====================================================================================
# OPTIONAL · NAME-HARMONISATION GOLD STANDARD (notebook 11, section 2.4)
# =====================================================================================
EXTRA_STOPWORDS = {
    "CO", "LTD", "INC", "CORP", "PLC", "LLC", "LLP", "LP", "GMBH", "AG", "KG", "MBH", "SE", "SA", "SAS", "SARL",
    "SPA", "SRL", "BV", "NV", "AB", "AS", "ASA", "OY", "OYJ", "KK", "KABUSHIKI", "KAISHA", "LTDA", "PTY", "THE",
    "AKTIENGESELLSCHAFT", "GESELLSCHAFT", "LIMITED", "INCORPORATED", "CORPORATION", "COMPANY", "HOLDING",
    "HOLDINGS", "GROUP", "GRP", "USA", "US", "UK", "JAPAN", "DEUTSCHLAND", "FRANCE", "ITALIA", "ITALY", "CHINA",
    "KOREA", "AMERICA", "EUROPE", "NORTH", "INTERNATIONAL", "INTL",
}
ABBREV_MAP = {
    "MFG": "MANUFACTURING", "TECH": "TECHNOLOGY", "TECHS": "TECHNOLOGY", "TECHNOLOGIES": "TECHNOLOGY",
    "SYS": "SYSTEMS", "SYSTEM": "SYSTEMS", "LAB": "LABORATORIES", "LABS": "LABORATORIES",
    "LABORATORY": "LABORATORIES", "IND": "INDUSTRIES", "INDUSTRY": "INDUSTRIES", "ELEC": "ELECTRIC",
    "ELECTRICAL": "ELECTRIC", "ELECTRONICS": "ELECTRONIC", "DEV": "DEVELOPMENT", "RES": "RESEARCH",
    "UNIV": "UNIVERSITY", "INST": "INSTITUTE", "NATL": "NATIONAL", "NAT": "NATIONAL",
}
GENERIC_FIRST = {
    "THE", "NEW", "NATIONAL", "INTERNATIONAL", "GENERAL", "UNITED", "AMERICAN", "BRITISH", "EUROPEAN", "CHINA",
    "CHINESE", "JAPAN", "JAPANESE", "KOREA", "KOREAN", "GERMAN", "FRENCH", "ITALIAN", "SWISS", "ROYAL", "FIRST",
    "ADVANCED", "UNIVERSAL", "GLOBAL", "PACIFIC", "EASTERN", "WESTERN", "NORTHERN", "SOUTHERN", "CENTRAL",
    "STATE", "FEDERAL", "PUBLIC", "INSTITUTE", "UNIVERSITY", "SOCIETE", "COMPAGNIE", "DEUTSCHE", "NIPPON",
    "TOKYO", "HITACHI", "MITSUBISHI", "SUMITOMO",
}
JOINT_VENTURE_SECOND = {"SIEMENS", "ERICSSON", "LUCENT", "ALCATEL", "NEC", "FUJITSU", "SHARP", "SANYO"}
MANUAL_ALIASES = {"SGCC": "STATE GRID", "STATE GRID": "STATE GRID", "GE": "GENERAL ELECTRIC",
                  "GENERAL ELECTRIC": "GENERAL ELECTRIC"}


def pairs_inside(group_sizes):
    return sum(comb(int(n), 2) for n in group_sizes)


def precision_recall_f1(gold_groups, predicted_groups):
    """Pairwise precision, recall and F1 of a predicted grouping against the gold groups."""
    df = pd.DataFrame({"gold": list(gold_groups), "pred": list(predicted_groups)})
    tp = pairs_inside(df.groupby(["gold", "pred"]).size())
    tp_fp = pairs_inside(df.groupby("pred").size())
    tp_fn = pairs_inside(df.groupby("gold").size())
    precision = tp / tp_fp if tp_fp else 1.0
    recall = tp / tp_fn
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"groups found": df["pred"].nunique(), "precision": precision, "recall": recall, "F1": f1}


def normalize_base(name):
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r",?\s*C/O\b.*", "", s.upper())
    s = re.sub(r"\([^)]*\)", " ", s)
    if basename is not None:
        s = basename(s).upper()
    words = re.sub(r"[^A-Z0-9 ]", " ", s).split()
    while words and words[-1] in EXTRA_STOPWORDS:
        words.pop()
    while words and words[0] in EXTRA_STOPWORDS:
        words.pop(0)
    cleaned = [ABBREV_MAP.get(w, w) for w in words if w != "AND"]
    return " ".join(cleaned) if cleaned else str(name).upper().strip()


def harmonise_series(names_series, sim_threshold=0.65):
    """Character n-gram TF-IDF similarity + connected components, linking only names with the same first word."""
    from scipy.sparse.csgraph import connected_components
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    normed = names_series.map(normalize_base).tolist()
    unique_norm = sorted(set(normed))
    X = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1).fit_transform(unique_norm)
    sim = cosine_similarity(X)
    first_tok = [n.split()[0] if n.split() else "" for n in unique_norm]
    adj = (sim >= sim_threshold).astype(int)
    for i in range(len(unique_norm)):
        for j in range(i + 1, len(unique_norm)):
            if adj[i, j] and first_tok[i] != first_tok[j]:
                adj[i, j] = adj[j, i] = 0
    _, labels = connected_components(adj, directed=False)
    mapping = dict(zip(unique_norm, labels))
    return [mapping[n] for n in normed]


def brand_key(name):
    base = normalize_base(name)
    toks = base.split()
    if not toks:
        return base
    w0 = toks[0]
    if len(toks) >= 2 and toks[1] in JOINT_VENTURE_SECOND:
        key = f"{w0} {toks[1]}"
    elif len(w0) >= 4 and w0 not in GENERIC_FIRST:
        key = w0
    else:
        key = " ".join(toks[:2]) if len(toks) >= 2 else w0
    return MANUAL_ALIASES.get(key, key)


def run_gold_standard():
    gold = pd.read_csv(GOLD_STANDARD_FILE).rename(columns={"comp": "name", "Group": "gold_group"})
    print(f"{len(gold):,} names in {gold['gold_group'].nunique():,} organisations")
    methods = {
        "PSN (raw)": gold["name"],
        "Method A (dictionary)": gold["name"].map(clean_with_dictionary),
        "TF-IDF (sim >= 0.65)": harmonise_series(gold["name"], 0.65),
        "Brand-prefix + JV guard": gold["name"].map(brand_key),
    }
    if basename is not None:
        methods["Method B (cleanco)"] = gold["name"].map(clean_with_cleanco)
    results = pd.DataFrame({k: precision_recall_f1(gold["gold_group"], v) for k, v in methods.items()}).T.round(3)
    show("B00_gold_standard_harmonisation", results)


# =====================================================================================
# OPTIONAL · REPLICATION OF LISTON-HEYES & PILKINGTON (2004) (notebook 11, section 4)
# =====================================================================================
def keyword_condition(terms):
    title = func.lower(TLS202_APPLN_TITLE.appln_title)
    abstract = func.lower(TLS203_APPLN_ABSTR.appln_abstract)
    return or_(*(col.like(f"%{t.lower()}%") for t in terms for col in (title, abstract)))


def symbol_prefix_condition(symbol_column, codes):
    symbol = func.replace(symbol_column, " ", "")
    return or_(*(symbol.like(code.replace(" ", "") + "%") for code in codes))


def run_replication(patstat, db, name_fn):
    us_grants = (db.query(TLS211_PAT_PUBLN.appln_id.label("appln_id"),
                          func.min(TLS211_PAT_PUBLN.publn_date).label("grant_date"))
                 .filter(TLS211_PAT_PUBLN.publn_auth == REPL_OFFICE,
                         TLS211_PAT_PUBLN.publn_first_grant == "Y",
                         TLS211_PAT_PUBLN.publn_date.between(*REPL_GRANTED))
                 .group_by(TLS211_PAT_PUBLN.appln_id).subquery())

    by_keywords = (db.query(TLS201_APPLN.appln_id.label("appln_id"))
                   .outerjoin(TLS202_APPLN_TITLE, TLS201_APPLN.appln_id == TLS202_APPLN_TITLE.appln_id)
                   .outerjoin(TLS203_APPLN_ABSTR, TLS201_APPLN.appln_id == TLS203_APPLN_ABSTR.appln_id)
                   .filter(keyword_condition(REPL_KEYWORDS)))
    by_ipc = db.query(TLS209_APPLN_IPC.appln_id.label("appln_id")).filter(
        symbol_prefix_condition(TLS209_APPLN_IPC.ipc_class_symbol, REPL_CLASSES))
    by_cpc = db.query(TLS224_APPLN_CPC.appln_id.label("appln_id")).filter(
        symbol_prefix_condition(TLS224_APPLN_CPC.cpc_class_symbol, REPL_CLASSES))
    selections = {"keywords": by_keywords, "classes": by_ipc.union(by_cpc),
                  "keywords or classes": by_keywords.union(by_ipc, by_cpc)}
    for label, ids in selections.items():
        n = db.query(func.count()).select_from(us_grants).filter(
            us_grants.c.appln_id.in_(ids.subquery().select())).scalar()
        print(f"{label:>20}: {n:,} patents")

    q = (db.query(us_grants.c.appln_id.label("unit_id"), us_grants.c.grant_date,
                  TLS206_PERSON.psn_name, TLS206_PERSON.psn_sector,
                  func.trim(TLS206_PERSON.person_ctry_code).label("ctry"))
         .select_from(us_grants)
         .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == us_grants.c.appln_id)
         .join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
         .filter(us_grants.c.appln_id.in_(selections[REPL_SELECTION].subquery().select()),
                 TLS207_PERS_APPLN.applt_seq_nr > 0)
         .distinct())
    raw_repl = patstat.df(q)
    raw_repl["year"] = pd.to_datetime(raw_repl["grant_date"]).dt.year

    links_repl = prepare_applicants(raw_repl, name_fn)
    firms_repl = links_repl[links_repl["type"] == "firm"]
    firm_patents = (firms_repl.groupby(["applicant", "ctry"])["unit_id"].nunique().rename("patents").reset_index())
    firm_patents["country"] = firm_patents["ctry"].map(COUNTRY_NAMES).fillna("Others")
    show("R00_top_firms_by_patents", firm_patents.sort_values("patents", ascending=False).head(10), index=False)

    # Table 1: fuel-cell patents by country
    table1 = firm_patents.groupby("country").agg(
        companies=("applicant", "count"), mean_patents_per_firm=("patents", "mean"),
        median_patents_per_firm=("patents", "median"), min_patents=("patents", "min"), max_patents=("patents", "max"))
    patents_by_country = (firms_repl.assign(country=firms_repl["ctry"].map(COUNTRY_NAMES).fillna("Others"))
                          .groupby("country")["unit_id"].nunique())
    table1.insert(1, "patents", patents_by_country)
    table1.loc["Total", ["companies", "patents"]] = [len(firm_patents), firms_repl["unit_id"].nunique()]
    show("R01_table1_patents_by_country", table1.round(2))

    # Table 2: six measures by country
    table2 = pd.DataFrame({c: six_measures(g["patents"].to_numpy())
                           for c, g in firm_patents.groupby("country") if c != "Others"}).T
    table2.loc["Average"] = table2.mean()
    show("R02_table2_concentration_by_country", table2.round(3))

    # Figure 1: Lorenz curve of the USA + Lotka check
    us_firms = firm_patents.loc[firm_patents["ctry"] == "US", "patents"].to_numpy()
    sf, sp = lorenz_curve(us_firms)
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.plot(sf, sp, color="black", ls="--", label=f"USA (Gini = {gini(us_firms):.2f})")
    ax.plot([0, 1], [0, 1], color="black", lw=1, label="equal distribution")
    ax.set(title="US Lorenz curve, fuel-cell patents", xlabel="cumulative share of firms (smallest first)",
           ylabel="cumulative share of patents")
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.legend()
    save_fig(fig, "R03_lorenz_usa")

    observed = pd.Series(us_firms).value_counts().sort_index()
    lotka_check = pd.DataFrame({"firms observed": observed,
                                "firms predicted (f(1) / n^2)": observed.get(1, 0) / observed.index.to_numpy() ** 2})
    lotka_check.index.name = "patents per firm (n)"
    show("R04_lotka_check_usa", lotka_check.head(10).round(1))

    # Rankings, Kendall's tau-b and the two-dimension map
    measures = ["CV", "CR4 (%)", "CR8 (%)", "HH", "Lotka L", "Gini"]
    scores = table2.drop(index="Average")[measures].copy()
    scores["Lotka L"] = -scores["Lotka L"].abs()          # L close to 0 -> more concentrated
    ranks = scores.rank(ascending=False)                   # rank 1 = most concentrated
    table3 = pd.DataFrame({m: ranks[m].sort_values().index for m in measures})
    table3.index = range(1, len(table3) + 1)
    table3.index.name = "rank"
    show("R05_table3_country_rankings", table3)

    table4 = pd.DataFrame(index=measures, columns=measures, dtype=object)
    for a in measures:
        for b in measures:
            tau, p = stats.kendalltau(scores[a], scores[b], nan_policy="omit")
            table4.loc[a, b] = f"{tau:.3f}{'**' if p < 0.05 else '*' if p < 0.10 else ''}"
    show("R06_table4_kendall_tau_b", table4)

    x = ranks[["CR4 (%)", "CR8 (%)", "HH", "Lotka L"]].mean(axis=1)
    y = ranks[["CV", "Gini"]].mean(axis=1)
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(x, y, marker="s", color="black")
    for country in ranks.index:
        ax.annotate(country, (x[country], y[country]), xytext=(4, 5), textcoords="offset points")
    ax.set(xlim=(0, len(ranks) + 1), ylim=(0, len(ranks) + 1),
           title="Concentration rankings: homogeneity vs effective size",
           xlabel="increasing number of significant firms\n(average rank: 4-firm, 8-firm, HH, Lotka)",
           ylabel="increasingly homogeneous\n(average rank: CV, Gini)")
    save_fig(fig, "R07_two_dimensions_of_concentration")


# =====================================================================================
# PART B · COMPETITIVE LANDSCAPE FOR THE SECTOR (notebook 11, section 5)
# =====================================================================================
def load_sector_data(patstat, db, merged_fids):
    """5.0 Families (PI, YEAR_MIN..YEAR_MAX), their applicants, their CPC codes and each applicant's first patent ever."""
    family_year = func.min(TLS201_APPLN.earliest_filing_year)
    families = (db.query(TLS201_APPLN.docdb_family_id.label("unit_id"), family_year.label("year"))
                .filter(TLS201_APPLN.ipr_type == IPR_TYPE, fid_filter(merged_fids))
                .group_by(TLS201_APPLN.docdb_family_id)
                .having(family_year.between(YEAR_MIN, YEAR_MAX))
                .subquery())

    # applicants of every family (one row per family and person); applicants only
    q_sector = (db.query(families.c.unit_id, families.c.year, TLS206_PERSON.psn_id, TLS206_PERSON.psn_name,
                         TLS206_PERSON.psn_sector, func.trim(TLS206_PERSON.person_ctry_code).label("ctry"))
                .select_from(families)
                .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == families.c.unit_id)
                .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
                .join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
                .filter(TLS207_PERS_APPLN.applt_seq_nr > 0)
                .distinct())
    raw_sector = patstat.df(q_sector)

    # CPC codes of every family (for the subfields)
    q_cpc = (db.query(families.c.unit_id, families.c.year,
                      func.replace(TLS224_APPLN_CPC.cpc_class_symbol, " ", "").label("cpc"))
             .select_from(families)
             .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == families.c.unit_id)
             .join(TLS224_APPLN_CPC, TLS224_APPLN_CPC.appln_id == TLS201_APPLN.appln_id)
             .distinct())
    family_cpc = patstat.df(q_cpc)
    print(f"{raw_sector['unit_id'].nunique():,} of {len(merged_fids):,} CSV families retrieved with applicant data "
          f"({YEAR_MIN}-{YEAR_MAX}, IPR_TYPE={IPR_TYPE})")

    # first patent ever (any field) of each applicant, to identify newcomers to patenting
    psn_ids = [int(i) for i in raw_sector["psn_id"].unique()]
    first = []
    for start in range(0, len(psn_ids), 5000):
        q_first = (db.query(TLS206_PERSON.psn_id, func.min(TLS201_APPLN.earliest_filing_year).label("first_patent_year"))
                   .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.person_id == TLS206_PERSON.person_id)
                   .join(TLS201_APPLN, TLS201_APPLN.appln_id == TLS207_PERS_APPLN.appln_id)
                   .filter(TLS206_PERSON.psn_id.in_(psn_ids[start:start + 5000]),
                           TLS207_PERS_APPLN.applt_seq_nr > 0,
                           TLS201_APPLN.earliest_filing_year.between(1900, YEAR_MAX))   # drops the 9999 placeholders
                   .group_by(TLS206_PERSON.psn_id))
        first.append(patstat.df(q_first))
    return raw_sector, family_cpc, pd.concat(first)


def concentration(links):
    """5.1 Six measures on the whole sector, and HH / 1/HH / CR4 on windows of WINDOW years."""
    complete = links[links["year"] <= LAST_COMPLETE_YEAR]
    families_per_applicant = complete.groupby("applicant")["unit_id"].nunique()
    sector_measures = pd.Series(six_measures(families_per_applicant.to_numpy()), name=SECTOR_NAME).round(3).to_frame()
    show("B01_sector_concentration_six_measures", sector_measures)

    win = complete.assign(w=(complete["year"] - YEAR_MIN) // WINDOW)
    rows = []
    for w, g in win.groupby("w"):
        n = g.groupby("applicant")["unit_id"].nunique()
        s = n / n.sum()
        rows.append({
            "window": f"{YEAR_MIN + WINDOW * w}-{min(YEAR_MIN + WINDOW * (w + 1) - 1, LAST_COMPLETE_YEAR)}",
            "applicants": len(n),
            "HH": round((s ** 2).sum(), 4),
            "1/HH": round(1 / (s ** 2).sum(), 1),
            "CR4 (%)": round(s.nlargest(4).sum() * 100, 2),
        })
    over_time = show("B02_concentration_over_time", pd.DataFrame(rows), index=False)

    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(over_time["window"], over_time["CR4 (%)"], marker="o", label="CR4 (%)")
    ax.set(xlabel="priority-year window", ylabel="CR4 (%)", title=f"{SECTOR_NAME}: concentration over time")
    ax2 = ax.twinx()
    ax2.plot(over_time["window"], over_time["HH"], marker="s", color="tab:orange", label="HH")
    ax2.set_ylabel("HH")
    ax.tick_params(axis="x", rotation=45)
    save_fig(fig, "B02_concentration_over_time")

    first_w, last_w = over_time.iloc[0], over_time.iloc[-1]
    verdict = "is consolidating" if last_w["HH"] > first_w["HH"] and last_w["CR4 (%)"] > first_w["CR4 (%)"] else \
        "is not clearly consolidating"
    answer_box(
        "How concentrated is the field, and is it consolidating?",
        f"Across complete years, {int(sector_measures.loc['firms'].iloc[0]):,} applicants share the families "
        f"(CR4 = {sector_measures.loc['CR4 (%)'].iloc[0]:.1f}%, HH = {sector_measures.loc['HH'].iloc[0]:.3f}, "
        f"numbers-equivalent = {sector_measures.loc['1/HH'].iloc[0]:.0f} equal firms, Gini = {sector_measures.loc['Gini'].iloc[0]:.2f}).",
        f"HH goes from {first_w['HH']} ({first_w['window']}) to {last_w['HH']} ({last_w['window']}) and CR4 from "
        f"{first_w['CR4 (%)']}% to {last_w['CR4 (%)']}%: the field {verdict}.",
    )
    return complete


def entrants_and_incumbents(links, first_ever, complete):
    """5.2 Top applicants (incumbent / entrant) and entry-exit by year."""
    by_applicant = links.groupby("applicant")
    top_applicants = pd.DataFrame({
        "type": by_applicant["type"].first(),
        "country": by_applicant["ctry"].first(),
        "families": by_applicant["unit_id"].nunique(),
        f"families since {SPLIT_YEAR}": links[links["year"] >= SPLIT_YEAR].groupby("applicant")["unit_id"].nunique(),
        "first year in the sector": by_applicant["year"].min(),
        "last year in the sector": by_applicant["year"].max(),
        "first patent ever": first_ever,
    }).dropna(subset=["families"]).fillna({f"families since {SPLIT_YEAR}": 0})
    top_applicants["status"] = np.where(top_applicants["first year in the sector"] < SPLIT_YEAR, "incumbent", "entrant")
    top_applicants = top_applicants.sort_values("families", ascending=False)
    show("B03_top_applicants", top_applicants.head(TOP_N))
    top_applicants.to_csv(TABLE_DIR / "B03_all_applicants.csv")

    # entry and exit year by year
    first_year = by_applicant["year"].min()
    last_year = by_applicant["year"].max()
    active = links[["applicant", "year"]].drop_duplicates()
    active["new to the sector"] = active["year"] == active["applicant"].map(first_year)
    active["new to patenting"] = active["year"] == active["applicant"].map(first_ever)
    active["last family"] = active["year"] == active["applicant"].map(last_year)
    entry_exit = active.groupby("year").agg(
        active_applicants=("applicant", "count"), new_to_the_sector=("new to the sector", "sum"),
        new_to_patenting=("new to patenting", "sum"), leaving=("last family", "sum"))
    entry_exit["rate of disappearance (%)"] = entry_exit["leaving"] / entry_exit["active_applicants"] * 100
    entry_exit.loc[entry_exit.index > LAST_COMPLETE_YEAR - 3, "rate of disappearance (%)"] = np.nan   # not yet reliable
    links_new = links.assign(new=links["year"] == links["applicant"].map(first_year))
    entry_exit["entrants' share of families (%)"] = links_new.groupby(["year", "unit_id"])["new"].any().groupby("year").mean() * 100
    show("B04_entry_and_exit_by_year", entry_exit.round(1))

    fig, axes = plt.subplots(1, 2, figsize=(14, 4.5))
    entry_exit[["active_applicants", "new_to_the_sector", "new_to_patenting"]].plot(ax=axes[0], marker="o", ms=3)
    axes[0].set(title="applicants per year", xlabel="year")
    entry_exit[["entrants' share of families (%)", "rate of disappearance (%)"]].plot(ax=axes[1], marker="o", ms=3)
    axes[1].set(title="entry and exit", xlabel="year", ylim=(0, 100))
    axes[1].yaxis.set_major_formatter(PercentFormatter(100))
    for ax in axes:
        ax.axvspan(LAST_COMPLETE_YEAR + 0.5, YEAR_MAX + 0.5, color="grey", alpha=0.15)   # incomplete years
    fig.suptitle(f"{SECTOR_NAME}: entry and exit")
    plt.tight_layout()
    save_fig(fig, "B04_entry_and_exit")

    top = top_applicants.head(TOP_N)
    incumbents = top[top["status"] == "incumbent"].index.tolist()
    entrants = top[top["status"] == "entrant"].index.tolist()
    recent_entry = entry_exit.loc[LAST_COMPLETE_YEAR - 4:LAST_COMPLETE_YEAR, "entrants' share of families (%)"].mean()
    answer_box(
        "Who are the incumbents, and who are the new entrants?",
        f"Among the {TOP_N} largest applicants, **{len(incumbents)} are incumbents** and **{len(entrants)} are entrants**.",
        f"Largest incumbents: {', '.join(incumbents[:3]) or 'none'}. "
        f"Largest entrants (first family from {SPLIT_YEAR}): {', '.join(entrants[:3]) or 'none'}. "
        f"In the last five complete years, on average {recent_entry:.0f}% of each year's families had at least one "
        f"applicant new to the sector.",
    )
    return top_applicants, entry_exit


def subfield(cpc):
    """CPC group with the first two digits after the slash: H01M8/1004 -> H01M8/10."""
    main_group, subgroup = cpc.split("/")
    return f"{main_group}/{subgroup[:2]}"


def subfield_table(family_cpc):
    """One row per (family, subfield) of the sector."""
    in_sector = family_cpc[family_cpc["cpc"].str.contains("/", na=False)].copy()
    in_sector["subfield"] = in_sector["cpc"].map(subfield)
    return in_sector.drop_duplicates(["unit_id", "subfield"])


def subfield_growth(in_sector):
    """5.3 Growth of the CPC groups between two 5-year periods."""
    recent_period = (LAST_COMPLETE_YEAR - 4, LAST_COMPLETE_YEAR)
    past_period = (recent_period[0] - 5, recent_period[0] - 1)
    past = in_sector[in_sector["year"].between(*past_period)].groupby("subfield")["unit_id"].nunique()
    recent = in_sector[in_sector["year"].between(*recent_period)].groupby("subfield")["unit_id"].nunique()
    sub = pd.DataFrame({f"families {past_period[0]}-{past_period[1]}": past,
                        f"families {recent_period[0]}-{recent_period[1]}": recent}).fillna(0)
    sub["growth (%)"] = (sub.iloc[:, 1] / sub.iloc[:, 0].replace(0, np.nan) - 1) * 100
    sub = sub.sort_values(sub.columns[1], ascending=False)
    show("B05_subfield_growth", sub.round(1))

    # growth map: only subfields with enough families in the past window (avoids tiny-base spikes)
    plot = sub[sub.iloc[:, 0] >= 10].copy()
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.scatter(plot.iloc[:, 1], plot["growth (%)"], s=70, alpha=0.6)
    for name, row in plot.nlargest(15, plot.columns[1]).iterrows():          # label only the 15 largest
        ax.annotate(name, (row.iloc[1], row["growth (%)"]), xytext=(5, 4), textcoords="offset points", fontsize=9)
    ax.axhline(0, color="grey", lw=0.8)
    ax.set(title=f"{SECTOR_NAME}: subfield growth map",
           xlabel=f"families {recent_period[0]}-{recent_period[1]} (size today)",
           ylabel=f"growth vs {past_period[0]}-{past_period[1]}")
    ax.yaxis.set_major_formatter(PercentFormatter(100))
    plt.tight_layout()
    save_fig(fig, "B05_subfield_growth_map")

    size_today = plot.iloc[:, 1]
    fastest = plot[size_today >= size_today.median()].sort_values("growth (%)", ascending=False).head(3)
    answer_box(
        "Which subfields are growing fastest?",
        "**" + ", ".join(f"{name} ({row['growth (%)']:+.0f}%)" for name, row in fastest.iterrows()) + "**",
        f"Growth of families from {past_period[0]}-{past_period[1]} to {recent_period[0]}-{recent_period[1]}, among the "
        "subfields at least as large as the median one. Check the titles of these CPC groups in the CPC scheme, and note "
        "that H02J2101/2103/2105 are EPO indexing codes, not technology subfields.",
    )
    return sub


PEST = {
    "Political": [
        "Governments around the world passed laws forcing power companies to use more solar and wind energy and to build "
        "giant batteries to store it.",
        "China in particular gave huge government support to its state-owned power companies, which is why Chinese "
        "companies lead our patent list.",
    ],
    "Economic": [
        "The cost of making big batteries dropped by about 90% over the last 15 years. [add source]",
        "Because batteries became much cheaper, power companies can now afford huge battery systems, store cheap "
        "electricity during the day and sell it at night.",
    ],
    "Social": [
        "People and businesses expect the lights to stay on 24/7, even during heatwaves or storms.",
        "Electric cars and AI data centers use much more electricity than before, so the grid needs giant batteries as backup.",
    ],
    "Technological": [
        "Batteries have become safer, cheaper and able to hold power for more hours.",
        "Smarter software and power controllers connect these batteries to the main grid, which matches the "
        "fastest-growing patent subfield (H02J3).",
    ],
}


def pest_analysis():
    """5.4 PEST: written from sources outside PATSTAT. Edit PEST above and add references for every claim."""
    lines = [f"# PEST analysis · {SECTOR_NAME}\n"]
    for factor, points in PEST.items():
        lines.append(f"## {factor}\n" + "\n".join(f"- {p}" for p in points) + "\n")
    (OUTPUT_DIR / "pest_analysis.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"[saved] {OUTPUT_DIR / 'pest_analysis.md'}")


def china_share(db, patstat, complete):
    """Share of sector families with a Chinese applicant (ctry) and with a filing at the Chinese office (appln_auth)."""
    by_ctry = complete.assign(is_cn=complete["ctry"].eq("CN")).groupby("unit_id")["is_cn"].any().mean() * 100
    q = (db.query(TLS201_APPLN.docdb_family_id.label("unit_id"), TLS201_APPLN.appln_auth)
         .filter(fid_filter(complete["unit_id"].unique().tolist())).distinct())
    auth_df = patstat.df(q)
    by_auth = auth_df.assign(is_cn=auth_df["appln_auth"].eq("CN")).groupby("unit_id")["is_cn"].any().mean() * 100
    out = pd.DataFrame({"share of families (%)": [by_ctry, by_auth]},
                       index=["with a Chinese applicant (person_ctry_code, often blank for CN filings: lower bound)",
                              "with a filing at the Chinese office (appln_auth == 'CN')"]).round(1)
    show("B06_china_share", out)


# =====================================================================================
# PART C · CLIENT PROFILE (end of notebook 11)
# =====================================================================================
def client_profile(patstat, db, links, in_sector):
    """Size, rank, timing, CPC mix, specialisation (RTA) and status of the bank's client in the sector."""
    names = (links[links["applicant"].astype(str).str.upper().str.contains(CLIENT_PATTERN, regex=True)]
             .groupby("applicant")["unit_id"].nunique().sort_values(ascending=False).rename("families").to_frame())
    show("C01_client_name_variants", names)
    if names.empty:
        print(f"No harmonised applicant matches {CLIENT_PATTERN!r}: check the raw names before harmonisation.")
        return
    client_firms = list(names.index)          # edit if some matches are not the client
    tag = f"{CLIENT_NAME.upper()} (group)"
    work = links.assign(_firm=np.where(links["applicant"].isin(client_firms), tag, links["applicant"]))

    # size, rank and share (whole counting)
    fam_per_firm = work.groupby("_firm")["unit_id"].nunique().sort_values(ascending=False)
    n_sector = work["unit_id"].nunique()
    rank = int(fam_per_firm.index.get_loc(tag)) + 1
    n_client = int(fam_per_firm[tag])
    print(f"{CLIENT_NAME}: {n_client} families, rank {rank} of {len(fam_per_firm):,} applicants, "
          f"{100 * n_client / n_sector:.2f}% of sector families")
    show("C02_top_applicants_with_client_group",
         fam_per_firm.head(TOP_N).to_frame("families").assign(share_pct=lambda d: (100 * d["families"] / n_sector).round(2)))

    # timing (sorted index: the concat of two series with different years must be sorted before slicing)
    client = work[work["_firm"] == tag]
    timing = pd.concat([client.groupby("year")["unit_id"].nunique().rename("client_families"),
                        work.groupby("year")["unit_id"].nunique().rename("sector_families")], axis=1)
    timing = timing.fillna(0).astype(int).sort_index()
    timing["client_share_pct"] = (100 * timing["client_families"] / timing["sector_families"]).round(2)
    print("First sector family:", int(client["year"].min()))
    show("C03_client_timing", timing.loc[2010:])

    # CPC mix and specialisation: revealed technological advantage (Patel & Pavitt, 1997), from the data already loaded
    client_cpc = in_sector[in_sector["unit_id"].isin(client["unit_id"].unique())]
    client_mix = client_cpc.groupby("subfield")["unit_id"].nunique().sort_values(ascending=False)
    show("C04_client_cpc_mix", client_mix.head(15).to_frame("client_families"))
    sector_mix = in_sector.groupby("subfield")["unit_id"].nunique()
    tab = pd.concat([client_mix.rename("client"), sector_mix.rename("sector")], axis=1).dropna()
    tab["rta"] = (tab["client"] / client_mix.sum()) / (tab["sector"] / sector_mix.sum())
    rta = tab[tab["client"] >= MIN_CLIENT_FAMILIES].sort_values("rta", ascending=False).round(2).head(15)
    if rta.empty:
        print(f"RTA table empty: no subfield with >= {MIN_CLIENT_FAMILIES} client families "
              f"({CLIENT_NAME} has {n_client} families in total, too few for a reliable RTA).")
    show("C05_client_rta", rta)

    # status in the deck's terms
    first_sector_year = int(client["year"].min())
    status = "entrant" if first_sector_year >= SPLIT_YEAR else "incumbent"
    print(f"Status (SPLIT_YEAR = {SPLIT_YEAR}): {status}")

    # one line per client family: years, entities, English title, CPC subfields
    fams = [int(x) for x in client["unit_id"].unique()]
    years = (client.groupby(["unit_id", "year"])["applicant"].apply(lambda s: ", ".join(sorted(set(s)))).reset_index()
             .rename(columns={"unit_id": "docdb_family_id", "year": "earliest_filing_year", "applicant": "client_entities"})
             .sort_values("earliest_filing_year"))
    q = (db.query(TLS201_APPLN.docdb_family_id.label("docdb_family_id"), TLS201_APPLN.appln_auth,
                  TLS201_APPLN.appln_nr, TLS202_APPLN_TITLE.appln_title)
         .outerjoin(TLS202_APPLN_TITLE, TLS202_APPLN_TITLE.appln_id == TLS201_APPLN.appln_id)
         .filter(fid_filter(fams)))
    df_titles = patstat.df(q)
    df_titles["has_title"] = df_titles["appln_title"].fillna("").str.strip().ne("")
    df_titles["auth_prio"] = df_titles["appln_auth"].map({"US": 0, "EP": 1, "WO": 2}).fillna(3)   # prefer US/EP/WO titles
    titles_clean = (df_titles.sort_values(["docdb_family_id", "has_title", "auth_prio"], ascending=[True, False, True])
                    .drop_duplicates("docdb_family_id")[["docdb_family_id", "appln_auth", "appln_nr", "appln_title"]])
    cpcs_clean = (client_cpc.groupby("unit_id")["subfield"].apply(lambda s: ", ".join(sorted(set(s)))).reset_index()
                  .rename(columns={"unit_id": "docdb_family_id", "subfield": "cpc_subfields"}))
    summary = years.merge(titles_clean, on="docdb_family_id", how="left").merge(cpcs_clean, on="docdb_family_id", how="left")
    show("C06_client_families_summary", summary, index=False)

    answer_box(
        f"Where does the client ({CLIENT_NAME}) stand in {SECTOR_NAME}?",
        f"{CLIENT_NAME} has {n_client} families ({100 * n_client / n_sector:.2f}% of the sector), rank {rank} of "
        f"{len(fam_per_firm):,} applicants, first family in {first_sector_year}: by the deck's definition it is an {status}.",
    )


# =====================================================================================
# MAIN
# =====================================================================================
def appendix_figures(table_dir=TABLE_DIR):
    """Figures A1-A3 of the technical appendix, drawn from the saved tables B02, B03 and B05."""
    dark, orange, blue = "#002B49", "#EF7B00", "#4F7CA3"

    # A1: concentration over time, HH on the left axis and CR4 on the right
    conc = pd.read_csv(table_dir / "B02_concentration_over_time.csv")
    windows = conc["window"].str.replace("-", "\u2013")
    fig, ax = plt.subplots(figsize=(11, 5))
    ax2 = ax.twinx()
    lines = (ax.plot(windows, conc["HH"], color=dark, marker="o", lw=2.2, label="HH index (0\u20131 scale, left axis)")
             + ax2.plot(windows, conc["CR4 (%)"], color=orange, marker="s", ls="-.", lw=2,
                        label="CR4 share (%, right axis)"))
    ax.set_ylim(0, conc["HH"].max() * 1.25)
    ax2.set_ylim(0, conc["CR4 (%)"].max() * 1.25)
    ax.set_xlabel(f"Priority year window (complete years, {YEAR_MIN}\u2013{LAST_COMPLETE_YEAR})")
    ax.set_ylabel("Herfindahl\u2013Hirschman index (HH)", color=dark)
    ax2.set_ylabel("Top-4 concentration ratio, CR4 (%)", color=orange)
    ax.set_title(f"Market concentration: HH and CR4 ({IPR_TYPE} families, {YEAR_MIN}\u2013{LAST_COMPLETE_YEAR})")
    cutoff = conc["window"].str[:4].astype(int).searchsorted(SPLIT_YEAR) - 0.5     # just before the window of 2015
    ax.axvline(cutoff, color="grey", ls="--", lw=1)
    ax.text(cutoff + 0.1, conc["HH"].max() * 1.12, f"Entrant cut-off ({SPLIT_YEAR})", color="dimgrey", fontsize=9)
    ax.legend(handles=lines, loc="upper left", frameon=False)
    for a in (ax, ax2):
        a.spines["top"].set_visible(False)
    save_fig(fig, "appendix_A1_concentration")

    # A2: the largest applicants, incumbents against entrants
    top = pd.read_csv(table_dir / "B03_top_applicants.csv").iloc[::-1]             # barh draws from the bottom
    fig, ax = plt.subplots(figsize=(11, 6))
    for status, color, label in (("incumbent", dark, f"incumbent (before {SPLIT_YEAR})"),
                                 ("entrant", orange, f"entrant (from {SPLIT_YEAR})")):
        keep = (top["status"] == status).to_numpy()
        ax.barh(np.flatnonzero(keep), top["families"][keep], color=color, label=label)
    ax.set_yticks(range(len(top)), top["applicant"])
    for y, n in enumerate(top["families"]):
        ax.text(n + top["families"].max() * 0.015, y, f"{n:,.0f}", va="center", fontsize=9)
    ax.set_xlim(0, top["families"].max() * 1.12)
    ax.set_xlabel(f"Unique DOCDB families ({IPR_TYPE}, {YEAR_MIN}\u2013{YEAR_MAX})")
    ax.set_title(f"Top {len(top)} applicants: incumbents and entrants (cut-off {SPLIT_YEAR})")
    ax.legend(loc="lower right", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "appendix_A2_top_applicants")

    # A3: growth map of the technical subfields. EPO indexing codes (main group 2000 and above, e.g. H02J2101)
    # describe aspects of an invention, not a technology, so they are left out
    sub = pd.read_csv(table_dir / "B05_subfield_growth.csv", index_col="subfield")
    past, recent = sub.columns[:2]
    main_group = sub.index.str.extract(r"^[A-Z]\d{2}[A-Z](\d+)/", expand=False).astype(float)
    sub = sub[(sub[past] >= 10) & (main_group < 2000)]
    largest = sub.nlargest(12, recent)
    fastest = sub[sub[recent] >= largest[recent].min() / 2].nlargest(2, "growth (%)")     # small ones are left unlabelled
    fig, ax = plt.subplots(figsize=(11, 6))
    ax.scatter(sub[recent], sub["growth (%)"], s=60, alpha=0.65, color=blue)
    place = {"G06Q50/06": (-6, 9), "Y02E60/10": (8, 9), "H02J7/34": (-4, 8), "H02J3/28": (6, -12),
             "H02J7/35": (7, -3), "Y02E10/56": (6, -12),
             "Y02E10/76": (6, -12)}                                                # labels that would overlap
    for name, row in pd.concat([largest, fastest]).groupby(level=0).first().iterrows():
        ax.annotate(name, (row[recent], row["growth (%)"]), xytext=place.get(name, (6, 5)),
                    textcoords="offset points", fontsize=9)
    ax.axhline(0, color="grey", ls="--", lw=0.8)
    periods = [c.replace("families ", "").replace("-", "\u2013") for c in (past, recent)]
    ax.set_xlabel(f"Families in {periods[1]} (subfields with at least 10 families in {periods[0]})")
    ax.set_ylabel("Growth (%)")
    ax.set_title(f"Technical subfield growth map ({periods[1]} vs {periods[0]}, indexing codes excluded)")
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "appendix_A3_subfield_growth")


# =====================================================================================
# APPENDIX FIGURES extra_01 / extra_03 / extra_04 (drawn from the tables saved above)
# =====================================================================================
INDEXING_PREFIXES = ("H02J2101", "H02J2103", "H02J2105")   # EPO indexing codes: left out of extra_03 (technical subfields only)


def make_extra_figures():
    """Re-draw the three appendix figures from B03 / B02 / B05, so that every figure of the deck comes from this script."""
    navy, orange = "#0B2540", "#E8820C"

    # extra_01: top applicants, incumbents against entrants
    top = pd.read_csv(TABLE_DIR / "B03_all_applicants.csv", index_col=0).head(TOP_N)
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    colours = [orange if st == "entrant" else navy for st in top["status"]]
    ax.barh(top.index[::-1], top["families"][::-1], color=colours[::-1])
    for y, v in enumerate(top["families"][::-1]):
        ax.text(v + top["families"].max() * 0.01, y, f"{int(v):,}", va="center", fontsize=8)
    ax.set(xlabel=f"Unique DOCDB families ({IPR_TYPE}, {YEAR_MIN}\u2013{YEAR_MAX})",
           title=f"Top {TOP_N} applicants: incumbents vs entrants (cutoff {SPLIT_YEAR})")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=navy), plt.Rectangle((0, 0), 1, 1, color=orange)],
              labels=[f"incumbent (< {SPLIT_YEAR})", f"entrant (>= {SPLIT_YEAR})"], loc="lower right", frameon=False)
    save_fig(fig, "extra_01_top15_incumbents_entrants")

    # extra_03: subfield growth map, technical subfields only (indexing codes left out)
    sub = pd.read_csv(TABLE_DIR / "B05_subfield_growth.csv", index_col=0)
    sub = sub[sub.iloc[:, 0] >= 10]
    sub = sub[~sub.index.str.startswith(INDEXING_PREFIXES)]
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.scatter(sub.iloc[:, 1], sub["growth (%)"], s=70, alpha=0.6, color="#4A7A9B")
    for name, row in sub.nlargest(15, sub.columns[1]).iterrows():
        ax.annotate(name, (row.iloc[1], row["growth (%)"]), xytext=(5, 4), textcoords="offset points", fontsize=9)
    for name, row in sub.nlargest(2, "growth (%)").iterrows():               # the two fastest-growing groups
        ax.annotate(name, (row.iloc[1], row["growth (%)"]), xytext=(5, 4), textcoords="offset points", fontsize=9)
    ax.axhline(0, color="grey", lw=0.8, ls="--")
    ax.set(xlabel=f"Families in {sub.columns[1].split()[-1]} (past >= 10)", ylabel="Growth (%)",
           title=f"Technical subfield growth map ({sub.columns[1].split()[-1]} vs {sub.columns[0].split()[-1]}, indexing codes excluded)")
    ax.spines[["top", "right"]].set_visible(False)
    save_fig(fig, "extra_03_subfield_growth_technical_only")

    # extra_04: HH (left axis) and CR4 (right axis) over the windows
    over = pd.read_csv(TABLE_DIR / "B02_concentration_over_time.csv")
    x = np.arange(len(over))
    fig, ax = plt.subplots(figsize=(10.5, 5))
    line_hh, = ax.plot(x, over["HH"], color=navy, marker="o", lw=2.5, label="HH index (0\u20131 scale, left axis)")
    ax.set_ylim(0, over["HH"].max() * 1.25)
    ax.set_ylabel("Herfindahl\u2013Hirschman Index (HH)", color=navy)
    ax2 = ax.twinx()
    line_cr4, = ax2.plot(x, over["CR4 (%)"], color=orange, marker="s", lw=2.5, ls="-.", label="CR4 share (%, right axis)")
    ax2.set_ylim(0, over["CR4 (%)"].max() * 1.25)
    ax2.set_ylabel("Top-4 Concentration Ratio \u2013 CR4 (%)", color=orange)
    start_years = over["window"].str[:4].astype(int)
    cut = (start_years >= SPLIT_YEAR).idxmax() - 0.5 if (start_years >= SPLIT_YEAR).any() else None
    if cut is not None:
        ax.axvline(cut, color="grey", ls="--", lw=1)
        ax.text(cut + 0.05, ax.get_ylim()[1] * 0.93, f"Entrant cutoff ({SPLIT_YEAR})", fontsize=9, color="#4A5568")
    ax.set_xticks(x)
    ax.set_xticklabels(over["window"].str.replace("-", "\u2013"))
    ax.set_xlabel(f"Priority year window (complete years, {YEAR_MIN}\u2013{LAST_COMPLETE_YEAR})")
    ax.set_title(f"Market concentration dynamics: HH and CR4 ({IPR_TYPE} families, {YEAR_MIN}\u2013{LAST_COMPLETE_YEAR})")
    ax.legend([line_hh, line_cr4], [line_hh.get_label(), line_cr4.get_label()], loc="upper left", frameon=False)
    ax.spines[["top"]].set_visible(False)
    save_fig(fig, "extra_04_concentration_hhi_cr4_trend")


def main():
    global ENV
    if len(sys.argv) > 1 and sys.argv[1].upper() in ("TEST", "PROD"):
        ENV = sys.argv[1].upper()
    print(f"Environment: {ENV} | window {YEAR_MIN}-{YEAR_MAX} | last complete year {LAST_COMPLETE_YEAR}")
    patstat = PatstatClient(env=ENV)
    db = patstat.orm()
    name_fn = get_name_function()

    df_raw, year_col = load_dataset()

    # ---- Part A ---------------------------------------------------------------------
    if RUN_ATTRIBUTES:
        run_attributes(patstat, db, attribute_scope(df_raw, year_col))

    # ---- Optional -------------------------------------------------------------------
    if RUN_GOLD_STANDARD:
        run_gold_standard()
    if RUN_REPLICATION:
        run_replication(patstat, db, name_fn)

    # ---- Part B ---------------------------------------------------------------------
    merged_fids = sorted(df_raw["docdb_family_id"].dropna().astype(int).unique().tolist())
    print(f"\nLoaded {len(merged_fids):,} unique family IDs from {DATASET_FILE}")
    raw_sector, family_cpc, first_patents = load_sector_data(patstat, db, merged_fids)

    links = prepare_applicants(raw_sector, name_fn)
    psn = raw_sector[["psn_id", "psn_name"]].drop_duplicates().merge(first_patents, on="psn_id")
    psn["applicant"] = psn["psn_name"].map(name_fn)
    first_ever = psn.groupby("applicant")["first_patent_year"].min()      # earliest among the PATSTAT names it groups
    print(f"{links['applicant'].nunique():,} applicants on {links['unit_id'].nunique():,} families")

    complete = concentration(links)                                        # 5.1
    entrants_and_incumbents(links, first_ever, complete)                   # 5.2
    in_sector = subfield_table(family_cpc)
    subfield_growth(in_sector)                                             # 5.3
    pest_analysis()                                                        # 5.4
    china_share(db, patstat, complete)

    if RUN_EXTRA_FIGURES:
        try:
            make_extra_figures()
        except Exception as exc:                                           # never lose the whole run for a figure
            print(f"WARNING: extra figures were not drawn ({exc})")
        try:
            appendix_figures()                                             # appendix, figures A1-A3
        except Exception as exc:
            print(f"WARNING: appendix figures A1-A3 were not drawn ({exc})")

    # ---- Part C ---------------------------------------------------------------------
    if RUN_CLIENT_PROFILE:
        client_profile(patstat, db, links, in_sector)

    (OUTPUT_DIR / "answers.md").write_text("\n\n---\n\n".join(ANSWERS), encoding="utf-8")
    print(f"\nDone. Tables: {TABLE_DIR} | Figures: {FIG_DIR} | Answers: {OUTPUT_DIR / 'answers.md'}")


if __name__ == "__main__":
    main()
