"""
Step 3 · Present score
Team 27 · Utility-scale energy storage · client Enel

Method: course notebook 40_present_value_score.ipynb and the kickoff (Deck Step 3). Every choice and its reason:
docs/03_present_score.md. The run prints the numbers behind each choice.

    1. read the sector's families (Step 0) and fetch from PATSTAT: applications, CPC codes, applicants, citations
    2. keep the window and the largest firms Enel can buy or partner with (no state firms, no universities)
    3. four indicators per firm: volume, influence, success, globalization
    4. one score: each indicator / its mean over the scored firms, weighted (100 = average firm)
    5. robustness: the ranking under other weights and methods

Input   config/sector.yaml (families_csv, investable, present_score, competition), outputs/tables/firm_map.csv
Output  outputs/tables/present_scores.csv             one row per scored firm
        outputs/tables/present_scores_robustness.csv  rank of each firm under the other settings
        outputs/tables/present_scores_excluded.csv    state firms left out, with their families and why
        outputs/figures/step3_present_score.png       the ranking as a bar chart

Runs on TIP (needs epo.tipdata), from the top folder of the repo:
    python src/03_present_score.py
    python src/03_present_score.py --volume log       # one-off variant, the config is unchanged
    python src/03_present_score.py --plot             # only the figure, from the saved scores (works without TIP)
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from common import CONFIG_PATH, load_config
from harmonize_firms import firm_of          # psn_name -> firm (docs/harmonize_firms.md)

ROOT = CONFIG_PATH.parents[1]                # top folder of the repo: the paths in the config are relative to it
ORANGE, BLUE = "#EF7B00", "#4F7CA3"          # notebook 50 colours, as in Steps 4 and 5
INDICATORS = ["volume", "influence", "success", "globalization"]
FIGURE = ROOT / "outputs" / "figures" / "step3_present_score.png"
TUTORIAL_WEIGHTS = {                         # tutorial 4, section 9: the other weights of the robustness check
    "impact first": {"influence": 0.40, "globalization": 0.25, "success": 0.20, "volume": 0.15},
    "size first": {"influence": 0.15, "globalization": 0.25, "success": 0.20, "volume": 0.40},
}


def build_config(path: str | Path = CONFIG_PATH) -> dict:
    """The parameters of this step, from config/sector.yaml."""
    y = load_config(path)
    p, comp, inv = y["present_score"], y["competition"], y["investable"]
    return dict(
        input_csv=ROOT / y["families_csv"], output_csv=ROOT / p["output_csv"],
        firms_csv=ROOT / p["firms_csv"] if p.get("firms_csv") else None,
        env=y["patstat"]["env"], chunk=y["patstat"]["chunk"],
        n_firms=comp["n_firms_to_score"], min_families=comp["min_families"],
        short_names=y["quadrant"]["short_names"] or {},      # labels on the figure, as in Step 5
        sector=inv["sector"], state_words=inv["state_words"], state_firms=inv["state_firms"] or {},
        **{k: p[k] for k in ["window", "last_citation_year", "citation_window", "min_cohort", "keep_ipr",
                             "log_volume", "weights", "method"]},
    )


CONFIG = build_config()


# --------------------------------------------------------------------------- 1. data
def load_family_ids(path) -> list[int]:
    """The sector's DOCDB families, from the Step 0 file (column docdb_family_id)."""
    ids = pd.read_csv(path, usecols=["docdb_family_id"]).docdb_family_id.dropna().astype(int).unique().tolist()
    print(f"{len(ids):,} families read from {path}")
    return ids


