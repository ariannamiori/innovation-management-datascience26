"""
Step 3 · Present score
Team 27 · Utility-scale energy storage · client Enel

What it does
    1. reads the sector's patent families (Step 0 output, one column `docdb_family_id`)
    2. fetches from PATSTAT: applications, CPC codes, applicants, forward citations
    3. keeps the scoring window and the firms with the most families that Enel can buy or partner with
       (no state firms, no universities: config `investable`)
    4. computes four indicators per firm: volume, influence, success, globalization
    5. combines them into one present score (y-axis of the Magic Quadrant: ability to execute, Step 5)
    6. checks how much the ranking depends on the weights

Input   data/dataset_V6.csv (Step 0, config `families_csv`): column `docdb_family_id`
        outputs/tables/firms_to_score.csv (Step 2): column `firm`, the companies to score;
        while it does not exist, the script scores the firms with the most families
        config/sector.yaml: every parameter (sections patstat, investable, present_score, competition)
Output  outputs/tables/present_scores.csv             one row per scored firm
        outputs/tables/present_scores_robustness.csv  rank of each firm under other weights
        outputs/tables/present_scores_excluded.csv    state firms left out, with their families and why

Runs on TIP (needs `epo.tipdata`). Method follows tutorial_4/40_present_value_score.ipynb.
Firm names: psn_name -> firm with harmonize_firms.py (rules and justification: docs/harmonize_firms.md).

    python src/03_present_score.py                    # parameters from config/sector.yaml
    python src/03_present_score.py --window 2010 2018 --volume linear   # one-off experiment, config unchanged
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from common import CONFIG_PATH, load_config
from harmonize_firms import firm_of          # psn_name -> firm (same folder; needs `pip install cleanco`)

INDICATORS = ["volume", "influence", "success", "globalization"]
TUTORIAL_SCHEMES = {                         # the other weights of tutorial 4, section 9 (robustness only)
    "impact first": {"influence": 0.40, "globalization": 0.25, "success": 0.20, "volume": 0.15},
    "size first": {"influence": 0.15, "globalization": 0.25, "success": 0.20, "volume": 0.40},
}
ROOT = CONFIG_PATH.parents[1]                # final/: the paths in the config are relative to it


# --------------------------------------------------------------------------- configuration
def build_config(path: str | Path = CONFIG_PATH) -> dict:
    """The parameters of this step, read from config/sector.yaml (every value is justified in the appendix)."""
    y = load_config(path)
    p, comp = y["present_score"], y["competition"]
    offices = p["success_offices"]
    return dict(
        input_csv=ROOT / y["families_csv"],
        output_csv=ROOT / p["output_csv"],
        firms_csv=ROOT / p["firms_csv"] if p.get("firms_csv") else None,
        env=y["patstat"]["env"],
        chunk=y["patstat"]["chunk"],
        window=tuple(p["window"]),
        last_citation_year=p["last_citation_year"],
        citation_window=p["citation_window"],
        min_cohort=p["min_cohort"],
        keep_ipr=tuple(p["keep_ipr"]) if p["keep_ipr"] else None,
        ep_only=p["ep_only"],
        success_offices=tuple(offices) if offices else None,
        n_firms=comp["n_firms_to_score"],
        min_families=comp["min_families"],
        log_volume=p["log_volume"],
        weights=p["weights"],
        method=p["method"],
        sector=y["investable"]["sector"],
        state_words=y["investable"]["state_words"],
        state_firms=y["investable"]["state_firms"] or {},
    )


CONFIG = build_config()


# --------------------------------------------------------------------------- 1. input
def load_family_ids(path: str | Path) -> list[int]:
    """The sector's DOCDB families, from the Step 0 file."""
    df = pd.read_csv(path)
    if "source" in df.columns:
        print("Input families by source:", df.source.value_counts().to_dict())
    ids = df.docdb_family_id.dropna().astype(int).unique().tolist()
    print(f"{len(ids):,} families read from {path}")
    return ids


