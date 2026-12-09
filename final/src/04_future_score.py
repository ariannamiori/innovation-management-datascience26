"""
Step 4 · Future score: which firms will matter tomorrow (x-axis of the Magic Quadrant)
Team 27 · Utility-scale energy storage · client Enel

Method: tutorial_5/50_predicting_future_value.ipynb (notebook 50) and the lecture "Predicting future value".
Every choice and its reason: docs/04_future_score.md. The run prints the numbers behind each choice.

    1. one row per family: the ingredients known when it is first published (notebook 50, section 4) and the
       target, the forward citations in the H years after its priority year (6.3)
    2. more ingredients, tried one at a time on validation years INSIDE the training years (the test years
       stay unseen); the best set of ingredients is kept
    3. four classifiers learn on the training years and are compared on the test years with average precision,
       against the baselines family size at publication and originality alone (6.5-6.6)
    4. the best model, retrained on every labelled family, scores the newest families (6.9)
    5. from families to firms: mean, sum, top decile, max, top 3 of the predictions (7); rule-based score (5)
    6. the quadrant: present score (Step 3) and future score of the same firms (8)

Input   config/sector.yaml, data/dataset_V6.csv (families, abstracts), outputs/tables/firm_map.csv,
        outputs/tables/present_scores.csv (Step 3: the firms of the quadrant)
Cache   outputs/tables/step4_families.csv, step4_family_firms.csv: built from PATSTAT on TIP the first time
        (or with --build); with them the rest runs anywhere
Output  outputs/tables/future_scores.csv              the quadrant's firms: both future scores, present score, quadrant
        outputs/tables/future_scores_all.csv          every investable firm with enough newest families
        outputs/tables/future_scores_evaluation.csv   every variant, model and baseline on validation and test years
        outputs/figures/step4_precision_recall.png, step4_quadrant.png

    python src/04_future_score.py            # on TIP the first time (builds the cache), then anywhere
    python src/04_future_score.py --build    # rebuild the cache from PATSTAT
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
from harmonize_firms import firm_of          # psn_name -> firm (docs/harmonize_firms.md)

step3 = importlib.import_module("03_present_score")   # state_firms: the same investable rule as Step 3

ROOT = CONFIG_PATH.parents[1]                # final/: the paths in the config are relative to it
FEATURES = ["n_inventors", "n_applicants", "academic", "family_size_pub", "pct_pub", "backward_pat", "backward_npl",
            "originality", "new_pair", "new_pair_far", "n_groups", "n_subclasses"]     # notebook 50, 6.4
AT_PUBLICATION = ["family_size_pub", "pct_pub"]          # already measured on the day of the first publication
EXTRAS = {                                               # the measures tried on top of the tutorial (docs)
    "offices at publication": ["us_pub", "ep_pub", "cn_pub"],
    "X/Y citations": ["backward_xy"],
    "hot group": ["hot_group"],
    "experience": ["applicant_prior"],
    "text novelty": ["text_novelty"],
}
OFFICES = ["US", "EP", "CN"]
AGGS = ["mean", "sum", "top_decile", "max", "top3"]      # notebook 50, section 7
BASELINES = {"Baseline: family size at publication": "family_size_pub", "Baseline: originality alone": "originality"}


def build_config(path: str | Path = CONFIG_PATH) -> dict:
    """The parameters of this step, from config/sector.yaml."""
    y = load_config(path)
    f, inv = y["future_score"], y["investable"]
    return dict(
        input_csv=ROOT / y["families_csv"], output_csv=ROOT / f["output_csv"], cache=ROOT / f["cache"],
        figures=ROOT / f["figures"], present_csv=ROOT / y["present_score"]["output_csv"],
        env=y["patstat"]["env"], chunk=y["patstat"]["chunk"],
        sector=inv["sector"], state_words=inv["state_words"], state_firms=inv["state_firms"] or {},
        **{k: f[k] for k in ["keep_ipr", "horizon", "last_citation_year", "top_share", "train_years",
                             "validation_years", "test_years", "newest_years", "aggregation", "min_newest_families",
                             "rule_weights", "future", "large_groups", "bootstrap"]},
    )


CONFIG = build_config()


# --------------------------------------------------------------------------- 1. PATSTAT (TIP only)
def fetch_from_patstat(family_ids: list[int], env: str, chunk: int) -> dict:
    """The tables of notebook 50: applications, CPC, people, backward citations with their search-report category,
    CPC subclasses of the cited patents, forward family citations with the year of the citing family."""
    from sqlalchemy import func
    from epo.tipdata.patstat import PatstatClient
    from epo.tipdata.patstat.database import models as m
    A, C, P, PA = m.TLS201_APPLN, m.TLS224_APPLN_CPC, m.TLS206_PERSON, m.TLS207_PERS_APPLN
    PUB, CIT, FC = m.TLS211_PAT_PUBLN, m.TLS212_CITATION, m.TLS228_DOCDB_FAM_CITN
    patstat = PatstatClient(env=env)
    db = patstat.orm()

    def run(make_query, ids, columns):       # one query per chunk of ids, so each IN (...) stays small
        ids = [int(i) for i in pd.unique(pd.Series(list(ids)).dropna())]
        parts = [patstat.df(make_query(ids[i:i + chunk])) for i in range(0, len(ids), chunk)]
        parts = [p for p in parts if len(p)]
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=columns)

    symbol = func.replace(C.cpc_class_symbol, " ", "")
    raw = {}
    try:
        cols = ["appln_id", "docdb_family_id", "appln_auth", "ipr_type", "appln_filing_date", "earliest_filing_year",
                "earliest_publn_date"]
        raw["members"] = run(lambda c: db.query(*(getattr(A, k) for k in cols)).filter(A.docdb_family_id.in_(c)),
                             family_ids, cols)
        raw["members"] = raw["members"][raw["members"].appln_id < 900_000_000]       # PATSTAT dummy applications
        apps = raw["members"].appln_id
        raw["cpc"] = run(lambda c: db.query(C.appln_id, symbol.label("cpc")).filter(C.appln_id.in_(c)),
                         apps, ["appln_id", "cpc"]).drop_duplicates()
        cols = ["appln_id", "person_id", "applt_seq_nr", "invt_seq_nr"]
        raw["people"] = run(lambda c: db.query(*(getattr(PA, k) for k in cols), P.psn_name, P.psn_sector)
                            .join(P, P.person_id == PA.person_id).filter(PA.appln_id.in_(c)),
                            apps, cols + ["psn_name", "psn_sector"])
        raw["pubs"] = run(lambda c: db.query(PUB.pat_publn_id, PUB.appln_id).filter(PUB.appln_id.in_(c)),
                          apps, ["pat_publn_id", "appln_id"])
        cols = ["pat_publn_id", "citn_replenished", "citn_id", "citn_origin", "cited_pat_publn_id", "cited_npl_publn_id"]
        raw["bw"] = run(lambda c: db.query(*(getattr(CIT, k) for k in cols)).filter(CIT.pat_publn_id.in_(c)),
                        raw["pubs"].pat_publn_id, cols)
        cols = ["pat_publn_id", "citn_replenished", "citn_id", "citn_categ"]
        try:                                  # X, Y, A... of each citation (only needed for one extra ingredient)
            K = m.TLS215_CITN_CATEG
            raw["cat"] = run(lambda c: db.query(*(getattr(K, k) for k in cols)).filter(K.pat_publn_id.in_(c)),
                             raw["bw"].pat_publn_id, cols).drop_duplicates()
        except Exception as e:                # noqa: BLE001  (the rest of the step does not need it)
            print(f"TLS215 not read ({e}): backward_xy = 0")
            raw["cat"] = pd.DataFrame(columns=cols)
        cited = raw["bw"].cited_pat_publn_id[raw["bw"].cited_pat_publn_id > 0]
        raw["cited_cpc"] = run(lambda c: db.query(PUB.pat_publn_id.label("cited_pat_publn_id"),
                                                  func.substr(symbol, 1, 4).label("subclass"))
                               .join(C, C.appln_id == PUB.appln_id).filter(PUB.pat_publn_id.in_(c)).distinct(),
                               cited, ["cited_pat_publn_id", "subclass"])
        fcit = run(lambda c: db.query(FC.docdb_family_id.label("citing_family"),
                                      FC.cited_docdb_family_id.label("cited_family"))
                   .filter(FC.cited_docdb_family_id.in_(c)), family_ids, ["citing_family", "cited_family"])
        years = run(lambda c: db.query(A.docdb_family_id.label("citing_family"),
                                       func.min(A.earliest_publn_year).label("citing_year"))
                    .filter(A.docdb_family_id.in_(c)).filter(A.earliest_publn_year < 9999)
                    .group_by(A.docdb_family_id), fcit.citing_family, ["citing_family", "citing_year"])
        raw["fcit"] = fcit.merge(years, on="citing_family", how="left")
    finally:
        try:
            patstat.close_session()          # avoids a harmless error message at exit
        except Exception:                    # noqa: BLE001
            pass
    print(f"PATSTAT ({env}): " + ", ".join(f"{len(v):,} {k}" for k, v in raw.items()))
    return raw


# --------------------------------------------------------------------------- 2. the ingredients (notebook 50, 4)
def ingredients(fam: pd.DataFrame, apps: pd.DataFrame, raw: dict) -> pd.DataFrame:
    """Sections 4.1 and 4.3-4.7, read from the applications `apps` only, plus two extras (X/Y share, hot group)."""
    family_of = apps.set_index("appln_id").docdb_family_id
    out = pd.DataFrame(index=fam.index)

    # 4.1 team and applicants
    p = raw["people"][raw["people"].appln_id.isin(family_of.index)]
    p = p.assign(f=p.appln_id.map(family_of))
    applicants, inventors = p[p.applt_seq_nr > 0], p[p.invt_seq_nr > 0]
    out["n_inventors"] = inventors.groupby("f").person_id.nunique()
    out["n_applicants"] = applicants.groupby("f").person_id.nunique()
    academic = applicants.psn_sector.fillna("").str.contains("UNIVERSITY|GOV NON-PROFIT")
    out["academic"] = academic.groupby(applicants.f).any().astype(int)

    # 4.3 backward citations of the search phase (examination and opposition citations come years later)
    pub_family = raw["pubs"].set_index("pat_publn_id").appln_id.map(family_of).dropna()
    bw = raw["bw"][raw["bw"].pat_publn_id.isin(pub_family.index) & ~raw["bw"].citn_origin.isin(["EXA", "OPP"])]
    bw = bw.assign(f=bw.pat_publn_id.map(pub_family))
    npl_id = bw.cited_npl_publn_id.fillna("0").astype(str)
    pat, npl = bw[bw.cited_pat_publn_id > 0], bw[npl_id != "0"]
    out["backward_pat"] = pat.groupby("f").cited_pat_publn_id.nunique()
    out["backward_npl"] = npl.groupby("f").cited_npl_publn_id.nunique()

    # extra: share of the cited documents that the search report marks X or Y (they question novelty)
    ref = bw.merge(raw["cat"], on=["pat_publn_id", "citn_replenished", "citn_id"], how="left")
    ref = ref.assign(doc=np.where(ref.cited_pat_publn_id > 0, ref.cited_pat_publn_id.astype(str), "npl" + npl_id),
                     xy=ref.citn_categ.isin(["X", "Y"]))
    out["backward_xy"] = ref.groupby(["f", "doc"]).xy.any().groupby(level="f").mean()

    # 4.4 originality: each cited patent counts once, split over its subclasses (Y tags left out, docs)
    cc = raw["cited_cpc"][~raw["cited_cpc"].subclass.str.startswith("Y")].drop_duplicates()
    cc = cc.assign(weight=1 / cc.groupby("cited_pat_publn_id").subclass.transform("size"))
    links = pat[["f", "cited_pat_publn_id"]].drop_duplicates().merge(cc, on="cited_pat_publn_id")
    n_cited = links.groupby("f").cited_pat_publn_id.nunique()
    s = links.groupby(["f", "subclass"]).weight.sum().div(n_cited, level="f")
    out["originality"] = (1 - (s ** 2).groupby(level="f").sum()).where(n_cited >= 2)

    # 4.5 and 4.7: CPC main groups, without indexing codes (group number >= 2000) and Y tags (docs)
    c = raw["cpc"][raw["cpc"].appln_id.isin(family_of.index)]
    c = c.assign(f=c.appln_id.map(family_of), group=c.cpc.str.split("/").str[0], subclass=c.cpc.str[:4],
                 section=c.cpc.str[0])
    tech = c[(pd.to_numeric(c.group.str[4:], errors="coerce") < 2000) & (c.section != "Y")]
    out["n_groups"] = tech.groupby("f").group.nunique()
    out["n_subclasses"] = tech.groupby("f").subclass.nunique()
    groups = tech.drop_duplicates(["f", "group"])[["f", "group", "section"]]
    pairs = groups.merge(groups, on="f")
    pairs = pairs[pairs.group_x < pairs.group_y]
    pairs = pairs.assign(year=pairs.f.map(fam.priority_year))
    first = pairs.groupby(["group_x", "group_y"]).year.transform("min")
    new = pairs[pairs.year == first]                             # the pair appears in the sector for the first time
    out["new_pair"] = out.index.isin(new.f).astype(int)
    out["new_pair_far"] = out.index.isin(new[new.section_x != new.section_y].f).astype(int)

    # extra: hot group = growth of its fastest CPC group, families of years t-3..t-1 vs t-6..t-4, vs the sector
    years = range(int(fam.priority_year.min()), int(fam.priority_year.max()) + 1)
    g = groups.assign(year=groups.f.map(fam.priority_year))
    counts = g.groupby(["year", "group"]).size().unstack(fill_value=0).reindex(years, fill_value=0)
    total = fam.priority_year.value_counts().reindex(years, fill_value=0)
    recent, before = counts.rolling(3, min_periods=1).sum().shift(1), counts.rolling(3, min_periods=1).sum().shift(4)
    sector = (total.rolling(3, min_periods=1).sum().shift(1) + 1) / (total.rolling(3, min_periods=1).sum().shift(4) + 1)
    growth = ((recent + 1) / (before + 1)).div(sector, axis=0).stack().rename("growth")
    g = g.merge(growth, left_on=["year", "group"], right_index=True, how="left")
    out["hot_group"] = g.groupby("f").growth.max()

    counts_cols = [k for k in out if k != "originality"]
    out[counts_cols] = out[counts_cols].fillna(0)
    return out


def build_cache(raw: dict, cfg=CONFIG) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Notebook 50, sections 2 and 4: one row per family with its ingredients and its forward citations, and
    the (family, firm) links of its company applicants."""
    m = raw["members"][raw["members"].ipr_type.isin(cfg["keep_ipr"])].copy()         # inventions only, as Step 3
    for col in ["appln_filing_date", "earliest_publn_date"]:
        m[col] = pd.to_datetime(m[col], errors="coerce")                             # 9999-12-31 -> missing
    fam = m.groupby("docdb_family_id").agg(priority_year=("earliest_filing_year", "min"),
                                           t0_date=("earliest_publn_date", "min")).dropna()   # published only
    m = m[m.docdb_family_id.isin(fam.index)]
    at_t0 = m[m.appln_filing_date <= m.docdb_family_id.map(fam.t0_date)]            # filed by the first publication
    feat = pd.DataFrame({"priority_year": fam.priority_year.astype(int), "published": fam.t0_date.dt.year})

    # 4.2 the family at publication (and, extra, which of the three main offices it has by then)
    national = at_t0[at_t0.appln_auth != "WO"]
    feat["family_size_pub"] = national.groupby("docdb_family_id").appln_auth.nunique()
    feat["pct_pub"] = at_t0.appln_auth.eq("WO").groupby(at_t0.docdb_family_id).any().astype(int)
    for office in OFFICES:
        feat[f"{office.lower()}_pub"] = national.appln_auth.eq(office).groupby(national.docdb_family_id).any()
    feat = feat.fillna(0).astype({f"{o.lower()}_pub": int for o in OFFICES})

    # the other ingredients twice: from every application (notebook 50), from those filed by the first publication
    feat = feat.join(ingredients(feat, m, raw)).join(ingredients(feat, at_t0, raw).add_suffix("_pub"))
    y_tag = raw["cpc"][raw["cpc"].cpc.str.startswith("Y02E")].appln_id.map(m.set_index("appln_id").docdb_family_id)
    print(f"{len(feat):,} published families with an invention application · with a Y02E tag: "
          f"{feat.index.isin(y_tag).mean():.0%}")

    # 6.3 forward citations: distinct citing families, dated by their first publication, lag 0..H (H = 3 and 5)
    fc = raw["fcit"][raw["fcit"].citing_family != raw["fcit"].cited_family]
    lag = fc.citing_year - fc.cited_family.map(feat.priority_year)
    for h in (3, 5):
        feat[f"fwd_{h}"] = fc[lag.between(0, h)].groupby("cited_family").citing_family.nunique()
        feat[f"fwd_{h}"] = feat[f"fwd_{h}"].fillna(0).astype(int)

    # firms: company applicants, harmonised names (Step 3 drops the state firms later, from these links)
    p = raw["people"]
    p = p[(p.applt_seq_nr > 0) & (p.psn_sector == cfg["sector"]) & p.appln_id.isin(m.appln_id)]
    fam_firm = pd.DataFrame({"docdb_family_id": p.appln_id.map(m.set_index("appln_id").docdb_family_id).to_numpy(),
                             "firm": p.psn_name.str.strip().map(firm_of).to_numpy()}).drop_duplicates()
    return feat, fam_firm


