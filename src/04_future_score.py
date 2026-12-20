"""
Step 4 · Future score: which firms file today the inventions that will matter tomorrow
Team 27 · Utility-scale energy storage · client Enel

Method: course notebook 50_predicting_future_value.ipynb (notebook 50) and the lecture "Predicting future value",
from the patent perspective. Every choice and its reason: technical appendix, section 4. The run prints the numbers
behind each choice.

    1. one row per family: the ingredients known when it is first published (notebook 50, section 4)
    2. the target: forward citations within H years of the priority year, top share of its year (6.1-6.3)
    3. two extra ingredients from the kickoff (text novelty, hot subfields) are kept only if they help on the
       validation years; four classifiers learn on the train years and are compared on the test years with
       average precision, against two baselines and a random pick (6.5-6.6); the logistic regression is explained
       (6.7); a check with the kickoff's 5-year horizon
    4. the best model, retrained on train + test, scores the newest families (6.9)
    5. from families to firms: mean, sum, top decile, max, top 3 (7) and the rule-based score (5)
    6. a preview of the quadrant: present (Step 3) against future, cut at the medians (8; the figure is Step 5)

Input   config/sector.yaml (future_score, investable), data/dataset_V6.csv, outputs/tables/firm_map.csv,
        outputs/tables/present_scores.csv (Step 3: the firms of the quadrant and their present score)
Cache   outputs/tables/step4_families.csv, step4_family_firms.csv, step4_abstracts.csv, step4_groups.csv: built
        from PATSTAT on TIP when missing (or with --build); with them the rest runs anywhere
Output  outputs/tables/future_scores.csv             the quadrant's firms: both future scores, present score
        outputs/tables/future_scores_all.csv         every investable firm with enough newest families
        outputs/tables/future_scores_evaluation.csv  models, baselines and random on the test years
        outputs/tables/future_scores_horizons.csv    average precision at H = 3 and H = 5 (kickoff: 5 years)
        outputs/tables/future_scores_extras.csv      the extra ingredients on the validation years
        outputs/figures/step4_precision_recall.png, step4_importance.png
        outputs/figures/step4_top10.png, step4_future_score.png   the two simple figures for the deck

From the top folder of the repo:
    python src/04_future_score.py            # on TIP the first time (builds the cache), then anywhere
    python src/04_future_score.py --build    # rebuild the cache from PATSTAT
    python src/04_future_score.py --plot     # only the two deck figures, from the saved results (no cache needed)
"""
from __future__ import annotations

import argparse
import importlib
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

from common import CONFIG_PATH, load_config
from harmonize_firms import firm_of          # psn_name -> firm (appendix 1.5)

step3 = importlib.import_module("03_present_score")   # load_family_ids, state_firms: the same rules as Step 3

ROOT = CONFIG_PATH.parents[1]                # top folder of the repo: the paths in the config are relative to it
FEATURES = ["n_inventors", "n_applicants", "academic", "family_size_pub", "pct_pub", "backward_pat", "backward_npl",
            "originality", "new_pair", "new_pair_far", "n_groups", "n_subclasses"]      # notebook 50, 6.4
HORIZONS = (3, 5)                            # forward-citation windows kept in the cache (config `horizon`)
AGGS = ["mean", "sum", "top_decile", "max", "top3"]                                      # notebook 50, 7
BASELINES = {"Baseline: family size at publication": "family_size_pub", "Baseline: originality alone": "originality"}
EXTRA_BASELINES = {"Baseline: text novelty alone (Kelly et al.)": "text_novelty",   # the kickoff's literature
                   "Baseline: hot subfield alone": "hot_subfield"}                   # indicators, used alone
RULES = ["novelty", "far_novelty", "originality", "science", "growth"]                   # notebook 50, 5.2
NAVY, ORANGE, BLUE, GREY, MID = "#002B49", "#EF7B00", "#4F7CA3", "#4A5A6A", "#8A9AAB"   # notebook 50 colours


def build_config(path: str | Path = CONFIG_PATH) -> dict:
    """The parameters of this step, from config/sector.yaml."""
    y = load_config(path)
    f, inv = y["future_score"], y["investable"]
    return dict(
        input_csv=ROOT / y["families_csv"], present_csv=ROOT / y["present_score"]["output_csv"],
        output_csv=ROOT / f["output_csv"], cache=ROOT / f["cache"], figures=ROOT / f["figures"],
        env=y["patstat"]["env"], chunk=y["patstat"]["chunk"],
        state_words=inv["state_words"], state_firms=inv["state_firms"] or {},
        **{k: f[k] for k in ["keep_ipr", "horizon", "last_citation_year", "top_share", "train_years", "test_years",
                             "newest_years", "aggregation", "min_newest_families", "rule_weights", "future",
                             "extras", "validation_years", "text_neighbours", "text_ngrams", "text_max_features",
                             "hot_window"]},
    )


CONFIG = build_config()


# --------------------------------------------------------------------------- 1. PATSTAT (TIP only)
def fetch_from_patstat(family_ids: list[int], env: str, chunk: int, keep_ipr: list[str]) -> dict:
    """The tables of notebook 50 for the sector's families: applications, CPC, people, backward citations
    (and the CPC of the cited patents), family-to-family citations dated by the citing family."""
    from sqlalchemy import func
    from epo.tipdata.patstat import PatstatClient
    from epo.tipdata.patstat.database.models import (
        TLS201_APPLN as A, TLS206_PERSON as P, TLS207_PERS_APPLN as PA, TLS211_PAT_PUBLN as PUB,
        TLS212_CITATION as CIT, TLS224_APPLN_CPC as C, TLS228_DOCDB_FAM_CITN as F,
    )
    patstat = PatstatClient(env=env)
    db = patstat.orm()
    symbol = func.replace(C.cpc_class_symbol, " ", "")

    def run(make_query, ids):                # one query per chunk of ids, so each IN (...) stays small
        ids = [int(i) for i in ids]
        parts = [patstat.df(make_query(ids[i:i + chunk])) for i in range(0, len(ids), chunk)]
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

    try:
        apps = run(lambda c: db.query(A.appln_id, A.docdb_family_id, A.appln_auth, A.ipr_type, A.appln_filing_date,
                                      A.earliest_publn_date, A.earliest_filing_year)
                   .filter(A.docdb_family_id.in_(c)), family_ids)
        apps = apps[apps.appln_id < 900_000_000]                 # PATSTAT dummy applications
        for col in ["appln_auth", "ipr_type"]:
            apps[col] = apps[col].astype(str).str.strip()
        keep = apps.ipr_type.isin(keep_ipr)                      # inventions only, as Step 3
        print(f"Dropped {(~keep).sum():,} applications that are not {keep_ipr} "
              f"({apps.docdb_family_id.nunique() - apps[keep].docdb_family_id.nunique():,} families had no other)")
        apps = apps[keep]
        ids = apps.appln_id.unique()
        cpc = run(lambda c: db.query(C.appln_id, symbol.label("cpc")).filter(C.appln_id.in_(c)), ids)
        people = run(lambda c: db.query(PA.appln_id, PA.person_id, PA.applt_seq_nr, PA.invt_seq_nr, P.psn_name,
                                        P.psn_sector)
                     .join(P, P.person_id == PA.person_id).filter(PA.appln_id.in_(c)), ids)
        pubs = run(lambda c: db.query(PUB.pat_publn_id, PUB.appln_id).filter(PUB.appln_id.in_(c)), ids)
        bw = run(lambda c: db.query(CIT.pat_publn_id, CIT.citn_origin, CIT.cited_pat_publn_id,
                                    CIT.cited_npl_publn_id).filter(CIT.pat_publn_id.in_(c)), pubs.pat_publn_id.unique())
        bw = bw.merge(pubs, on="pat_publn_id")
        cited = bw.cited_pat_publn_id[bw.cited_pat_publn_id > 0].unique()
        cited_cpc = run(lambda c: db.query(PUB.pat_publn_id.label("cited_pat_publn_id"), symbol.label("cpc"))
                        .join(C, C.appln_id == PUB.appln_id).filter(PUB.pat_publn_id.in_(c)), cited)
        fcit = run(lambda c: db.query(F.docdb_family_id.label("citing_family"),
                                      F.cited_docdb_family_id.label("cited_family"))
                   .filter(F.cited_docdb_family_id.in_(c)), family_ids)
        years = run(lambda c: db.query(A.docdb_family_id.label("citing_family"),
                                       func.min(A.earliest_publn_year).label("citing_year"))
                    .filter(A.docdb_family_id.in_(c)).filter(A.earliest_publn_year < 9999)
                    .group_by(A.docdb_family_id), fcit.citing_family.unique())
        fcit = fcit.merge(years, on="citing_family", how="left")
    finally:
        try:
            patstat.close_session()          # avoids a harmless error message at exit
        except Exception:
            pass
    print(f"PATSTAT ({env}): {len(apps):,} applications, {len(cpc):,} CPC rows, {len(people):,} person links, "
          f"{len(bw):,} backward citations, {len(fcit):,} citing-cited family pairs")
    return dict(apps=apps, cpc=cpc, people=people, bw=bw, cited_cpc=cited_cpc, fcit=fcit)