# --------------------------------------------------------------------------- 2. PATSTAT
def _chunks(values, size=CONFIG["chunk"]):
    values = [int(v) for v in values]
    for i in range(0, len(values), size):
        yield values[i:i + size]


def fetch_from_patstat(family_ids: list[int], env: str):
    """Four raw tables: applications, CPC codes, applicants, family-to-family citations."""
    from sqlalchemy import func
    from epo.tipdata.patstat import PatstatClient
    from epo.tipdata.patstat.database.models import (
        TLS201_APPLN, TLS206_PERSON, TLS207_PERS_APPLN, TLS224_APPLN_CPC, TLS228_DOCDB_FAM_CITN,
    )

    patstat = PatstatClient(env=env)
    db = patstat.orm()
    try:
        return _fetch(patstat, db, func, family_ids, env, TLS201_APPLN, TLS206_PERSON, TLS207_PERS_APPLN,
                      TLS224_APPLN_CPC, TLS228_DOCDB_FAM_CITN)
    finally:
        try:
            patstat.close_session()          # close now, avoids the harmless error printed at exit
        except Exception:
            pass


def _fetch(patstat, db, func, family_ids, env, TLS201_APPLN, TLS206_PERSON, TLS207_PERS_APPLN,
           TLS224_APPLN_CPC, TLS228_DOCDB_FAM_CITN):
    def run(make_query, ids):
        parts = [patstat.df(make_query(chunk)) for chunk in _chunks(ids)]
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

    # applications of the sector families
    apps = run(lambda c: db.query(
        TLS201_APPLN.appln_id, TLS201_APPLN.docdb_family_id, TLS201_APPLN.appln_auth,
        TLS201_APPLN.appln_kind, TLS201_APPLN.ipr_type, TLS201_APPLN.granted,
        TLS201_APPLN.earliest_filing_year, TLS201_APPLN.earliest_publn_year,
    ).filter(TLS201_APPLN.docdb_family_id.in_(c)), family_ids)
    apps = apps[apps.appln_id < 900_000_000]                    # drop PATSTAT dummy applications
    appln_ids = apps.appln_id.unique()

    # CPC codes, blanks removed
    cpc = run(lambda c: db.query(
        TLS224_APPLN_CPC.appln_id,
        func.replace(TLS224_APPLN_CPC.cpc_class_symbol, " ", "").label("cpc"),
    ).filter(TLS224_APPLN_CPC.appln_id.in_(c)), appln_ids)

    # applicants (applt_seq_nr > 0), with standardised name and sector
    owners = run(lambda c: db.query(
        TLS207_PERS_APPLN.appln_id, TLS206_PERSON.psn_name, TLS206_PERSON.psn_sector,
    ).join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
     .filter(TLS207_PERS_APPLN.applt_seq_nr > 0)
     .filter(TLS207_PERS_APPLN.appln_id.in_(c)), appln_ids)

    # forward citations between families, and the first publication year of each citing family
    cites = run(lambda c: db.query(
        TLS228_DOCDB_FAM_CITN.docdb_family_id.label("citing_family"),
        TLS228_DOCDB_FAM_CITN.cited_docdb_family_id.label("cited_family"),
    ).filter(TLS228_DOCDB_FAM_CITN.cited_docdb_family_id.in_(c)), family_ids)
    if len(cites):
        years = run(lambda c: db.query(
            TLS201_APPLN.docdb_family_id.label("citing_family"),
            func.min(TLS201_APPLN.earliest_publn_year).label("citing_year"),
        ).filter(TLS201_APPLN.docdb_family_id.in_(c))
         .filter(TLS201_APPLN.earliest_publn_year < 9999)
         .group_by(TLS201_APPLN.docdb_family_id), cites.citing_family.unique())
        cites = cites.merge(years, on="citing_family", how="left")

    print(f"PATSTAT ({env}): {len(apps):,} applications, {len(cpc):,} CPC rows, "
          f"{len(owners):,} applicant links, {len(cites):,} citing-cited pairs")
    return apps, cpc, owners, cites