def fetch_from_patstat(family_ids: list[int], env: str, chunk: int = CONFIG["chunk"]):
    """Four tables: applications, CPC codes, applicants, family-to-family citations."""
    from sqlalchemy import func
    from epo.tipdata.patstat import PatstatClient
    from epo.tipdata.patstat.database.models import (
        TLS201_APPLN as A, TLS206_PERSON as P, TLS207_PERS_APPLN as PA, TLS224_APPLN_CPC as C,
        TLS228_DOCDB_FAM_CITN as F,
    )
    patstat = PatstatClient(env=env)
    db = patstat.orm()

    def run(make_query, ids):                # one query per chunk of ids, so each IN (...) stays small
        ids = [int(i) for i in ids]
        parts = [patstat.df(make_query(ids[i:i + chunk])) for i in range(0, len(ids), chunk)]
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

    try:
        apps = run(lambda c: db.query(A.appln_id, A.docdb_family_id, A.appln_auth, A.appln_kind, A.ipr_type,
                                      A.granted, A.earliest_filing_year, A.earliest_publn_year)
                   .filter(A.docdb_family_id.in_(c)), family_ids)
        apps = apps[apps.appln_id < 900_000_000]                 # PATSTAT dummy applications
        cpc = run(lambda c: db.query(C.appln_id, func.replace(C.cpc_class_symbol, " ", "").label("cpc"))
                  .filter(C.appln_id.in_(c)), apps.appln_id.unique())
        owners = run(lambda c: db.query(PA.appln_id, P.psn_name, P.psn_sector)
                     .join(P, P.person_id == PA.person_id)
                     .filter(PA.applt_seq_nr > 0).filter(PA.appln_id.in_(c)), apps.appln_id.unique())
        cites = run(lambda c: db.query(F.docdb_family_id.label("citing_family"),
                                       F.cited_docdb_family_id.label("cited_family"))
                    .filter(F.cited_docdb_family_id.in_(c)), family_ids)
        years = run(lambda c: db.query(A.docdb_family_id.label("citing_family"),
                                       func.min(A.earliest_publn_year).label("citing_year"))
                    .filter(A.docdb_family_id.in_(c)).filter(A.earliest_publn_year < 9999)
                    .group_by(A.docdb_family_id), cites.citing_family.unique() if len(cites) else [])
        cites = (cites.merge(years, on="citing_family", how="left") if len(cites)
                 else pd.DataFrame(columns=["citing_family", "cited_family", "citing_year"]))
    finally:
        try:
            patstat.close_session()          # avoids a harmless error message at exit
        except Exception:
            pass
    print(f"PATSTAT ({env}): {len(apps):,} applications, {len(cpc):,} CPC rows, "
          f"{len(owners):,} applicant links, {len(cites):,} citing-cited pairs")
    return apps, cpc, owners, cites


# --------------------------------------------------------------------------- 2. families and firms
def build_families(apps: pd.DataFrame, cpc: pd.DataFrame) -> pd.DataFrame:
    """One row per family: priority year, first publication year, main CPC subclass (Y tags ignored)."""
    fam = apps.groupby("docdb_family_id").agg(priority_year=("earliest_filing_year", "min"),
                                              first_publn_year=("earliest_publn_year", "min"))
    fam.loc[fam.first_publn_year >= 9999, "first_publn_year"] = np.nan        # 9999 = unknown
    c = cpc.merge(apps[["appln_id", "docdb_family_id"]], on="appln_id")
    c = c[~c.cpc.str.startswith("Y")].assign(cpc4=lambda d: d.cpc.str[:4])     # Y02E is on almost every family
    fam["cpc4"] = c.groupby("docdb_family_id").cpc4.agg(lambda s: s.mode().iat[0])
    fam["cpc4"] = fam.cpc4.fillna("NONE")
    return fam


def national_only(apps: pd.DataFrame) -> pd.DataFrame:
    """National applications: no PCT requests (WO), no translations of EP patents (kind T)."""
    return apps[(apps.appln_auth != "WO") & (~apps.appln_kind.str.startswith("T"))]


def window_check(apps: pd.DataFrame, fam: pd.DataFrame, cfg=CONFIG) -> None:
    """Tutorial 4, 2.1: per priority year, the share granted and the share with a complete citation window.
    The window must end before they drop."""
    nat = national_only(apps)
    complete = fam.first_publn_year + cfg["citation_window"] <= cfg["last_citation_year"]
    table = pd.DataFrame({
        "families": fam.groupby("priority_year").size(),
        "granted_%": 100 * nat.granted.eq("Y").groupby(nat.docdb_family_id.map(fam.priority_year)).mean(),
        "citation_window_complete_%": 100 * complete.groupby(fam.priority_year).mean(),
    })
    print("\nWindow check (tutorial 4, 2.1):")
    print(table.loc[2005:].fillna(0).round(0).astype(int).to_string())
    offices = apps.groupby("docdb_family_id").appln_auth.agg(set)
    print(f"Families with an EP application: {offices.map(lambda s: 'EP' in s).mean():.0%} · "
          f"only filed in CN: {offices.map(lambda s: s == {'CN'}).mean():.0%}\n")