def fetch_extras(family_ids: list[int], env: str, chunk: int, keep_ipr: list[str]) -> dict:
    """For the two extra ingredients: the CPC codes and one English abstract per family (tls203, as notebook 50,
    4.6). A separate query, so adding them does not rebuild the main cache."""
    from epo.tipdata.patstat import PatstatClient
    from epo.tipdata.patstat.database.models import TLS201_APPLN as A, TLS203_APPLN_ABSTR as T, TLS224_APPLN_CPC as C
    from sqlalchemy import func
    patstat = PatstatClient(env=env)
    db = patstat.orm()

    def run(make_query, ids):
        ids = [int(i) for i in ids]
        parts = [patstat.df(make_query(ids[i:i + chunk])) for i in range(0, len(ids), chunk)]
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

    try:
        apps = run(lambda c: db.query(A.appln_id, A.docdb_family_id, A.ipr_type).filter(A.docdb_family_id.in_(c)),
                   family_ids)
        apps = apps[(apps.appln_id < 900_000_000) & apps.ipr_type.astype(str).str.strip().isin(keep_ipr)]
        ids = apps.appln_id.unique()
        cpc = run(lambda c: db.query(C.appln_id, func.replace(C.cpc_class_symbol, " ", "").label("cpc"))
                  .filter(C.appln_id.in_(c)), ids)
        text = run(lambda c: db.query(T.appln_id, T.appln_abstract).filter(T.appln_id.in_(c))
                   .filter(T.appln_abstract_lg == "en"), ids)
    finally:
        try:
            patstat.close_session()
        except Exception:
            pass
    family_of = apps.set_index("appln_id").docdb_family_id
    tech = technologies(cpc.assign(docdb_family_id=cpc.appln_id.map(family_of)))
    groups = tech[["docdb_family_id", "group"]].drop_duplicates()
    text = text.dropna(subset=["appln_abstract"]).assign(docdb_family_id=lambda t: t.appln_id.map(family_of))
    text = text[text.appln_abstract.str.strip() != ""].sort_values("appln_id").drop_duplicates("docdb_family_id")
    print(f"PATSTAT ({env}), extras: {len(groups):,} family-group links, English abstract for "
          f"{len(text):,} of {apps.docdb_family_id.nunique():,} families")
    return dict(groups=groups, abstracts=text[["docdb_family_id", "appln_abstract"]])


# --------------------------------------------------------------------------- 2. the ingredients (notebook 50, 4)
def split_cpc(cpc: pd.DataFrame) -> pd.DataFrame:
    """CPC rows with their main group (before the slash), subclass (4 characters) and section (1st letter)."""
    c = cpc.assign(cpc=cpc.cpc.astype(str).str.replace(" ", "", regex=False))
    return c.assign(group=c.cpc.str.split("/").str[0], subclass=c.cpc.str[:4], section=c.cpc.str[0])


def technologies(cpc: pd.DataFrame) -> pd.DataFrame:
    """The CPC codes that are technologies: no indexing codes (main group 2000 and above, notebook 4.5) and no
    section Y (tags such as Y02E, on most of our families: appendix 4.3)."""
    c = split_cpc(cpc)
    number = pd.to_numeric(c.group.str[4:], errors="coerce")
    return c[(number < 2000) & (c.section != "Y")]


def first_publication(apps: pd.DataFrame) -> pd.DataFrame:
    """One row per family: priority year, date and year of its first publication at any office (t0 of 4.2)."""
    a = apps.assign(publn=pd.to_datetime(apps.earliest_publn_date, errors="coerce"))   # 9999-12-31 -> missing
    g = a.groupby("docdb_family_id")
    fam = pd.DataFrame({"priority_year": g.earliest_filing_year.min(), "t0_date": g.publn.min()})
    fam["published"] = fam.t0_date.dt.year
    return fam


def family_at_publication(apps: pd.DataFrame, t0_date: pd.Series) -> pd.DataFrame:
    """Notebook 4.2: offices where the family is filed by its first publication (WO is not an office), and
    whether it has a PCT request by then. Later filings (national phases at 30 months) would be leakage."""
    filed = pd.to_datetime(apps.appln_filing_date, errors="coerce")
    at = apps[filed <= apps.docdb_family_id.map(t0_date)]
    return pd.DataFrame({
        "family_size_pub": at[at.appln_auth != "WO"].groupby("docdb_family_id").appln_auth.nunique(),
        "pct_pub": at.appln_auth.eq("WO").groupby(at.docdb_family_id).any().astype(int),
    })


def team(people: pd.DataFrame, family_of: pd.Series) -> pd.DataFrame:
    """Notebook 4.1: distinct inventors and applicants; academic = a university or public research applicant."""
    p = people.assign(docdb_family_id=people.appln_id.map(family_of))
    applicants, inventors = p[p.applt_seq_nr > 0], p[p.invt_seq_nr > 0]
    academic = applicants[applicants.psn_sector.fillna("").str.contains("UNIVERSITY|GOV NON-PROFIT")]
    return pd.DataFrame({
        "n_inventors": inventors.groupby("docdb_family_id").person_id.nunique(),
        "n_applicants": applicants.groupby("docdb_family_id").person_id.nunique(),
        "academic": academic.groupby("docdb_family_id").size().gt(0).astype(int),
    })