def experience(feat: pd.DataFrame, fam_firm: pd.DataFrame) -> pd.Series:
    """Extra: the sector families its most experienced company applicant filed in EARLIER priority years."""
    ff = fam_firm.assign(year=fam_firm.docdb_family_id.map(feat.priority_year)).dropna()
    per_year = ff.groupby(["firm", "year"]).size()
    earlier = (per_year.groupby(level="firm").cumsum() - per_year).rename("prior")
    ff = ff.merge(earlier, left_on=["firm", "year"], right_index=True)
    return ff.groupby("docdb_family_id").prior.max().reindex(feat.index).fillna(0)


def text_novelty(feat: pd.DataFrame, abstracts: pd.Series, k: int = 5, chunk: int = 500) -> pd.Series:
    """Extra (lecture: novelty from the text; the backward half of Kelly et al., 2021): 1 - mean TF-IDF cosine
    similarity of the abstract to its k closest abstracts of EARLIER priority years in the sector."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    text = abstracts.reindex(feat.index).fillna("")
    X = TfidfVectorizer(stop_words="english", min_df=2, sublinear_tf=True, dtype=np.float32).fit_transform(text)
    years, has_text = feat.priority_year.to_numpy(), (text.str.len() > 0).to_numpy()
    out = np.full(len(text), np.nan)
    for i in range(0, len(text), chunk):
        sim = (X[i:i + chunk] @ X.T).toarray()
        sim[(years[None, :] >= years[i:i + chunk, None]) | ~has_text[None, :]] = -1    # only earlier abstracts
        top = np.partition(sim, -k, axis=1)[:, -k:] if sim.shape[1] >= k else np.full((len(sim), k), -1.0)
        out[i:i + chunk] = np.where((top >= 0).all(axis=1) & has_text[i:i + chunk], 1 - top.mean(axis=1), np.nan)
    return pd.Series(out, index=feat.index)


def load_or_build(cfg=CONFIG, build: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The family table and the family-firm links: from the cache, else from PATSTAT (TIP)."""
    links_csv = cfg["cache"].with_name("step4_family_firms.csv")
    if build or not cfg["cache"].exists():
        ids = step3.load_family_ids(cfg["input_csv"])
        feat, fam_firm = build_cache(fetch_from_patstat(ids, cfg["env"], cfg["chunk"]), cfg)
        cfg["cache"].parent.mkdir(parents=True, exist_ok=True)
        feat.to_csv(cfg["cache"])
        fam_firm.to_csv(links_csv, index=False)
        print(f"Cache written: {cfg['cache'].name}, {links_csv.name}")
    feat = pd.read_csv(cfg["cache"], index_col="docdb_family_id")
    fam_firm = pd.read_csv(links_csv)
    v6 = pd.read_csv(cfg["input_csv"], usecols=["docdb_family_id", "appln_abstract"]).set_index("docdb_family_id")
    feat["applicant_prior"] = experience(feat, fam_firm)
    feat["text_novelty"] = text_novelty(feat, v6.appln_abstract)
    return feat, fam_firm