# --------------------------------------------------------------------------- 3. families and firms
def build_families(apps: pd.DataFrame, cpc: pd.DataFrame) -> pd.DataFrame:
    """One row per family: priority year, first publication year, main CPC subclass."""
    fam = (apps.groupby("docdb_family_id")
               .agg(priority_year=("earliest_filing_year", "min"),
                    first_publn_year=("earliest_publn_year", "min")))
    fam.loc[fam.first_publn_year >= 9999, "first_publn_year"] = np.nan   # 9999 = unknown

    # technology area: most frequent CPC subclass, ignoring the Y tags (Y02E is on almost every family)
    c = cpc.merge(apps[["appln_id", "docdb_family_id"]], on="appln_id")
    c = c[~c.cpc.str.startswith("Y")].assign(cpc4=lambda d: d.cpc.str[:4])
    fam["cpc4"] = c.groupby("docdb_family_id").cpc4.agg(lambda s: s.mode().iat[0])
    fam["cpc4"] = fam.cpc4.fillna("NONE")
    return fam


def describe_sample(apps: pd.DataFrame, fam: pd.DataFrame, cfg=CONFIG) -> None:
    """Prints what the sector looks like over time, to choose the window (tutorial 4, 2.1) and the success offices.
    The window must stop before the share granted drops (applications not decided yet) and while most families
    still have a complete citation window."""
    national = apps[(apps.appln_auth != "WO") & (~apps.appln_kind.str.startswith("T"))]
    year_of = national.docdb_family_id.map(fam.priority_year)
    complete = fam.first_publn_year + cfg["citation_window"] <= cfg["last_citation_year"]
    by_year = pd.DataFrame({
        "families": fam.groupby("priority_year").size(),
        "granted_%": (100 * national.granted.eq("Y").groupby(year_of).mean()).round(0),
        "citation_window_complete_%": (100 * complete.groupby(fam.priority_year).mean()).round(0),
    })
    print("\nBy priority year (window check, tutorial 4 section 2.1):")
    print(by_year.loc[2005:].fillna(0).astype(int).to_string())
    offices = apps.groupby("docdb_family_id").appln_auth.agg(set)
    print(f"Families with an EP application: {offices.map(lambda s: 'EP' in s).mean():.0%} · "
          f"only filed in CN: {offices.map(lambda s: s == {'CN'}).mean():.0%}")
    print("Most frequent offices (applications):", apps.appln_auth.value_counts().head(6).to_dict(), "\n")


def state_firms(firms, cfg=CONFIG) -> dict:
    """The state firms Enel cannot buy or partner with: firm -> why. A firm is a state firm if it is in the
    config list, or if its label contains a state word (STATE GRID, POWER GRID, ...). Only the label is read:
    applicant names like ABB POWER GRIDS or SUNGROW POWER SUPPLY belong to private firms."""
    out = {}
    for firm in firms:
        hits = [w for w in cfg["state_words"] if w in firm]
        if firm in cfg["state_firms"]:
            out[firm] = cfg["state_firms"][firm]
        elif hits:
            out[firm] = f"name contains {hits[0]}"
    return out


def select_firms(n_families: pd.Series, cfg=CONFIG, excluded=()) -> list[str]:
    """The firms to score: the given list (Step 2), or the largest portfolios; never an excluded (state) firm."""
    n_families = n_families.drop([f for f in excluded if f in n_families.index])
    firms_csv = cfg.get("firms_csv")
    if firms_csv and not Path(firms_csv).exists():
        print(f"No shortlist yet ({firms_csv}, Step 2): scoring the {cfg['n_firms']} largest portfolios")
        firms_csv = None
    if firms_csv:
        raw = pd.read_csv(firms_csv).firm.astype(str).str.strip()
        wanted = list(dict.fromkeys(firm_of(n) for n in raw))       # a psn_name or a firm label both work
        if set(wanted) & set(excluded):
            print("State firms in the list, not scored:", [f for f in wanted if f in excluded])
            wanted = [f for f in wanted if f not in excluded]
        missing = [f for f in wanted if f not in n_families.index]
        if missing:
            print("Not found in the window (check spelling or the rules in harmonize_firms.py):", missing)
        small = [f for f in wanted if f in n_families.index and n_families[f] < cfg["min_families"]]
        if small:
            print(f"Fewer than {cfg['min_families']} families, rates will be noisy:", small)
        top = [f for f in wanted if f in n_families.index]
    else:
        big = n_families[n_families >= cfg["min_families"]]
        top = list(big.head(cfg["n_firms"]).index)
        if top:
                print(f"Last scored: {top[-1]} ({big.iloc[len(top) - 1]} families) · next: "
                  + ", ".join(f"{f} ({k})" for f, k in big.iloc[len(top):len(top) + 3].items()))
    if not top:
        raise ValueError("No firm to score: check firms_csv, or lower min_families / widen the window.")
    return top