def backward(bw: pd.DataFrame, family_of: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Notebook 4.3: cited patents and cited non-patent documents, search phase only (no EXA, OPP: they come years
    later). Also returns the (family, cited patent) links for originality."""
    b = bw[~bw.citn_origin.astype(str).str.strip().isin(["EXA", "OPP"])]
    b = b.assign(docdb_family_id=b.appln_id.map(family_of))
    pat = b[b.cited_pat_publn_id > 0][["docdb_family_id", "cited_pat_publn_id"]].drop_duplicates()
    npl_id = b.cited_npl_publn_id.astype(str).str.strip()
    npl = b[~npl_id.isin(["0", "", "nan", "None"])]
    counts = pd.DataFrame({"backward_pat": pat.groupby("docdb_family_id").cited_pat_publn_id.nunique(),
                           "backward_npl": npl.groupby("docdb_family_id").cited_npl_publn_id.nunique()})
    return counts, pat


def originality(links: pd.DataFrame, cited_cpc: pd.DataFrame) -> pd.Series:
    """Notebook 4.4: 1 - sum of squared subclass shares of the cited patents; each cited patent counts once,
    split equally over its subclasses (section Y left out). Missing with fewer than 2 cited patents."""
    c = split_cpc(cited_cpc)
    sub = c[c.section != "Y"][["cited_pat_publn_id", "subclass"]].drop_duplicates()
    sub["weight"] = 1 / sub.groupby("cited_pat_publn_id").subclass.transform("size")
    m = links.merge(sub, on="cited_pat_publn_id")
    n_cited = m.groupby("docdb_family_id").cited_pat_publn_id.nunique()
    shares = m.groupby(["docdb_family_id", "subclass"]).weight.sum().div(n_cited, level="docdb_family_id")
    return (1 - (shares ** 2).groupby(level=0).sum()).where(n_cited >= 2).rename("originality")


def recombination(tech: pd.DataFrame, priority_year: pd.Series) -> pd.DataFrame:
    """Notebook 4.5: new_pair = a pair of main groups that appears for the first time in the sector in this
    family's priority year; new_pair_far = such a pair across two CPC sections."""
    fg = tech[["docdb_family_id", "group", "section"]].drop_duplicates(["docdb_family_id", "group"])
    pairs = fg.merge(fg, on="docdb_family_id", suffixes=("_a", "_b"))
    pairs = pairs[pairs.group_a < pairs.group_b]
    pairs["year"] = pairs.docdb_family_id.map(priority_year)
    first = pairs.groupby(["group_a", "group_b"]).year.transform("min")
    new = pairs[pairs.year == first]
    far = new[new.section_a != new.section_b]
    idx = priority_year.index
    return pd.DataFrame({"new_pair": idx.isin(new.docdb_family_id).astype(int),
                         "new_pair_far": idx.isin(far.docdb_family_id).astype(int)}, index=idx)


def hot_subfield(groups: pd.DataFrame, priority_year: pd.Series, window: int = 5) -> pd.Series:
    """Kickoff, "early filing in hot subfields": how fast the family's CPC groups were growing when it was filed.
    Tutorial 1, 5.3: a subfield is a CPC main group, its growth compares two windows of `window` years. Here the
    windows are the ones right before the priority year t ([t-w, t-1] against [t-2w, t-w-1]), so only earlier
    families count, and the counts are shares of the sector, which itself grows about 20 times over the period.
    The family takes its fastest-growing group, as log2 of the share ratio (1 = the share doubled). Missing if
    none of its groups had a family in the earlier window: growth is undefined (tutorial 1)."""
    g = groups.assign(year=groups.docdb_family_id.map(priority_year)).dropna(subset=["year"])
    g = g.assign(year=g.year.astype(int)).drop_duplicates(["docdb_family_id", "group"])
    first, last = int(g.year.min()) - 2 * window, int(g.year.max())
    span = range(first - 1, last + 1)
    counts = g.groupby(["group", "year"]).docdb_family_id.nunique().unstack(fill_value=0).reindex(columns=span,
                                                                                                    fill_value=0)
    total = priority_year.dropna().astype(int).value_counts().reindex(span, fill_value=0)
    cum, cum_total = counts.cumsum(axis=1), total.cumsum()

    def window_sum(c, a, b):                 # families in years a..b (inclusive), from cumulative counts
        return c[b] - c[a - 1] if isinstance(c, pd.DataFrame) else c.loc[b] - c.loc[a - 1]

    rows = []
    for t in sorted(g.year.unique()):
        if t - 2 * window - 1 < first - 1:
            continue
        recent, past = window_sum(cum, t - window, t - 1), window_sum(cum, t - 2 * window, t - window - 1)
        n_recent, n_past = window_sum(cum_total, t - window, t - 1), window_sum(cum_total, t - 2 * window,
                                                                               t - window - 1)
        if n_recent == 0 or n_past == 0:
            continue
        ratio = (recent / n_recent) / (past / n_past)
        rows.append(pd.DataFrame({"group": counts.index, "year": t,
                                  "growth": np.log2(ratio.where(past > 0).where(recent > 0)).values}))
    growth = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["group", "year", "growth"])
    m = g.merge(growth, on=["group", "year"], how="left")
    return m.groupby("docdb_family_id").growth.max().reindex(priority_year.index).rename("hot_subfield")