# --------------------------------------------------------------------------- 3. target and groups (6.1-6.3)
def add_target(feat: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """Role of each family by priority year; y = strictly above the top-share threshold of its year, and > 0."""
    feat = feat.copy()
    (tr0, tr1), (te0, te1), (n0, n1) = cfg["train_years"], cfg["test_years"], cfg["newest_years"]
    feat["role"] = "history"
    for role, (a, b) in [("train", (tr0, tr1)), ("test", (te0, te1)), ("recent", (te1 + 1, n0 - 1)),
                         ("newest", (n0, n1)), ("unpublished", (n1 + 1, 9999))]:
        feat.loc[feat.priority_year.between(a, b), "role"] = role
    feat["complete"] = feat.priority_year + cfg["horizon"] <= cfg["last_citation_year"]
    feat["fwd_t1"] = feat[f"fwd_{cfg['horizon']}"].where(feat.complete)
    threshold = feat.groupby("priority_year").fwd_t1.transform(lambda s: s.quantile(1 - cfg["top_share"]))
    feat["y"] = ((feat.fwd_t1 > threshold) & (feat.fwd_t1 > 0)).astype(float).where(feat.complete)
    return feat


def print_checks(feat: pd.DataFrame, cfg=CONFIG) -> None:
    """The data behind the choices of docs/04_future_score.md."""
    order = ["history", "train", "test", "recent", "newest", "unpublished"]
    t = feat.groupby("role").agg(first=("priority_year", "min"), last=("priority_year", "max"),
                                 families=("y", "size"), labelled=("complete", "mean"), base_rate=("y", "mean"),
                                 zero_H3=("fwd_3", lambda s: (s == 0).mean()), zero_H5=("fwd_5", lambda s: (s == 0).mean()))
    print("\nGroups (notebook 50, 6.2-6.3; zero_H = share with no citation within H years):")
    print(t.reindex([r for r in order if r in t.index]).round(2).to_string())
    burn = feat[feat.priority_year.between(cfg["train_years"][0], cfg["test_years"][1])]
    print("\nShare with a new CPC pair by priority year (burn-in check, 4.5):")
    print(burn.groupby("priority_year").new_pair.mean().round(2).to_string())
    cols = FEATURES + [c + "_pub" for c in FEATURES if c not in AT_PUBLICATION] + sum(EXTRAS.values(), [])
    print("\nMean of each ingredient by group (6.4: are the newest families like the old ones?):")
    print(feat[cols].groupby(feat.role).mean().reindex(["train", "test", "recent", "newest"]).T.round(2).to_string())


# --------------------------------------------------------------------------- 4. models and metrics (6.5-6.6)
def classifiers(y_train: pd.Series) -> dict:
    """The four models of notebook 50, 6.5, with its settings."""
    pos_weight = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
    try:
        from xgboost import XGBClassifier
        boosted = XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8,
                                scale_pos_weight=pos_weight, eval_metric="logloss", random_state=0)
    except ImportError:
        boosted = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=300,
                                                 class_weight="balanced", random_state=0)
    return {
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")),
        "SVM": CalibratedClassifierCV(make_pipeline(StandardScaler(), SVC(kernel="rbf", class_weight="balanced")), cv=3),
        "Random forest": RandomForestClassifier(n_estimators=500, min_samples_leaf=5, class_weight="balanced",
                                                random_state=0),
        "Boosted trees": boosted,
    }