def state_firms(firms, cfg=CONFIG) -> dict:
    """The firms Enel cannot buy or partner with: firm -> why. In the config list, or a state word in the firm
    label (only the label: applicant names like ABB POWER GRIDS belong to private firms)."""
    out = {}
    for firm in firms:
        words = [w for w in cfg["state_words"] if w in firm]
        if firm in cfg["state_firms"]:
            out[firm] = cfg["state_firms"][firm]
        elif words:
            out[firm] = f"name contains {words[0]}"
    return out


def select_firms(n_families: pd.Series, cfg=CONFIG, excluded=()) -> list[str]:
    """The firms to score: the shortlist (firms_csv) if it exists, else the n_firms largest with at least
    min_families families. Never a state firm. n_families is sorted, largest first, ties alphabetical."""
    n_families = n_families.drop([f for f in excluded if f in n_families.index])
    if cfg["firms_csv"] and Path(cfg["firms_csv"]).exists():
        wanted = dict.fromkeys(firm_of(n) for n in pd.read_csv(cfg["firms_csv"]).firm.astype(str).str.strip())
        top = [f for f in wanted if f in n_families.index]
        if len(top) < len(wanted):
            print("Shortlist firms not scored (state firm, or no family in the window):",
                  [f for f in wanted if f not in top])
    else:
        big = n_families[n_families >= cfg["min_families"]]
        top = list(big.index[:cfg["n_firms"]])
        print(f"No shortlist: the {len(top)} largest firms. Next ones: "
              + ", ".join(f"{f} ({k})" for f, k in big.iloc[len(top):len(top) + 3].items()))
    if not top:
        raise ValueError("No firm to score: check firms_csv, min_families or the window.")
    return top


def normalise_citations(fam: pd.DataFrame, min_cohort: int) -> pd.Series:
    """Citations / mean of the same priority year x CPC subclass (1 = average); cohorts smaller than min_cohort
    use the mean of the priority year."""
    cohort = fam.groupby(["priority_year", "cpc4"]).fwd
    small = cohort.transform("count") < min_cohort
    denom = cohort.transform("mean").where(~small, fam.groupby("priority_year").fwd.transform("mean"))
    has = fam.fwd.notna()
    print(f"Influence: {has.sum():,} families with a complete citation window, "
          f"{(small & has).sum():,} of them in a cohort smaller than {min_cohort} (year mean used)")
    return (fam.fwd / denom).where(denom > 0, 0.0).where(has)


# --------------------------------------------------------------------------- 3. indicators
def compute_indicators(apps, cpc, owners, cites, cfg=CONFIG) -> tuple[pd.DataFrame, pd.DataFrame]:
    """One row per scored firm with the four indicators, and the table of state firms left out."""
    apps = apps.copy()
    for col in ["appln_auth", "appln_kind", "ipr_type", "granted"]:
        apps[col] = apps[col].astype(str).str.strip()
    keep = apps.ipr_type.isin(cfg["keep_ipr"])                 # inventions only, no utility models
    print(f"Dropped {(~keep).sum():,} applications that are not {cfg['keep_ipr']}: "
          f"{apps[~keep].granted.eq('Y').mean():.0%} granted, against {apps[keep].granted.eq('Y').mean():.0%}")
    apps = apps[keep]

    # families in the window
    fam = build_families(apps, cpc)
    window_check(apps, fam, cfg)
    fam = fam[fam.priority_year.between(*cfg["window"])].copy()
    apps = apps[apps.docdb_family_id.isin(fam.index)]
    print(f"Window {cfg['window'][0]}-{cfg['window'][1]}: {len(fam):,} families")

    # firms: companies only, harmonised names, full counting of co-owned families
    own = owners.merge(apps[["appln_id", "docdb_family_id"]], on="appln_id")
    own = own[own.psn_sector.fillna("").str.strip() == cfg["sector"]]
    fam_firm = (own.assign(firm=own.psn_name.str.strip().map(firm_of))[["docdb_family_id", "firm"]]
                   .drop_duplicates())
    n_families = (fam_firm.groupby("firm").docdb_family_id.nunique()
                          .sort_index().sort_values(ascending=False, kind="stable"))
    excluded = state_firms(n_families.index, cfg)
    left_out = n_families[list(excluded)].rename("families").to_frame().assign(why=lambda d: d.index.map(excluded))
    print(f"State firms left out: {len(left_out)}, with {left_out.families.sum():,} families")
    top = select_firms(n_families, cfg, excluded)
    fam_top = fam_firm[fam_firm.firm.isin(top)]

    # influence: distinct citing families within N years of first publication, only if the window is complete
    w = cfg["citation_window"]
    c = cites.dropna(subset=["citing_year"])
    c = c[c.citing_family != c.cited_family]                   # a family citing itself
    lag = c.citing_year - c.cited_family.map(fam.first_publn_year)
    counts = c[lag.between(0, w)].groupby("cited_family").citing_family.nunique()
    complete = fam.first_publn_year + w <= cfg["last_citation_year"]
    fam["fwd"] = fam.index.to_series().map(counts).fillna(0).where(complete)
    fam["influence"] = normalise_citations(fam, cfg["min_cohort"])

    # globalization: national offices per family · success: granted / filed national applications
    nat = national_only(apps)
    fam["offices"] = nat.groupby("docdb_family_id").appln_auth.nunique()
    fam["offices"] = fam.offices.fillna(1)
    judged = nat.merge(fam_top, on="docdb_family_id")
    per_fam = fam_top.merge(fam[["influence", "offices"]], left_on="docdb_family_id", right_index=True)

    firms = pd.DataFrame(index=pd.Index(top, name="firm"))
    firms["families"] = n_families.reindex(top)
    firms["volume"] = firms.families / len(fam)                # share of ALL the window's families
    firms["influence"] = per_fam.groupby("firm").influence.mean()
    firms["success"] = judged.groupby("firm").granted.apply(lambda s: (s == "Y").mean())
    firms["success_n_apps"] = judged.groupby("firm").size()    # applications the rate rests on
    firms["globalization"] = per_fam.groupby("firm").offices.mean()
    return firms, left_out