def text_novelty(abstracts: pd.Series, priority_year: pd.Series, k: int = 5, ngrams: tuple = (1, 1),
                 max_features: int | None = None, last_year: int | None = None) -> pd.DataFrame:
    """Kickoff, text-based novelty (Kelly et al. 2021): low similarity to prior art. Each abstract against the
    abstracts of the sector's earlier priority years: TF-IDF vectors, with the word weights (IDF) learnt only on
    the earlier abstracts, as Kelly et al.'s backward IDF, so nothing from later years leaks in. Raw novelty =
    1 - mean cosine similarity to the k most similar earlier abstracts. The prior art grows about 20 times over the
    period, so the raw value falls with the year: the ingredient is its percentile within the priority year
    (0 = the least novel of its year, 1 = the most). Missing without an English abstract or with fewer than 10 k
    earlier abstracts. The terms: `ngrams` (1, 1) = single words, as Kelly et al.; (1, 2) adds word pairs.
    `max_features` keeps the most frequent terms. The run uses the config's (chosen with --text-check, appendix 4.3);
    `last_year` stops early (the check needs only the years up to the validation years)."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    years = priority_year.reindex(abstracts.index).dropna().astype(int)
    texts = abstracts.loc[years.index].astype(str)
    raw = {}
    for y in sorted(years.unique()):
        if last_year is not None and y > last_year:
            break
        prior, now = texts[years < y], texts[years == y]
        if len(prior) < 10 * k:
            continue
        vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, min_df=2, ngram_range=tuple(ngrams),
                              max_features=max_features).fit(prior)
        P, N = vec.transform(prior).T.tocsr(), vec.transform(now)
        for i in range(0, N.shape[0], 500):
            sim = (N[i:i + 500] @ P).toarray()
            top = np.partition(sim, sim.shape[1] - k, axis=1)[:, -k:]
            raw.update(zip(now.index[i:i + 500], 1 - top.mean(axis=1)))
    raw = pd.Series(raw, name="text_novelty_raw", dtype=float)
    pct = raw.groupby(years.reindex(raw.index)).rank(pct=True).rename("text_novelty")
    return pd.concat([raw, pct], axis=1).reindex(priority_year.index)


def forward_citations(fcit: pd.DataFrame, priority_year: pd.Series, horizons=HORIZONS) -> pd.DataFrame:
    """Notebook 6.3, steps 1-3: distinct citing families (not itself) published 0..H years after the cited
    family's priority year. Raw counts; whether the window is complete is decided in add_target."""
    c = fcit.dropna(subset=["citing_year"])
    c = c[c.citing_family != c.cited_family]
    lag = c.citing_year - c.cited_family.map(priority_year)
    return pd.DataFrame({f"fwd_h{h}": c[lag.between(0, h)].groupby("cited_family").citing_family.nunique()
                         .reindex(priority_year.index).fillna(0) for h in horizons})


def build_cache(raw: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per published family (ingredients, office flags, forward citations) and its (family, firm) links."""
    apps = raw["apps"]
    family_of = apps.set_index("appln_id").docdb_family_id
    fam = first_publication(apps)
    unpublished = fam.t0_date.isna()
    print(f"{len(fam):,} families with an invention application; {unpublished.sum():,} not yet published, left out")
    fam = fam[~unpublished]
    apps = apps[apps.docdb_family_id.isin(fam.index)]

    cpc = raw["cpc"].assign(docdb_family_id=raw["cpc"].appln_id.map(family_of))
    cpc = cpc[cpc.docdb_family_id.isin(fam.index)]
    tech = technologies(cpc)
    counts, links = backward(raw["bw"], family_of)
    print("Backward citations by origin:", raw["bw"].citn_origin.astype(str).str.strip().value_counts().to_dict())

    feat = fam[["priority_year", "published"]].join([
        team(raw["people"], family_of), family_at_publication(apps, fam.t0_date), counts,
        originality(links, raw["cited_cpc"]), recombination(tech, fam.priority_year),
        tech.groupby("docdb_family_id").agg(n_groups=("group", "nunique"), n_subclasses=("subclass", "nunique")),
    ])
    filled = [c for c in FEATURES if c != "originality"]
    feat[filled] = feat[filled].fillna(0)
    feat["cn_only"] = apps.groupby("docdb_family_id").appln_auth.agg(lambda s: set(s) == {"CN"}).astype(int)
    feat["y02e"] = feat.index.isin(cpc[cpc.cpc.str.replace(" ", "").str.startswith("Y02E")].docdb_family_id)
    feat = feat.join(forward_citations(raw["fcit"], feat.priority_year))
    print(f"Families tagged Y02E (left out of groups and pairs): {feat.y02e.mean():.0%}")

    p = raw["people"]
    own = p[(p.applt_seq_nr > 0) & (p.psn_sector.fillna("").str.strip() == "COMPANY")]   # Step 3: companies only
    own = own.assign(docdb_family_id=own.appln_id.map(family_of), firm=own.psn_name.str.strip().map(firm_of))
    fam_firm = own[own.docdb_family_id.isin(feat.index)][["docdb_family_id", "firm"]].drop_duplicates()
    return feat, fam_firm


def load_or_build(cfg=CONFIG, build: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The cache files; built from PATSTAT (TIP only) if missing or if build."""
    fam_path, firm_path = Path(cfg["cache"]), Path(cfg["cache"]).with_name("step4_family_firms.csv")
    if build or not (fam_path.exists() and firm_path.exists()):
        try:
            raw = fetch_from_patstat(step3.load_family_ids(cfg["input_csv"]), cfg["env"], cfg["chunk"],
                                     cfg["keep_ipr"])
        except ImportError as e:
            raise SystemExit(f"No cache at {fam_path} and no PATSTAT here ({e}): run this script on TIP once, then "
                             "copy step4_families.csv and step4_family_firms.csv to outputs/tables/.")
        feat, fam_firm = build_cache(raw)
        fam_path.parent.mkdir(parents=True, exist_ok=True)
        feat.drop(columns="t0_date", errors="ignore").to_csv(fam_path)
        fam_firm.to_csv(firm_path, index=False)
        print(f"Cache written: {fam_path}, {firm_path}")
    return pd.read_csv(fam_path, index_col="docdb_family_id"), pd.read_csv(firm_path)


def add_extras(feat: pd.DataFrame, cfg=CONFIG, build: bool = False) -> tuple[pd.DataFrame, list[str]]:
    """The two extra ingredients from their caches (built on TIP when missing, or with --build). Without the
    caches and without PATSTAT the run goes on with notebook 50's ingredients only."""
    if not cfg.get("extras"):
        return feat, []
    folder = Path(cfg["cache"]).parent
    text_path, group_path = folder / "step4_abstracts.csv", folder / "step4_groups.csv"
    if build or not (text_path.exists() and group_path.exists()):
        try:
            raw = fetch_extras(list(feat.index), cfg["env"], cfg["chunk"], cfg["keep_ipr"])
        except ImportError:
            print(f"\nNo {text_path.name} / {group_path.name} and no PATSTAT here: notebook 50's ingredients only "
                  "(run on TIP once to add the extras)")
            return feat, []
        raw["abstracts"].to_csv(text_path, index=False)
        raw["groups"].to_csv(group_path, index=False)
        print(f"Cache written: {text_path}, {group_path}")
    abstracts = pd.read_csv(text_path).set_index("docdb_family_id").appln_abstract
    groups = pd.read_csv(group_path)
    feat = feat.join(text_novelty(abstracts, feat.priority_year, cfg["text_neighbours"], cfg["text_ngrams"],
                                  cfg["text_max_features"]))
    feat["hot_subfield"] = hot_subfield(groups, feat.priority_year, cfg["hot_window"])
    role_of = feat.priority_year.map(lambda y: role(y, cfg))
    print("\nExtra ingredients (kickoff), share of families where they are defined, and mean:")
    print(pd.DataFrame({"text_novelty defined": feat.text_novelty.notna().groupby(role_of).mean(),
                        "text_novelty_raw mean": feat.text_novelty_raw.groupby(role_of).mean(),
                        "hot_subfield defined": feat.hot_subfield.notna().groupby(role_of).mean(),
                        "hot_subfield mean": feat.hot_subfield.groupby(role_of).mean()})
          .reindex(["history", "train", "test", "newest"]).round(2).to_string())
    feat["text_novelty"] = feat.text_novelty.fillna(0.5)     # undefined -> the middle of its year
    feat["hot_subfield"] = feat.hot_subfield.fillna(0)       # undefined -> no growth
    return feat, [e for e in cfg["extras"] if e in feat]


# --------------------------------------------------------------------------- 3. target and groups (6.1-6.3)
def role(year: int, cfg=CONFIG) -> str:
    for name in ["train", "test", "newest"]:
        a, b = cfg[f"{name}_years"]
        if a <= year <= b:
            return name
    return "history" if year < cfg["train_years"][0] else "later"   # later: after the newest years (incomplete)


def add_target(feat: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """Notebook 6.3, steps 4-5: y = 1 if strictly above the (1 - top_share) quantile of its priority year and
    cited at least once; only where priority year + H <= last citation year (else missing)."""
    h = cfg["horizon"]
    if f"fwd_h{h}" not in feat:
        raise SystemExit(f"horizon {h} is not in the cache (it has {HORIZONS}): rebuild with --build")
    feat = feat.copy()
    feat["role"] = feat.priority_year.map(lambda y: role(y, cfg))
    feat["complete"] = feat.priority_year + h <= cfg["last_citation_year"]
    feat["fwd"] = feat[f"fwd_h{h}"].where(feat.complete)
    feat["threshold"] = feat.groupby("priority_year").fwd.transform(lambda s: s.quantile(1 - cfg["top_share"]))
    feat["y"] = ((feat.fwd > feat.threshold) & (feat.fwd > 0)).astype(float).where(feat.complete)
    return feat


def print_checks(feat: pd.DataFrame, cfg=CONFIG) -> None:
    """The numbers behind the choices of the appendix: groups, burn-in, target per year, drift, offices."""
    by_year = feat.groupby("priority_year").agg(
        role=("role", "first"), families=("y", "size"), new_pair_pct=("new_pair", "mean"),
        zero_citations_pct=("fwd", lambda s: (s == 0).mean() if s.notna().any() else np.nan),
        threshold=("threshold", "first"), highly_cited_pct=("y", "mean"))
    for c in ["new_pair_pct", "zero_citations_pct", "highly_cited_pct"]:
        by_year[c] = (100 * by_year[c]).round(0)
    print(f"\nPer priority year (target: citations within {cfg['horizon']} years, top {cfg['top_share']:.0%}):")
    print(by_year.to_string())
    groups = feat.groupby("role").agg(first=("priority_year", "min"), last=("priority_year", "max"),
                                      families=("y", "size"), labelled=("complete", "mean"), base_rate=("y", "mean"))
    print("\nGroups (notebook 6.2):")
    print(groups.reindex(["history", "train", "test", "newest", "later"]).dropna(how="all").round(3).to_string())
    X = feat[FEATURES].fillna(0)
    print("\nMean ingredient per group (notebook 6.4: do the newest families look like the past?):")
    print(X.groupby(feat.role).mean().reindex(["train", "test", "newest"]).T.round(2).to_string())
    lab = feat[feat.role.isin(["train", "test"]) & feat.y.notna()]
    print("Base rate, families filed only in CN vs the others:",
          lab.groupby(lab.cn_only.map({1: "CN only", 0: "other"})).y.mean().round(3).to_dict(),
          f"· CN only: {feat.cn_only.mean():.0%} of all families · tagged Y02E: {feat.y02e.mean():.0%}")


# --------------------------------------------------------------------------- 4. models and metrics (6.5-6.7)
def classifiers(y_train: pd.Series, quiet: bool = False) -> dict:
    """The four classifiers of notebook 50, 6.5, with its settings."""
    try:
        from xgboost import XGBClassifier
        pos_weight = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
        boosted = XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8,
                                scale_pos_weight=pos_weight, eval_metric="logloss", random_state=0)
    except ImportError:
        if not quiet:
            print("xgboost not installed: boosted trees = HistGradientBoostingClassifier (notebook 50 fallback)")
        boosted = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300,
                                                 class_weight="balanced", random_state=0)
    return {
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000,
                                                                                  class_weight="balanced")),
        "SVM": CalibratedClassifierCV(make_pipeline(StandardScaler(), SVC(kernel="rbf", class_weight="balanced")),
                                      cv=3),
        "Random forest": RandomForestClassifier(n_estimators=500, min_samples_leaf=5, class_weight="balanced",
                                                random_state=0),
        "Boosted trees": boosted,
    }