def variants() -> dict:
    """Ingredient sets: the tutorial's, the tutorial's read at publication, the tutorial's + each extra, + all."""
    v = {"tutorial": FEATURES,
         "at publication": [c if c in AT_PUBLICATION else c + "_pub" for c in FEATURES]}
    v.update({f"+ {name}": FEATURES + cols for name, cols in EXTRAS.items()})
    v["+ all extras"] = FEATURES + sum(EXTRAS.values(), [])
    return v


def fit_predict(train: pd.DataFrame, test: pd.DataFrame, cols: list[str]) -> tuple[dict, dict]:
    """Train the four classifiers; probability of being highly cited for each test family."""
    X_train, y_train = train[cols].fillna(0), train.y.astype(int)      # originality undefined -> 0 (6.4)
    models = classifiers(y_train)
    proba = {name: model.fit(X_train, y_train).predict_proba(test[cols].fillna(0))[:, 1] for name, model in models.items()}
    return proba, models


def baselines(test: pd.DataFrame) -> dict:
    """6.6: no model, sort by one ingredient (random noise only breaks the ties)."""
    noise = np.random.default_rng(0).uniform(0, 1e-6, len(test))
    return {name: test[col].fillna(0).to_numpy() + noise for name, col in BASELINES.items()}


def metrics(y, score) -> dict:
    """Average precision and its lift over a random pick, ROC AUC, and the short list of the top 10% (6.6)."""
    y, score = np.asarray(y, int), np.asarray(score, float)
    k = max(10, int(0.10 * len(y)))
    top = y[np.argsort(-score, kind="stable")[:k]]
    ap = average_precision_score(y, score)
    return {"families": len(y), "base_rate": y.mean(), "average_precision": ap, "lift": ap / y.mean(),
            "roc_auc": roc_auc_score(y, score), "precision_at_k": top.mean(), "recall_at_k": top.sum() / max(y.sum(), 1)}