# --------------------------------------------------------------------------- 4. one score, 5. robustness
def for_scoring(firms: pd.DataFrame, log_volume: bool) -> pd.DataFrame:
    """The indicators as they enter the score (volume as log of families if log_volume)."""
    table = firms[INDICATORS].copy()
    if log_volume:
        table["volume"] = np.log1p(firms.families)
    return table


def combine(table: pd.DataFrame, weights: dict, method: str) -> pd.Series:
    """Tutorial 4, 8.5. 'mean': 100 x weighted mean of indicator / its mean (100 = average firm).
    'rrf': reciprocal rank fusion with c = number of firms (100 = first on every indicator)."""
    w = pd.Series(weights, dtype=float)
    w = w / w.sum()
    t = table[w.index]
    t = t.fillna(t.mean())                     # a missing indicator counts as the average firm
    if method == "mean":
        return 100 * (t / t.mean() * w).sum(axis=1)
    if method == "rrf":
        pos = t.rank(ascending=False, method="min")
        return 100 * (w * (len(t) + 1) / (len(t) + pos)).sum(axis=1)
    raise ValueError("method must be 'mean' or 'rrf'")


def score(firms: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    firms = firms.copy()
    firms["score"] = combine(for_scoring(firms, cfg["log_volume"]), cfg["weights"], cfg["method"])
    firms["rank"] = firms.score.rank(ascending=False, method="min").astype(int)
    return firms.sort_values("rank")


def explain(firms: pd.DataFrame, cfg=CONFIG) -> None:
    """Tutorial 4, 8.3: largest / average firm per indicator (far above 2-3 = skewed: use log or ranks).
    Tutorial 4, 8.5: the points each indicator gives to each firm."""
    table = for_scoring(firms, cfg["log_volume"])
    print("Largest firm / average firm:", (table.max() / table.mean()).round(2).to_dict())
    w = pd.Series(cfg["weights"], dtype=float)
    points = 100 * table[w.index] / table[w.index].mean() * w / w.sum()
    print("Points per indicator (an average firm gets 100 x weight from each):")
    print(points.round(1).to_string())
    print("Gap between best and worst firm, in points:", (points.max() - points.min()).round(1).to_dict())


def robustness(firms: pd.DataFrame, cfg=CONFIG) -> pd.DataFrame:
    """Rank of each firm without each indicator, with the tutorial's other weights, the other method and the
    other volume scale; prints the Spearman correlation with ours (tutorial 4, section 9)."""
    rank = lambda s: s.rank(ascending=False, method="min").astype(int)
    table, method = for_scoring(firms, cfg["log_volume"]), cfg["method"]
    ranks = {"ours": rank(combine(table, cfg["weights"], method))}
    for k in INDICATORS:
        ranks[f"without {k}"] = rank(combine(table, {j: 1 for j in INDICATORS if j != k}, method))
    for name, w in TUTORIAL_WEIGHTS.items():
        ranks[name] = rank(combine(table, w, method))
    other = "rrf" if method == "mean" else "mean"
    ranks[f"method {other}"] = rank(combine(table, cfg["weights"], other))
    flipped = for_scoring(firms, not cfg["log_volume"])
    ranks["linear volume" if cfg["log_volume"] else "log volume"] = rank(combine(flipped, cfg["weights"], method))
    ranks = pd.DataFrame(ranks)
    print("Spearman correlation with our ranking (1 = same order):")
    print(ranks.corr(method="spearman")["ours"].drop("ours").round(2).to_string())
    return ranks


# --------------------------------------------------------------------------- 6. figure
def plot_scores(firms: pd.DataFrame, path: Path, cfg=CONFIG, notes: pd.Series | None = None) -> None:
    """The ranking as bars (columns score and families). Blue = the largest firms of the window (n_firms), orange =
    the firms the shortlist adds because they grew after the window (docs/03_present_score.md).
    notes: a number per firm, in brackets after its score (Step 4: the newest families)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    t = firms.sort_values("score")                             # barh draws from the bottom: the best firm on top
    largest = set(firms.families.nlargest(cfg["n_firms"]).index)
    names = [cfg["short_names"].get(f, f.title()) for f in t.index]
    fig, ax = plt.subplots(figsize=(5.5, 3.6))                 # its size on the slide, so the text stays readable
    for label, colour, keep in [("Established", BLUE, t.index.isin(largest)),
                                ("Recently growing", ORANGE, ~t.index.isin(largest))]:
        ax.barh(np.flatnonzero(keep), t.score[keep], color=colour, height=0.72, label=label)
    for i, v in enumerate(t.score):
        value = ax.text(v + 1.5, i, f"{v:.0f}", va="center", fontsize=8.5, weight="bold")
        if notes is not None:
            ax.annotate(f" ({notes[t.index[i]]:.0f})", (1, 0.5), xycoords=value, va="center", fontsize=8.5,
                        color="#4A5A6A")
    ax.set_yticks(range(len(t)), names, fontsize=9)
    ax.set_ylim(-0.6, len(t) - 0.4)
    ax.set_xticks([])                                          # every bar carries its value
    ax.tick_params(length=0)
    ax.spines[["top", "right", "bottom"]].set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc="lower right")
    fig.tight_layout(pad=0.3)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=300)
    plt.close(fig)
    print(f"Figure saved to {path}")


def main(cfg=CONFIG):
    apps, cpc, owners, cites = fetch_from_patstat(load_family_ids(cfg["input_csv"]), cfg["env"])
    indicators, left_out = compute_indicators(apps, cpc, owners, cites, cfg)
    firms = score(indicators, cfg)
    if cfg["method"] == "mean":
        explain(firms, cfg)

    out = Path(cfg["output_csv"])
    out.parent.mkdir(parents=True, exist_ok=True)
    firms.round(4).to_csv(out)
    robustness(firms, cfg).to_csv(out.with_name(out.stem + "_robustness.csv"))
    left_out.to_csv(out.with_name(out.stem + "_excluded.csv"))
    print(f"\nPresent score ({cfg['method']}), saved to {out}:")
    print(firms.round(3).to_string())
    plot_scores(firms, FIGURE, cfg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Step 3 · present score. Parameters from config/sector.yaml; "
                                                 "the options override them for one run.")
    parser.add_argument("--config", default=CONFIG_PATH)
    parser.add_argument("--env", choices=["TEST", "PROD"])
    parser.add_argument("--window", nargs=2, type=int, metavar=("FROM", "TO"))
    parser.add_argument("--volume", choices=["log", "linear"])
    parser.add_argument("--plot", action="store_true", help="only redraw the figure from the saved scores")
    args = parser.parse_args()
    cfg = build_config(args.config)
    if args.env:
        cfg["env"] = args.env
    if args.window:
        cfg["window"] = args.window
    if args.volume:
        cfg["log_volume"] = args.volume == "log"
    if args.plot:
        plot_scores(pd.read_csv(cfg["output_csv"], index_col="firm"), FIGURE, cfg)
    else:
        main(cfg)