def at_k(y, score, k: int) -> tuple[float, float]:
    """Precision@K and recall@K of the K highest scores."""
    y = np.asarray(y)
    top = y[np.argsort(-np.asarray(score), kind="stable")[:k]]
    return top.mean(), top.sum() / max(y.sum(), 1)


def evaluate(y, rankings: dict) -> pd.DataFrame:
    """Notebook 6.6: average precision (main), ROC AUC, lift, precision@K and recall@K, K = 10 % of the families
    (at least 10); random ranking as the floor."""
    y = np.asarray(y)
    base, k = y.mean(), max(10, int(0.10 * len(y)))
    rows = {}
    for name, s in rankings.items():
        p, r = at_k(y, s, k)
        rows[name] = {"average_precision": average_precision_score(y, s), "roc_auc": roc_auc_score(y, s),
                      "precision_at_k": p, "recall_at_k": r}
    rows["Random ranking"] = {"average_precision": base, "roc_auc": 0.5, "precision_at_k": base,
                              "recall_at_k": k / len(y)}
    t = pd.DataFrame(rows).T
    t["lift"] = t.average_precision / base
    t["k"] = k
    return t.sort_values("average_precision", ascending=False)


def importance(logit, X: pd.DataFrame) -> pd.DataFrame:
    """Notebook 6.7 for the logistic regression: the SHAP value of a feature is coef x (standardised value -
    training mean, which is 0), exactly what shap.LinearExplainer gives with an Independent masker."""
    scaler, clf = logit[0], logit[-1]
    z = scaler.transform(X)
    return pd.DataFrame({"mean_abs_shap": np.abs(z * clf.coef_[0]).mean(axis=0),
                         "coef_per_sd": clf.coef_[0]}, index=X.columns).sort_values("mean_abs_shap", ascending=False)