def experiments(feat: pd.DataFrame, cfg=CONFIG) -> tuple[pd.DataFrame, str]:
    """Each ingredient set on the validation years, trained on the training years before them. The variant whose
    best model has the highest average precision is kept; the test years are never looked at here."""
    v0, v1 = cfg["validation_years"]
    labelled = feat[feat.complete & feat.role.eq("train")]
    fit, val = labelled[labelled.priority_year < v0], labelled[labelled.priority_year.between(v0, v1)]
    rows = []
    for variant, cols in variants().items():
        proba, _ = fit_predict(fit, val, cols)
        rows += [{"stage": "validation", "variant": variant, "model": n, **metrics(val.y, p)} for n, p in proba.items()]
    rows += [{"stage": "validation", "variant": "-", "model": n, **metrics(val.y, s)} for n, s in baselines(val).items()]
    table = pd.DataFrame(rows)
    best = table[table.variant != "-"].groupby("variant", sort=False).average_precision.max()
    chosen = best.idxmax() if best.max() > best["tutorial"] else "tutorial"
    print(f"\nExperiments: trained on {fit.priority_year.min()}-{v0 - 1} ({len(fit):,} families), validated on "
          f"{v0}-{v1} ({len(val):,} families, base rate {val.y.mean():.2f}). Best average precision per variant:")
    print(best.round(3).to_string())
    print(f"Kept: {chosen}")
    return table, chosen