def normalise_citations(fam: pd.DataFrame, min_cohort: int) -> pd.Series:
    """Citations / mean of the same priority year x CPC subclass (1 = average). Small cohorts use the year mean."""
    cohort = fam.groupby(["priority_year", "cpc4"]).fwd
    mean_cohort, size = cohort.transform("mean"), cohort.transform("count")
    mean_year = fam.groupby("priority_year").fwd.transform("mean")
    denom = mean_cohort.where(size >= min_cohort, mean_year)
    small = (size < min_cohort) & fam.fwd.notna()
    print(f"Influence: {fam.fwd.notna().sum():,} families with a complete citation window; "
          f"{small.sum():,} ({small.sum() / max(fam.fwd.notna().sum(), 1):.0%}) are in a cohort of fewer than "
          f"{min_cohort} and use the mean of their priority year")
    return (fam.fwd / denom).where(denom > 0, 0.0).where(fam.fwd.notna())


# --------------------------------------------------------------------------- 4. indicators
def compute_indicators(apps, cpc, owners, cites, cfg=CONFIG) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per scored firm with the four indicators (raw values), and the state firms left out."""
    apps = apps.copy()
    for col in ["appln_auth", "appln_kind", "ipr_type", "granted"]:
        apps[col] = apps[col].astype(str).str.strip()
    if cfg["keep_ipr"]:
        dropped = apps[~apps.ipr_type.isin(cfg["keep_ipr"])]
        print(f"Dropped {len(dropped):,} applications that are not {cfg['keep_ipr']} "
              f"({dropped.ipr_type.value_counts().to_dict()}), granted: "
              f"{dropped.granted.eq('Y').mean():.0%} · kept: {apps[apps.ipr_type.isin(cfg['keep_ipr'])].granted.eq('Y').mean():.0%}")
        apps = apps[apps.ipr_type.isin(cfg["keep_ipr"])]
    if cfg["ep_only"]:
        apps = apps[apps.docdb_family_id.isin(apps.loc[apps.appln_auth == "EP", "docdb_family_id"])]

    # sample: families in the window
    fam = build_families(apps, cpc)
    describe_sample(apps, fam, cfg)
    lo, hi = cfg["window"]
    fam = fam[fam.priority_year.between(lo, hi)].copy()
    apps = apps[apps.docdb_family_id.isin(fam.index)]
    print(f"Window {lo}-{hi}: {len(fam):,} families, {len(apps):,} applications")

    # owners: companies only (no universities), one name per firm, full counting of co-owned families
    own = owners.merge(apps[["appln_id", "docdb_family_id"]], on="appln_id")
    own = own[own.psn_sector.fillna("").str.strip() == cfg["sector"]].copy()
    own["psn_name"] = own.psn_name.str.strip()
    own["firm"] = own.psn_name.map(firm_of)                    # harmonisation: src/harmonize_firms.py
    fam_firm = own[["docdb_family_id", "firm"]].drop_duplicates()

    # who can be scored: no state firms (Enel cannot buy or partner with them)
    n_families = (fam_firm.groupby("firm").docdb_family_id.nunique()
                          .sort_index().sort_values(ascending=False, kind="stable"))   # ties: alphabetical
    excluded = state_firms(n_families.index, cfg)
    top = select_firms(n_families, cfg, excluded)
    left_out = n_families[list(excluded)].rename("families").to_frame()
    left_out["why"] = left_out.index.map(excluded)
    print(f"State firms left out: {len(left_out)} with {left_out.families.sum():,} families "
          f"(largest: {', '.join(left_out.index[:5])})")
    fam_top = fam_firm[fam_firm.firm.isin(top)]

    # influence: forward citations within N years, relative to the same year x CPC subclass
    w = cfg["citation_window"]
    counts = pd.Series(dtype=float)
    if len(cites):
        c = cites.dropna(subset=["citing_year"])
        c = c[c.citing_family != c.cited_family]
        c = c.assign(lag=c.citing_year - c.cited_family.map(fam.first_publn_year))
        counts = c[c.lag.between(0, w)].groupby("cited_family").citing_family.nunique()
    complete = fam.first_publn_year + w <= cfg["last_citation_year"]       # full window observed
    fam["fwd"] = fam.index.to_series().map(counts).fillna(0).where(complete)
    fam["influence"] = normalise_citations(fam, cfg["min_cohort"])

    # national applications: no PCT requests (WO), no translations of EP patents (kind T)
    national = apps[(apps.appln_auth != "WO") & (~apps.appln_kind.str.startswith("T"))]

    # globalization: distinct offices per family
    fam["offices"] = national.groupby("docdb_family_id").appln_auth.nunique()
    fam["offices"] = fam.offices.fillna(1)

    # success: granted / filed, on the offices chosen in the config
    judged = national if cfg["success_offices"] is None else \
        national[national.appln_auth.isin(cfg["success_offices"])]
    judged = judged.merge(fam_top, on="docdb_family_id")

    per_fam = fam_top.merge(fam[["influence", "offices"]], left_on="docdb_family_id", right_index=True)
    firms = pd.DataFrame(index=pd.Index(top, name="firm"))
    firms["families"] = n_families.reindex(top)
    firms["volume"] = firms.families / len(fam)
    firms["influence"] = per_fam.groupby("firm").influence.mean()
    firms["success"] = judged.groupby("firm").granted.apply(lambda s: (s == "Y").mean())
    firms["success_n_apps"] = judged.groupby("firm").size()              # how many decisions it rests on
    firms["globalization"] = per_fam.groupby("firm").offices.mean()
    return firms, left_out


# --------------------------------------------------------------------------- 5. one score
def combine(table: pd.DataFrame, weights: dict, method: str) -> pd.Series:
    """One score per firm. 'mean': 100 = average firm. 'rrf': 100 = first on every indicator."""
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    t = table[w.index]
    t = t.fillna(t.mean())                     # missing indicator -> average firm (neutral)
    if method == "mean":
        return 100 * (t / t.mean() * w).sum(axis=1)
    if method == "rrf":
        c = len(t)
        pos = t.rank(ascending=False, method="min")
        return 100 * (w * (c + 1) / (c + pos)).sum(axis=1)
    raise ValueError("method must be 'mean' or 'rrf'")


def for_scoring(firms: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """The indicator table that enters the score (volume as log of families if log_volume)."""
    table = firms[INDICATORS].copy()
    if cfg.get("log_volume"):
        table["volume"] = np.log1p(firms["families"])
    return table


def robustness(firms: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """Rank of each firm under other choices (each indicator dropped, the other method, the other volume scale);
    prints the Spearman correlation with ours."""
    rank = lambda s: s.rank(ascending=False, method="min")
    table = for_scoring(firms, cfg)
    ranks = {"ours": rank(combine(table, cfg["weights"], cfg["method"]))}
    for k in INDICATORS:
        ranks[f"without {k}"] = rank(combine(table, {j: 1 for j in INDICATORS if j != k}, cfg["method"]))
    for name, w in TUTORIAL_SCHEMES.items():
        ranks[name] = rank(combine(table, w, cfg["method"]))
    other = "rrf" if cfg["method"] == "mean" else "mean"
    ranks[f"method {other}"] = rank(combine(table, cfg["weights"], other))
    flipped = {**cfg, "log_volume": not cfg.get("log_volume")}
    ranks[f"{'linear' if cfg.get('log_volume') else 'log'} volume"] = rank(
        combine(for_scoring(firms, flipped), cfg["weights"], cfg["method"]))
    ranks = pd.DataFrame(ranks).astype(int)
    print("Spearman correlation with our ranking (1 = same order):")
    print(ranks.corr(method="spearman")["ours"].drop("ours").round(2).to_string())
    return ranks


def explain(firms: pd.DataFrame, cfg=CONFIG) -> None:
    """The numbers behind the method choices: skew of each indicator (tutorial 4, 8.3: the mean suits indicators
    with no firm far above 2-3 times the average) and the points each indicator gives (8.5)."""
    table = for_scoring(firms, cfg)
    print("Largest firm / average firm, per indicator (tutorial 8.3: far above 2-3 = skewed):")
    print((table.max() / table.mean()).round(2).to_string())
    if cfg["method"] == "mean":
        w = pd.Series(cfg["weights"], dtype=float)
        points = 100 * table[w.index] / table[w.index].mean() * w / w.sum()
        print("Points per indicator (tutorial 8.5; an average firm gets 100 x weight from each):")
        print(points.assign(score=points.sum(axis=1)).sort_values("score", ascending=False).round(1).to_string())
        print("Gap between best and worst firm, in points:", (points.max() - points.min()).round(1).to_dict())


def score(firms: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    firms = firms.copy()
    firms["score"] = combine(for_scoring(firms, cfg), cfg["weights"], cfg["method"])
    firms["rank"] = firms.score.rank(ascending=False, method="min").astype(int)
    return firms.sort_values("rank")


# --------------------------------------------------------------------------- main
def main(cfg=CONFIG):
    family_ids = load_family_ids(cfg["input_csv"])
    apps, cpc, owners, cites = fetch_from_patstat(family_ids, cfg["env"])
    indicators, left_out = compute_indicators(apps, cpc, owners, cites, cfg)
    firms = score(indicators, cfg)
    explain(firms, cfg)

    out = Path(cfg["output_csv"])
    out.parent.mkdir(parents=True, exist_ok=True)
    firms.round(4).to_csv(out)
    robustness(firms, cfg).to_csv(out.with_name(out.stem + "_robustness.csv"))
    left_out.to_csv(out.with_name(out.stem + "_excluded.csv"))

    print(f"\nPresent score ({cfg['method']}), saved to {out}:")
    print(firms.round(3).to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Step 3 · present score of the sector's firms. "
                                     "Parameters come from config/sector.yaml; the options below override them once.")
    parser.add_argument("--config", default=CONFIG_PATH, help="YAML configuration (default: config/sector.yaml)")
    parser.add_argument("--input", help="CSV with a docdb_family_id column")
    parser.add_argument("--firms", help="CSV with a firm column (Step 2 shortlist)")
    parser.add_argument("--env", choices=["TEST", "PROD"])
    parser.add_argument("--window", nargs=2, type=int, metavar=("FROM", "TO"))
    parser.add_argument("--success-offices", help="comma-separated offices, or 'all'")
    parser.add_argument("--method", choices=["mean", "rrf"])
    parser.add_argument("--citation-window", type=int,
                        help="years of forward citations counted (shorter = recent families can be scored)")
    parser.add_argument("--min-families", type=int)
    parser.add_argument("--volume", choices=["log", "linear"], help="scale of volume in the score")
    args = parser.parse_args()

    cfg = build_config(args.config)
    overrides = {"input_csv": args.input, "firms_csv": args.firms, "env": args.env, "method": args.method,
                 "window": tuple(args.window) if args.window else None, "min_families": args.min_families,
                 "citation_window": args.citation_window, "log_volume": None if args.volume is None else args.volume == "log"}
    cfg.update({k: v for k, v in overrides.items() if v is not None})
    if args.success_offices:
        cfg["success_offices"] = None if args.success_offices == "all" else tuple(args.success_offices.split(","))
    main(cfg)