def validation_ap(feat: pd.DataFrame, sets: dict, cfg=CONFIG) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Average precision on the validation years of the logistic regression and the boosted trees, learning on the
    train years before them, for each set of extra columns; and their mean. Also returns the validation families."""
    a, b = cfg["validation_years"]
    lab = feat[(feat.role == "train") & feat.y.notna()]
    fit, val = lab[lab.priority_year < a], lab[lab.priority_year.between(a, b)]
    models = {k: v for k, v in classifiers(fit.y.astype(int), quiet=True).items()
              if k in ("Logistic regression", "Boosted trees")}
    rows = {}
    for name, add in sets.items():
        X = feat[FEATURES + add].fillna(0)
        rows[name] = {k: average_precision_score(val.y, clone(m).fit(X.loc[fit.index], fit.y.astype(int))
                                                 .predict_proba(X.loc[val.index])[:, 1]) for k, m in models.items()}
    table = pd.DataFrame(rows).T
    table["mean"] = table.mean(axis=1)
    return table, val


TEXT_VARIANTS = {"words": ((1, 1), None), "words, 15k cap": ((1, 1), 15_000),          # --text-check: a teammate's
                 "words + pairs": ((1, 2), None), "words + pairs, 15k cap": ((1, 2), 15_000)}   # 2x2 of the text


def text_check(feat: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """--text-check: text novelty from single words (ours, Kelly et al.) against word pairs, each with and without
    a 15,000-term vocabulary, judged as extras_check judges an extra (validation years). Also each variant alone."""
    path = Path(cfg["cache"]).parent / "step4_abstracts.csv"
    if not path.exists():
        raise SystemExit(f"{path} is missing: run the script once without --text-check on TIP (it builds it).")
    abstracts = pd.read_csv(path).set_index("docdb_family_id").appln_abstract
    a, b = cfg["validation_years"]
    feat = feat.copy()
    for name, (ngrams, cap) in TEXT_VARIANTS.items():
        print(f"text novelty, {name} ...", flush=True)
        t = text_novelty(abstracts, feat.priority_year, cfg["text_neighbours"], ngrams, cap, last_year=b)
        feat[name] = t.text_novelty.fillna(0.5)              # undefined -> the middle of its year, as add_extras
    table, val = validation_ap(feat, {"notebook 50": []} | {f"+ text, {n}": [n] for n in TEXT_VARIANTS}, cfg)
    table["alone"] = [np.nan] + [average_precision_score(val.y, feat.loc[val.index, n]) for n in TEXT_VARIANTS]
    print(f"\nText check on the validation years {a}-{b} (models learn on {cfg['train_years'][0]}-{a - 1}; "
          f"{len(val):,} families, base rate {val.y.mean():.1%}), average precision:")
    print(table.round(3).to_string())
    base = table.at["notebook 50", "mean"]
    best = table["mean"].iloc[1:].idxmax()
    print(f"Best text variant: {best} ({table.at[best, 'mean'] - base:+.3f} over notebook 50; "
          f"ours, words: {table.at['+ text, words', 'mean'] - base:+.3f})")
    return table


def extras_check(feat: pd.DataFrame, extras: list[str], cfg=CONFIG) -> tuple[list[str], pd.DataFrame]:
    """Is an extra ingredient worth adding? Judged on the validation years (the last train years), with the models
    learning on the train years before them, so the test years stay unseen. An extra is kept if it raises the
    average precision of the logistic regression and the boosted trees, on average."""
    if not extras:
        return [], pd.DataFrame()
    a, b = cfg["validation_years"]
    sets = {"notebook 50": []} | {f"+ {e}": [e] for e in extras} | ({"+ all extras": extras} if len(extras) > 1 else {})
    table, val = validation_ap(feat, sets, cfg)
    kept = [e for e in extras if table.at[f"+ {e}", "mean"] > table.at["notebook 50", "mean"]]
    print(f"\nExtra ingredients on the validation years {a}-{b} (models learn on {cfg['train_years'][0]}-{a - 1}; "
          f"{len(val):,} families, base rate {val.y.mean():.1%}), average precision:")
    print(table.round(3).to_string())
    print(f"Kept: {kept or 'none'} (raise the mean average precision over notebook 50's ingredients)")
    return kept, table


def models_stage(feat: pd.DataFrame, kept: list[str] = ()) -> dict:
    """Train on the train years, compare on the test years, explain, retrain the best and score the newest. With
    kept extras, the logistic regression and the boosted trees are also trained with them."""
    kept = list(kept)
    baselines = BASELINES | {k: c for k, c in EXTRA_BASELINES.items() if c in feat}
    X = feat[FEATURES + [c for c in dict.fromkeys(kept + list(baselines.values())) if c not in FEATURES]].fillna(0)
    # above: originality undefined (< 2 cited patents) -> 0 (notebook 6.4)
    lab = feat[feat.y.notna()]
    train, test = lab[lab.role == "train"], lab[lab.role == "test"]
    X_train, y_train, X_test, y_test = X.loc[train.index], train.y.astype(int), X.loc[test.index], test.y.astype(int)
    print(f"\ntrain: {len(train):,} families, {y_train.sum():,} highly cited · "
          f"test: {len(test):,} families, {y_test.sum():,} highly cited (base rate {y_test.mean():.1%})")

    models = classifiers(y_train)
    columns = {name: FEATURES for name in models}
    if kept:
        label = " + " + " + ".join(e.replace("_", " ") for e in kept)
        for name in ("Logistic regression", "Boosted trees"):
            models[name + label] = clone(models[name])
            columns[name + label] = FEATURES + kept
    proba = {name: m.fit(X_train[columns[name]], y_train).predict_proba(X_test[columns[name]])[:, 1]
             for name, m in models.items()}
    noise = np.random.default_rng(0).uniform(0, 1e-6, len(test))       # breaks ties at random for the baselines
    rankings = {**proba, **{name: X_test[col].values + noise for name, col in baselines.items()}}
    table = evaluate(y_test, rankings)
    cut = proba["Logistic regression"] >= 0.5
    print(f"Accuracy (why not to use it): always 'no' {(y_test == 0).mean():.0%} and finds 0 highly cited · "
          f"logistic regression cut at 0.5 {(cut == y_test).mean():.0%} and finds {(cut & (y_test == 1)).sum()}")
    print("\nTest years (notebook 6.6), K = %d:" % table.k.iat[0])
    print(table.drop(columns="k").round(3).to_string())

    best = table.loc[list(models), "average_precision"].idxmax()
    best_baseline = table.loc[list(baselines), "average_precision"].max()
    print(f"Best model: {best} (AP {table.at[best, 'average_precision']:.3f}, best baseline {best_baseline:.3f})")
    if table.at[best, "average_precision"] <= best_baseline:
        print("WARNING: the best model does not beat a baseline. Notebook 6.6: use the baseline.")
    logit = next(n for n in reversed(list(models)) if n.startswith("Logistic regression"))   # with the extras if kept
    imp = importance(models[logit], X_test[columns[logit]])
    print(f"\n{logit}, mean |SHAP| on the test years (notebook 6.7):")
    print(imp.round(3).to_string())

    known = lab.index[lab.role.isin(["train", "test"])]
    final = clone(models[best]).fit(X.loc[known, columns[best]], lab.y[known].astype(int))
    new = feat.index[feat.role == "newest"]
    p_future = pd.Series(final.predict_proba(X.loc[new, columns[best]])[:, 1], index=new, name="p_future")
    return dict(table=table, best=best, importance=imp, y_test=y_test, rankings=rankings, p_future=p_future)


def horizon_check(feat: pd.DataFrame, cfg=CONFIG, other: int = 5, kept: list[str] = ()) -> pd.DataFrame:
    """The kickoff measures "5-year later activity": the same models, with the same ingredients as the final model
    (kept extras included), with the target at H = 5. Only the test years with a complete 5-year window are
    labelled (priority + 5 <= last citation year), so both horizons are compared on those years. Also: how many of
    the H families are highly cited at the other horizon too."""
    h = cfg["horizon"]
    a, b = add_target(feat, cfg), add_target(feat, {**cfg, "horizon": other})
    both = a.y.notna() & b.y.notna()
    overlap = ((a.y == 1) & (b.y == 1))[both].sum() / (a.y == 1)[both].sum()
    test_years = b.index[(b.role == "test") & b.y.notna()]
    last = int(b.loc[test_years, "priority_year"].max())
    cols = FEATURES + [c for c in kept if c not in FEATURES]
    baselines = BASELINES | {k: c for k, c in EXTRA_BASELINES.items() if c in feat}
    print(f"\nHorizon check (kickoff: 5-year later activity), test years {cfg['test_years'][0]}-{last}, "
          f"{len(cols)} ingredients: {overlap:.0%} of the highly cited at H = {h} are highly cited at H = {other} too")
    rows = {}
    X = feat[list(dict.fromkeys(cols + list(baselines.values())))].fillna(0)
    for name, t in [(f"H = {h}", a), (f"H = {other}", b)]:
        train = t.index[(t.role == "train") & t.y.notna()]
        y_train, y_test = t.y[train].astype(int), t.y[test_years].astype(int)
        models = {k: v for k, v in classifiers(y_train, quiet=True).items()
                  if k in ("Logistic regression", "Boosted trees")}
        noise = np.random.default_rng(0).uniform(0, 1e-6, len(test_years))
        rankings = {k: m.fit(X.loc[train, cols], y_train).predict_proba(X.loc[test_years, cols])[:, 1]
                    for k, m in models.items()}
        rankings.update({k: X.loc[test_years, c].values + noise for k, c in baselines.items()})
        e = evaluate(y_test, rankings)
        best = e.loc[list(models), "average_precision"].idxmax()         # a model, never a baseline
        rows[name] = e.average_precision.round(3).to_dict() | {"lift of the best model": round(e.at[best, "lift"], 2),
                                                                "ROC AUC of the best model": round(e.at[best, "roc_auc"], 3),
                                                                "base rate": round(y_test.mean(), 3)}
    table = pd.DataFrame(rows)
    print(table.to_string())
    return table


# --------------------------------------------------------------------------- 5. from families to firms (5, 7)
def aggregate(p: pd.Series, links: pd.DataFrame) -> pd.DataFrame:
    """Notebook 7: per firm, over its newest families. The top decile is cut over all the newest families."""
    cut = p.quantile(0.90)
    scored = links[links.docdb_family_id.isin(p.index)].drop_duplicates()
    g = scored.assign(p=scored.docdb_family_id.map(p)).groupby("firm").p
    return pd.DataFrame({"newest_families": g.size(), "mean": g.mean(), "sum": g.sum(),
                         "top_decile": g.apply(lambda s: (s >= cut).mean()), "max": g.max(),
                         "top3": g.apply(lambda s: s.nlargest(3).mean())})


def combine_mean(table: pd.DataFrame, weights: dict) -> pd.Series:
    """Notebook 50, 5.2: each dimension / its mean over the firms, weighted; 100 = average firm, missing = 0."""
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    t = table[w.index]
    return 100 * (t / t.mean()).fillna(0).mul(w).sum(axis=1)


def rule_based(feat: pd.DataFrame, links: pd.DataFrame, firms: list[str], cfg=CONFIG) -> pd.DataFrame:
    """Notebook 5.2: the dimensions on each firm's newest families; growth = newest families / families of the
    4 years before, relative to the sector."""
    first = cfg["newest_years"][0]
    newest = feat.index[feat.role == "newest"]
    before = feat.index[feat.priority_year.between(first - 4, first - 1)]
    on = links.merge(feat.loc[newest], left_on="docdb_family_id", right_index=True).groupby("firm")
    rules = pd.DataFrame({"newest_families": on.size(), "novelty": on.new_pair.mean(),
                          "far_novelty": on.new_pair_far.mean(), "originality": on.originality.mean(),
                          "science": on.backward_npl.apply(lambda s: (s > 0).mean())})
    n_before = links[links.docdb_family_id.isin(before)].groupby("firm").docdb_family_id.nunique()
    rules["growth"] = rules.newest_families / n_before.reindex(rules.index) / (len(newest) / len(before))
    rules = rules.reindex(firms)
    rules["rule_based"] = combine_mean(rules, cfg["rule_weights"])
    return rules


def quadrant(present: pd.Series, future: pd.Series) -> pd.DataFrame:
    """Notebook 8: cut at the medians of the firms (the figure and the partner/target rule are Step 5)."""
    q = pd.DataFrame({"present": present, "future": future})
    right, top = q.future > q.future.median(), q.present > q.present.median()
    q["quadrant"] = np.select([right & top, top, right], ["Leader", "Challenger", "Visionary"], "Niche player")
    return q


def firms_stage(feat: pd.DataFrame, fam_firm: pd.DataFrame, p_future: pd.Series, cfg=CONFIG):
    """The quadrant's firms (Step 3) and every investable firm with enough newest families."""
    path = Path(cfg["present_csv"])
    if not path.exists():
        raise SystemExit(f"{path} is missing: run src/03_present_score.py first (the firms of the quadrant).")
    present = pd.read_csv(path, index_col=0).score
    firms = list(present.index)
    excluded = step3.state_firms(fam_firm.firm.unique(), cfg)
    links = fam_firm[~fam_firm.firm.isin(excluded)]
    print(f"\nState firms left out (Step 3 rule): {len(excluded)}")

    agg = aggregate(p_future, links)
    q_agg = agg.reindex(firms).fillna(0)                   # no newest family: no sign of where it goes -> 0
    scale = q_agg[cfg["aggregation"]].mean()
    axis = cfg["future"].replace("-", "_")                 # the x-axis: prediction_based or rule_based
    out = q_agg.assign(prediction_based=100 * q_agg[cfg["aggregation"]] / scale)
    out = out.join(rule_based(feat, links, firms, cfg).drop(columns="newest_families"))
    q = quadrant(present, out[axis])
    out = out.join(q)
    out.index.name = "firm"

    ranks = out[["newest_families"] + AGGS].rank(ascending=False, method="min").astype(int)
    print(f"\nLeaderboard of the quadrant's firms (1 = best; patent count = the baseline):")
    print(ranks.rename(columns={"newest_families": "patent count"}).to_string())
    print(f"\nFuture score ({cfg['future']}, {cfg['aggregation']}, 100 = average firm of the quadrant):")
    print(out[["newest_families", cfg["aggregation"], "prediction_based", "rule_based", "present", "quadrant"]]
          .round(2).sort_values(axis, ascending=False).to_string())
    print("Rank correlation present vs future (Spearman):", round(q.present.rank().corr(q.future.rank()), 2))

    all_firms = agg[agg.newest_families >= cfg["min_newest_families"]].copy()
    all_firms["score"] = 100 * all_firms[cfg["aggregation"]] / scale
    all_firms["in_quadrant"] = all_firms.index.isin(firms)
    all_firms = all_firms.sort_values("score", ascending=False)
    all_firms.index.name = "firm"
    print(f"\nInvestable firms not on the quadrant, {cfg['min_newest_families']}+ newest families, best 15 "
          "(candidate Visionaries: check each by hand):")
    print(all_firms[~all_firms.in_quadrant].head(15).round(2).to_string())
    return out, all_firms