def bootstrap_gain(y, a, b, n: int, seed: int = 0) -> tuple[float, float]:
    """95% interval of AP(a) - AP(b) over resampled test families (the same resample for both)."""
    y, a, b = np.asarray(y, int), np.asarray(a), np.asarray(b)
    rng, gains = np.random.default_rng(seed), []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if 0 < y[i].sum() < len(i):
            gains.append(average_precision_score(y[i], a[i]) - average_precision_score(y[i], b[i]))
    return tuple(np.percentile(gains, [2.5, 97.5]))


def test_stage(feat: pd.DataFrame, chosen: str, cfg=CONFIG) -> dict:
    """6.5-6.6 on the test years, once: the tutorial's ingredients and the kept variant, four models each, against
    the baselines and a random pick. The best model of the kept variant is the one used afterwards (6.6)."""
    labelled = feat[feat.complete]
    train, test = labelled[labelled.role == "train"], labelled[labelled.role == "test"]
    rows, curves = [], {}
    for variant in dict.fromkeys(["tutorial", chosen]):
        proba, models = fit_predict(train, test, variants()[variant])
        rows += [{"stage": "test", "variant": variant, "model": n, **metrics(test.y, p)} for n, p in proba.items()]
        if variant == chosen:
            kept_proba, kept_models = proba, models
    base = baselines(test)
    rows += [{"stage": "test", "variant": "-", "model": n, **metrics(test.y, s)} for n, s in base.items()]
    rows.append({"stage": "test", "variant": "-", "model": "Random ranking", "families": len(test),
                 "base_rate": test.y.mean(), "average_precision": test.y.mean(), "lift": 1.0, "roc_auc": 0.5,
                 "precision_at_k": test.y.mean(), "recall_at_k": max(10, int(0.1 * len(test))) / len(test)})
    table = pd.DataFrame(rows)
    kept = table[(table.variant == chosen)].set_index("model").average_precision
    best = kept.idxmax()
    best_base = table[table.model.str.startswith("Baseline")].set_index("model").average_precision.idxmax()
    low, high = bootstrap_gain(test.y, kept_proba[best], base[best_base], cfg["bootstrap"])
    print(f"\nTest {cfg['test_years'][0]}-{cfg['test_years'][1]}: {len(test):,} families, base rate {test.y.mean():.2f}, "
          f"trained on {len(train):,}")
    print(table[["variant", "model", "average_precision", "lift", "roc_auc", "precision_at_k", "recall_at_k"]]
          .sort_values("average_precision", ascending=False).round(3).to_string(index=False))
    print(f"Best model ({chosen}): {best}. Average precision minus the best baseline ({best_base}): "
          f"{kept[best] - table.set_index('model').average_precision[best_base]:+.3f}, 95% interval "
          f"[{low:+.3f}, {high:+.3f}]")
    curves = {**{f"{n} ({chosen})": p for n, p in kept_proba.items()}, **base}
    return dict(table=table, best=best, model=kept_models[best], test=test, p_test=kept_proba[best], curves=curves)


def importance(model, X: pd.DataFrame) -> pd.Series:
    """6.7 for the logistic regression: mean |SHAP value| = mean |coefficient x standardised value| (what
    shap.LinearExplainer gives with an independent masker), in log-odds."""
    scaler, clf = model[0], model[-1]
    return pd.Series(np.abs(clf.coef_[0] * scaler.transform(X)).mean(axis=0), index=X.columns).sort_values(ascending=False)


# --------------------------------------------------------------------------- 5. from families to firms (5, 7)
def aggregate(p: pd.Series, links: pd.DataFrame) -> pd.DataFrame:
    """Section 7: the predictions of each firm's families, five ways. Top decile = of all these families."""
    scored = p.rename("p").rename_axis("docdb_family_id").reset_index().merge(links, on="docdb_family_id")
    g = scored.groupby("firm").p
    return pd.DataFrame({"families": g.size(), "mean": g.mean(), "sum": g.sum(),
                         "top_decile": g.apply(lambda s: (s >= p.quantile(0.90)).mean()),
                         "max": g.max(), "top3": g.apply(lambda s: s.nlargest(3).mean())})