# --------------------------------------------------------------------------- 6. figures
def plot_curves(y, rankings: dict, models: list[str], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colours = [NAVY, ORANGE, BLUE, "#7A9A3A", "#A23B72", "#C0392B", "#5B3A8E", MID]
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for k, (name, s) in enumerate(rankings.items()):
        p, r, _ = precision_recall_curve(y, s)
        ax.plot(r, p, color=colours[k % len(colours)], lw=2 if name in models else 1.3,
                ls="-" if name in models else "--", label=f"{name} (AP {average_precision_score(y, s):.2f})")
    ax.axhline(np.mean(y), color=GREY, ls=":", lw=1, label=f"random = base rate ({np.mean(y):.0%})")
    ax.set(xlabel="recall: share of the highly cited families found",
           ylabel="precision: share of the flagged families that are highly cited", ylim=(0, 1.02))
    ax.set_title("Precision-recall on the test years", loc="left", weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_importance(imp: pd.DataFrame, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    s = imp.mean_abs_shap[::-1]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.barh(s.index, s.values, color=[ORANGE if c > 0 else BLUE for c in imp.coef_per_sd[::-1]])
    ax.set_xlabel("mean |SHAP value| (log-odds); orange raises, blue lowers the chance")
    ax.set_title("Which ingredients the logistic regression reads", loc="left", weight="bold")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


DECK_NAMES = {"Baseline: hot subfield alone": "Fast-growing\ntechnology", "Random ranking": "Random pick",
              "Baseline: originality alone": "Originality", "Baseline: family size at publication": "Number of\noffices",
              "Baseline: text novelty alone (Kelly et al.)": "New wording"}       # plain names for the deck


def plot_top10(table: pd.DataFrame, path: Path) -> None:
    """Share of highly cited families among the 10% each ranking puts first (precision_at_k of the evaluation
    table): the selected model against the single indicators and a random pick. The other models are in
    step4_precision_recall.png."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    best = table.index[table.best][0]
    s = table.precision_at_k.loc[[best, *DECK_NAMES]].rename({best: "Our model", **DECK_NAMES}).sort_values()
    colour = {"Our model": ORANGE, "Random pick": MID}
    fig, ax = plt.subplots(figsize=(5.5, 3.6))                 # its size on the slide, so the text stays readable
    ax.barh(s.index, s.values, color=[colour.get(n, BLUE) for n in s.index], height=0.66)
    for i, v in enumerate(s):
        ax.text(v + 0.005, i, f"{v:.0%}", va="center", fontsize=11, weight="bold")
    ax.set_xticks([])                                          # every bar carries its value
    ax.tick_params(length=0, labelsize=10.5)
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    fig.tight_layout(pad=0.3)
    fig.savefig(path, dpi=300)
    plt.close(fig)


def plot_deck(table: pd.DataFrame, firms: pd.DataFrame, cfg=CONFIG) -> None:
    """The two simple figures of the deck: does the model work, and the ranking (Step 3's figure, with the number
    of newest families behind each score in brackets)."""
    figures = Path(cfg["figures"])
    figures.mkdir(parents=True, exist_ok=True)
    plot_top10(table, figures / "step4_top10.png")
    present = pd.read_csv(cfg["present_csv"], index_col="firm")
    ranking = pd.DataFrame({"score": firms.future, "families": present.families.reindex(firms.index)})
    step3.plot_scores(ranking, figures / "step4_future_score.png", notes=firms.newest_families)


# --------------------------------------------------------------------------- main
def main(cfg=CONFIG, build: bool = False, text_only: bool = False) -> None:
    feat, fam_firm = load_or_build(cfg, build)
    if text_only:                                          # --text-check: only the text comparison
        out = Path(cfg["output_csv"])
        out = out.with_name(out.stem + "_text_check.csv")
        text_check(add_target(feat, cfg), cfg).round(4).to_csv(out)
        print(f"Saved: {out}")
        return
    feat, extras = add_extras(feat, cfg, build)
    feat = add_target(feat, cfg)
    print_checks(feat, cfg)
    kept, extras_table = extras_check(feat, extras, cfg)
    m = models_stage(feat, kept)
    horizons = horizon_check(feat, cfg, kept=kept)

    names = fam_firm.groupby("docdb_family_id").firm.apply(lambda s: ", ".join(sorted(s)))
    top = feat.loc[m["p_future"].nlargest(10).index].assign(p_future=m["p_future"], firms=names)
    print(f"\n{len(m['p_future']):,} newest families scored with the {m['best'].lower()}. The top 10:")
    print(top[["priority_year", "firms", "p_future", "new_pair", "new_pair_far", "originality", "family_size_pub",
               "backward_npl"]].round(2).to_string())

    out, all_firms = firms_stage(feat, fam_firm, m["p_future"], cfg)

    path = Path(cfg["output_csv"])
    path.parent.mkdir(parents=True, exist_ok=True)
    out.round(4).to_csv(path)
    all_firms.round(4).to_csv(path.with_name(path.stem + "_all.csv"))
    table = m["table"].assign(best=lambda t: t.index == m["best"])
    table.round(4).to_csv(path.with_name(path.stem + "_evaluation.csv"))
    horizons.to_csv(path.with_name(path.stem + "_horizons.csv"))
    if len(extras_table):
        extras_table.to_csv(path.with_name(path.stem + "_extras.csv"))
    figures = Path(cfg["figures"])
    figures.mkdir(parents=True, exist_ok=True)
    plot_curves(m["y_test"], m["rankings"], [n for n in m["rankings"] if not n.startswith("Baseline")],
                figures / "step4_precision_recall.png")
    plot_importance(m["importance"], figures / "step4_importance.png")
    plot_deck(table, out, cfg)
    print(f"\nSaved: {path}, _all, _evaluation; figures in {figures}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Step 4 · future score. Parameters from config/sector.yaml; "
                                                 "the options override them for one run.")
    parser.add_argument("--config", default=CONFIG_PATH)
    parser.add_argument("--env", choices=["TEST", "PROD"])
    parser.add_argument("--build", action="store_true", help="rebuild the cache from PATSTAT (TIP only)")
    parser.add_argument("--text-check", action="store_true",
                        help="only compare text novelty from words and word pairs (needs step4_abstracts.csv)")
    parser.add_argument("--plot", action="store_true", help="only redraw the two deck figures from the saved results")
    args = parser.parse_args()
    cfg = build_config(args.config)
    if args.env:
        cfg["env"] = args.env
    if args.plot:
        out = Path(cfg["output_csv"])
        plot_deck(pd.read_csv(out.with_name(out.stem + "_evaluation.csv"), index_col=0),
                  pd.read_csv(out, index_col="firm"), cfg)
    else:
        main(cfg, args.build, args.text_check)