def firm_check(test: pd.DataFrame, p_test, links: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """Does each aggregation of the predicted test families rank firms like their actual highly cited families?
    Lecture baseline: the patent count. Firms with at least min_newest_families test families."""
    agg = aggregate(pd.Series(p_test, index=test.index), links)
    real = test.y.rename("y").rename_axis("docdb_family_id").reset_index().merge(links).groupby("firm").y
    agg = agg.assign(real_share=real.mean(), real_count=real.sum())
    agg = agg[agg.families >= cfg["min_newest_families"]]
    out = pd.DataFrame({k: [agg[c].corr(agg[k], method="spearman") for c in ["families"] + AGGS]
                        for k in ["real_share", "real_count"]}, index=["patent count (baseline)"] + AGGS)
    print(f"\nFirm check on the test years ({len(agg)} firms with {cfg['min_newest_families']}+ test families), "
          f"Spearman with the firm's actual highly cited families:")
    print(out.round(2).to_string())
    return out


def combine_mean(table: pd.DataFrame, weights: dict) -> pd.Series:
    """Notebook 40 solution A, as in notebook 50 5.2: ratio to the average firm, weighted, 100 = average firm."""
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    t = table[w.index]
    return 100 * (t / t.mean()).fillna(0).mul(w).sum(axis=1)


def rule_based(feat: pd.DataFrame, links: pd.DataFrame, firms: list[str], cfg=CONFIG) -> pd.DataFrame:
    """Section 5.2: five dimensions on each firm's newest families; growth vs the 4 years before, vs the sector."""
    n0, n1 = cfg["newest_years"]
    feat = feat.rename_axis("docdb_family_id")
    new = feat[feat.priority_year.between(n0, n1)].reset_index().merge(links, on="docdb_family_id")
    before = feat[feat.priority_year.between(n0 - 4, n0 - 1)].reset_index().merge(links, on="docdb_family_id")
    by = new.groupby("firm")
    rules = pd.DataFrame({"newest families": by.docdb_family_id.nunique(), "novelty": by.new_pair.mean(),
                          "far_novelty": by.new_pair_far.mean(), "originality": by.originality.mean(),
                          "science": by.backward_npl.apply(lambda s: (s > 0).mean())}).reindex(firms)
    sector_growth = feat.priority_year.between(n0, n1).sum() / feat.priority_year.between(n0 - 4, n0 - 1).sum()
    rules["growth"] = rules["newest families"] / before.groupby("firm").docdb_family_id.nunique().reindex(firms) / sector_growth
    rules["rule_score"] = combine_mean(rules, cfg["rule_weights"])
    return rules


def quadrant(present: pd.Series, future: pd.Series, large: set) -> pd.DataFrame:
    """Section 8: cut at the medians. Visionary + not a large group = acquisition target; Challenger, or a large
    Visionary = partner (the client cannot buy a large group)."""
    xm, ym = future.median(), present.median()
    q = pd.DataFrame({"present": present, "future": future})
    q["quadrant"] = np.select([(q.future > xm) & (q.present > ym), q.present > ym, q.future > xm],
                              ["Leader", "Challenger", "Visionary"], "Niche player")
    q["advice"] = np.select([(q.quadrant == "Visionary") & ~q.index.isin(large),
                             (q.quadrant == "Challenger") | (q.quadrant == "Visionary")], ["acquisition target?", "partner?"], "")
    return q


# --------------------------------------------------------------------------- 6. figures
def plot_curves(y, curves: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for name, score in curves.items():
        p, r, _ = precision_recall_curve(y, score)
        ax.plot(r, p, lw=1.3 if name.startswith("Baseline") else 2, ls="--" if name.startswith("Baseline") else "-",
                label=f"{name} (AP {average_precision_score(y, score):.2f})")
    ax.axhline(np.mean(y), color="grey", ls=":", lw=1, label=f"random = base rate ({np.mean(y):.0%})")
    ax.set(xlabel="recall: share of the highly cited families found",
           ylabel="precision: share of the flagged families that are highly cited", ylim=(0, 1.02),
           title="Precision-recall on the test families")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_quadrant(q: pd.DataFrame, path: Path, title: str) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colour = {"acquisition target?": "#EF7B00", "partner?": "#4F7CA3", "": "#002B49"}
    fig, ax = plt.subplots(figsize=(9, 6.6))
    ax.axvline(q.future.median(), color="grey", lw=0.8)
    ax.axhline(q.present.median(), color="grey", lw=0.8)
    for firm, r in q.iterrows():
        ax.scatter(r.future, r.present, s=70, color=colour[r.advice], zorder=3)
        ax.annotate(firm.title()[:24] + (f"\n{r.advice}" if r.advice else ""), (r.future, r.present),
                    xytext=(7, 4), textcoords="offset points", fontsize=8.5, color=colour[r.advice])
    for text, x, y, ha, va in [("Challengers", 0.01, 0.99, "left", "top"), ("Leaders", 0.99, 0.99, "right", "top"),
                               ("Niche players", 0.01, 0.01, "left", "bottom"),
                               ("Visionaries", 0.99, 0.01, "right", "bottom")]:
        ax.text(x, y, text, transform=ax.transAxes, ha=ha, va=va, fontsize=11, color="#8A9AAB", weight="bold")
    ax.set(xlabel="Completeness of vision · future score (100 = average firm)",
           ylabel="Ability to execute · present score (Step 3)", title=title)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)


# --------------------------------------------------------------------------- main
def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build", action="store_true", help="rebuild the cache from PATSTAT (TIP only)")
    ap.add_argument("--config", default=CONFIG_PATH)
    args = ap.parse_args(argv)
    cfg = build_config(args.config)

    feat, fam_firm = load_or_build(cfg, args.build)
    feat = add_target(feat, cfg)
    print_checks(feat, cfg)

    exp, chosen = experiments(feat, cfg)
    res = test_stage(feat, chosen, cfg)
    cols = variants()[chosen]
    if res["best"] == "Logistic regression":
        print("\nImportance (mean |SHAP value|, 6.7):\n" + importance(res["model"], res["test"][cols].fillna(0)).round(3).to_string())

    # 6.9 retrain the best model on every labelled family (train, test and the recent years), score the newest
    labelled = feat[feat.complete & feat.role.isin(["train", "test", "recent"])]
    final = clone(res["model"]).fit(labelled[cols].fillna(0), labelled.y.astype(int))
    newest = feat[feat.role == "newest"]
    p_new = pd.Series(final.predict_proba(newest[cols].fillna(0))[:, 1], index=newest.index)
    print(f"\n{len(newest):,} newest families (priority {cfg['newest_years'][0]}-{cfg['newest_years'][1]}) scored with "
          f"the {res['best'].lower()} trained on {len(labelled):,} labelled families")

    # firms Enel can buy or partner with (Step 3 rule)
    excluded = step3.state_firms(fam_firm.firm.unique(), cfg)
    links = fam_firm[~fam_firm.firm.isin(excluded)]
    gone = fam_firm[fam_firm.firm.isin(excluded) & fam_firm.docdb_family_id.isin(newest.index)]
    print(f"State firms left out: {gone.firm.nunique()} with {gone.docdb_family_id.nunique():,} newest families")
    check = firm_check(res["test"], res["p_test"], links, cfg)

    agg_all = aggregate(p_new, links)
    present = (pd.read_csv(cfg["present_csv"], index_col=0).score if cfg["present_csv"].exists() else None)
    top = list(present.index) if present is not None else list(agg_all.sort_values("families").index[-10:])
    agg = agg_all.reindex(top).fillna(0)                 # same firms as the present score; no newest family = 0
    AGG = cfg["aggregation"]
    shown = agg[["families"] + AGGS].rank(ascending=False, method="first").astype(int)
    print(f"\nLeaderboard of the quadrant's firms (position under each aggregation; 7):")
    print(shown.to_string())
    print("Spearman with the patent count: " + ", ".join(
        f"{a} {agg.families.corr(agg[a], method='spearman'):.2f}" for a in AGGS))

    rules = rule_based(feat, links, top, cfg)
    scores = pd.DataFrame({"prediction-based": 100 * agg[AGG] / agg[AGG].mean(), "rule-based": rules.rule_score})
    out = agg.join(rules.drop(columns=["newest families", "rule_score"])).join(scores)
    if present is not None:
        q = quadrant(present.reindex(top), scores[cfg["future"]], set(cfg["large_groups"]))
        out = out.join(q)
        plot_quadrant(q, cfg["figures"] / "step4_quadrant.png", f"The quadrant tomorrow (future score: {cfg['future']})")
        print(f"\nRank correlation present vs future: {q.present.corr(q.future, method='spearman'):.2f}")
    else:
        print(f"\n{cfg['present_csv'].name} not found (run Step 3): firms = the 10 with most newest families, no quadrant")
    print(f"\nFuture score of the quadrant's firms ({AGG}, 100 = average firm):")
    print(out.sort_values(cfg["future"], ascending=False).round(2).to_string())

    emerging = agg_all[agg_all.families >= cfg["min_newest_families"]].assign(
        score=lambda d: 100 * d[AGG] / agg[AGG].mean(), in_quadrant=lambda d: d.index.isin(top))
    emerging = emerging.sort_values(AGG, ascending=False)
    print(f"\nEvery investable firm with {cfg['min_newest_families']}+ newest families ({len(emerging)}), top 15 by {AGG}:")
    print(emerging.head(15).round(2).to_string())

    cfg["output_csv"].parent.mkdir(parents=True, exist_ok=True)
    out.rename_axis("firm").to_csv(cfg["output_csv"])
    emerging.rename_axis("firm").to_csv(cfg["output_csv"].with_name("future_scores_all.csv"))
    pd.concat([exp, res["table"], check.reset_index().rename(columns={"index": "model"}).assign(stage="firm check")]
              ).to_csv(cfg["output_csv"].with_name("future_scores_evaluation.csv"), index=False)
    plot_curves(res["test"].y, res["curves"], cfg["figures"] / "step4_precision_recall.png")
    print(f"\nWritten: {cfg['output_csv'].name}, future_scores_all.csv, future_scores_evaluation.csv, figures in "
          f"{cfg['figures']}")


if __name__ == "__main__":
    main()
