"""Step 6 · Strategic analysis and recommendation: the evidence behind the firm we recommend to Enel.

Team 27 · Utility-scale energy storage · client Enel.

1. Core competence signals of the compared firms (brief, 'From core competences to dynamic capabilities'):
     scope          distinct CPC subclasses, and an 'effective number' that accounts for balance
     size           families per year, families 2023-25, distinct inventors
     experience     years from the firm's first sector family to the end of the window
     ambidexterity  share of recent families with a CPC pair new to the firm
   plus a robustness check that adds Sungrow's name variants.
2. Fit with the client: Enel's whole patent portfolio (all technologies), its CPC classes, and the CPC main
   groups it shares with each firm of the quadrant, in detail for the recommended firm.
3. Specialisation in the technologies Enel lacks: Revealed Technological Advantage (Patel and Pavitt 1997) of each
   firm of the quadrant in power conversion (H02M), batteries (H01M) and inverters (H02M7).

Input   data/dataset_V6.csv (Step 0) · outputs/tables/firm_map.csv (harmonisation) · quadrant.csv (Step 5)
        outputs/tables/step4_families.csv, step4_family_firms.csv, step4_groups.csv (Step 4's cache)
        PATSTAT: tls201, tls206, tls207, tls224
Output  outputs/tables/core_signals.csv, core_signals_top_subclasses.csv, core_signals_robustness.csv
        outputs/tables/step6_enel_classes.csv     Enel's families per CPC class (appendix 6.1)
        outputs/tables/step6_enel_subfields.csv   Enel's families in the subfields of slide 8, all its patents
        outputs/tables/step6_enel_overlap.csv     CPC main groups shared with Enel, per firm of the quadrant (6.2)
        outputs/tables/step6_firm_groups.csv      the recommended firm's CPC main groups, shared or not (6.3)
        outputs/tables/step6_specialisation.csv   families, share, active years and RTA per firm (6.2, 6.3, slide 18)

Runs on TIP, from the top folder of the repo, after Steps 4 and 5:  python src/06_recommendation.py
"""

from itertools import combinations
from pathlib import Path
import re

import pandas as pd
from sqlalchemy import func, or_

from epo.tipdata.patstat import PatstatClient
from epo.tipdata.patstat.database.models import (
    TLS201_APPLN,
    TLS206_PERSON,
    TLS207_PERS_APPLN,
    TLS224_APPLN_CPC,
)

from common import load_config
from harmonize_firms import firm_of

# ---- CONFIG (move to config/sector.yaml) -------------------------------------------------
BATCH_SIZE = 200
CUTOFF_YEAR = 2010

FIRMS = ["SUNGROW", "PANASONIC", "DELTA ELECTRONICS"]  # exact harmonised names
YEAR_MIN, LAST_COMPLETE, YEAR_MAX = 2000, 2022, 2025
RECENT_START = 2023
PAIR_LEVEL = 4
NEW_TO = "firm"

PICK = "SUNGROW"                                       # the recommended firm: compared with Enel in detail

ROOT = Path(__file__).resolve().parents[1]             # top folder of the repo
CFG = load_config()
ENV = CFG["patstat"]["env"]
DATASET_FILE = ROOT / CFG["families_csv"]              # data/dataset_V6.csv
TABLE_DIR = ROOT / "outputs/tables"

TARGET_CLASSES = ["H02J", "H02M", "G01R", "H01M"]
RTA_CLASSES = ["H02M", "H01M", "H02M7"]                # power conversion, batteries, inverters (AC/DC conversion)
SLIDE2_SUBFIELDS = ["H02J3/32", "H02J3/38", "H02J3/00", "Y02E70/30", "Y02E10/56"]

CATEGORIES = {
    "Grid integration, dispatch & regulation": {
        "H02J1", "H02J3", "H02J4", "H02J7", "H02J9", "H02J13", "H02J15", "H02P9", "G05F1"
    },
    "Power electronics & conversion": {
        "H02M1", "H02M3", "H02M5", "H02M7", "H02B1"
    },
    "Protection, thermal & enclosure": {
        "H02H1", "H02H3", "H02H5", "H02H7", "G01K7", "G01K13", "G05D23", "H05K5", "H05K7"
    },
    "Battery, storage & electrochemistry": {
        "H01M8", "H01M10", "H01M50"
    },
    "Solar PV & EV-to-grid": {
        "H02S10", "H02S40", "H02S50", "H10F77", "B60L53", "B60L55"
    },
    "Measurement, diagnostics & comms": {
        "G01R19", "G01R22", "G01R27", "G01R31", "H04L69"
    },
    "Digital, AI & market operations": {
        "G06F17", "G06F18", "G06F30", "G06N20", "G06Q10", "G06Q30", "G06Q50"
    },
    "Hydrogen, filtration & niche": {
        "B01D46", "C25B1", "C25B9", "C25B15", "G21H1"
    },
}
# -------------------------------------------------------------------------------------------


def subclass(c, n=PAIR_LEVEL):
    return str(c).replace(" ", "")[:n]


def effective_number(counts):
    """1 / sum(share^2): how many equally used subclasses would give the same spread."""
    s = counts / counts.sum()
    return float(1.0 / (s ** 2).sum())


def family_pairs(cpc):
    """Set of unordered CPC-subclass pairs per family."""
    cpc = cpc.assign(sub=cpc["cpc"].map(subclass)).drop_duplicates(["unit_id", "sub"])
    out = {}
    for uid, g in cpc.groupby("unit_id"):
        out[uid] = {tuple(sorted(p)) for p in combinations(sorted(g["sub"].unique()), 2)}
    return out


def signals(fam, cpc, inv, firms=FIRMS):
    fam = fam[(fam.year >= YEAR_MIN) & (fam.year <= YEAR_MAX)].drop_duplicates(["unit_id", "applicant"])
    cpc = cpc.assign(sub=cpc["cpc"].map(subclass)).drop_duplicates(["unit_id", "sub"])
    pairs = family_pairs(cpc)
    year_of = fam.drop_duplicates("unit_id").set_index("unit_id")["year"]

    # pairs seen in the whole sector before each year (for NEW_TO == 'sector')
    sector_first_year = {}
    for uid, ps in pairs.items():
        if uid not in year_of.index:
            continue
        for p in ps:
            y = year_of[uid]
            if p not in sector_first_year or y < sector_first_year[p]:
                sector_first_year[p] = y

    rows = []
    for f in firms:
        ff = fam[fam.applicant == f]
        if ff.empty:
            rows.append({"firm": f, "families": 0})
            continue
        ids = set(ff.unit_id)
        subs = cpc[cpc.unit_id.isin(ids)]["sub"].value_counts()
        complete = ff[ff.year <= LAST_COMPLETE]
        recent = ff[ff.year >= RECENT_START]
        first = int(ff.year.min())

        # ambidexterity: share of recent families with >=1 pair that is new
        seen = set()
        for uid in ff[ff.year < RECENT_START].unit_id:
            seen |= pairs.get(uid, set())
        n_new = 0
        n_testable = 0
        for uid in recent.unit_id:
            ps = pairs.get(uid, set())
            if not ps:
                continue
            n_testable += 1
            if NEW_TO == "firm":
                is_new = any(p not in seen for p in ps)
            else:
                is_new = any(sector_first_year.get(p, 9999) >= RECENT_START for p in ps)
            n_new += int(is_new)

        rows.append({
            "firm": f,
            "families": len(ids),
            # scope
            "cpc_subclasses": int(len(subs)),
            "cpc_effective_number": round(effective_number(subs), 1),
            # size
            "families_per_year_complete": round(len(complete) / max(1, LAST_COMPLETE - max(first, YEAR_MIN) + 1), 1),
            "families_recent": int(len(recent)),
            "inventors": int(inv[inv.unit_id.isin(ids)]["inventor_id"].nunique()),
            # experience
            "first_family_year": first,
            "years_active": LAST_COMPLETE - first + 1,
            "left_censored": first <= YEAR_MIN + 4,
            # ambidexterity
            "recent_testable": n_testable,
            "recent_with_new_pair": n_new,
            f"share_recent_with_new_pair_({NEW_TO})": round(n_new / n_testable, 2) if n_testable else None,
        })
    return pd.DataFrame(rows)


def top_subclasses(fam, cpc, firms=FIRMS, n=5):
    """The n largest CPC subclasses of each firm (4 characters, e.g. H02J): evidence for the scope signal.
    Add the official definitions from the CPC scheme when you put this on a slide."""
    fam = fam[(fam.year >= YEAR_MIN) & (fam.year <= YEAR_MAX)].drop_duplicates(["unit_id", "applicant"])
    cpc = cpc.assign(sub=cpc["cpc"].map(lambda c: subclass(c, 4))).drop_duplicates(["unit_id", "sub"])
    rows = []
    for f in firms:
        ids = set(fam[fam.applicant == f].unit_id)
        if not ids:
            continue
        counts = cpc[cpc.unit_id.isin(ids)]["sub"].value_counts().head(n)
        for rank, (sub, k) in enumerate(counts.items(), 1):
            rows.append({
                "firm": f,
                "rank": rank,
                "subclass": sub,
                "families": int(k),
                "share_of_firm_families": round(k / len(ids), 2),
            })
    return pd.DataFrame(rows)


def name_variants(fam, keywords=("SUNGROW", "PANASONIC", "DELTA ELECTRONICS")):
    """Families per firm label that contains a keyword. Shows how large the labels are that the harmonisation
    map keeps apart (names outside the map, joint ventures). Do not merge them by hand: the team rule is
    'rules only' (appendix section 1.5); list the size in the limitations instead."""
    out = {}
    for kw in keywords:
        m = fam[fam["applicant"].astype(str).str.upper().str.contains(kw, na=False)]
        out[kw] = m.groupby("applicant").unit_id.nunique().sort_values(ascending=False)
    return out


def fid_filter(ids):
    """OR-of-chunks filter on docdb_family_id so >1,000 IDs never exceed SQL limits."""
    chunks = [ids[i:i + 1000] for i in range(0, len(ids), 1000)]
    return or_(*(TLS201_APPLN.docdb_family_id.in_(c) for c in chunks))


def to_main_group_series(series: pd.Series) -> pd.Series:
    """Normalize CPC symbols to uppercase main groups (e.g., 'H02J3/00' -> 'H02J3')."""
    return (
        series.dropna()
        .astype(str)
        .str.strip()
        .str.split("/")
        .str[0]
        .str.replace(r"\s+", "", regex=True)
        .str.upper()
    )


def norm_cpc(series: pd.Series) -> pd.Series:
    """Normalize CPC symbols by stripping whitespace and uppercasing."""
    return series.astype(str).str.strip().str.replace(r"\s+", "", regex=True).str.upper()


def run_core_signals(patstat, db):
    """Compute core competence signals for FIRMS from dataset_V6.csv + PATSTAT PROD."""
    df_raw = pd.read_csv(DATASET_FILE, low_memory=False)
    merged_fids = sorted(
        pd.to_numeric(df_raw["docdb_family_id"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )
    print(f"Loaded {len(merged_fids):,} family IDs from dataset_V6.csv")

    ff = fid_filter(merged_fids)
    family_year = func.min(TLS201_APPLN.earliest_filing_year)
    families = (
        db.query(
            TLS201_APPLN.docdb_family_id.label("unit_id"),
            family_year.label("year"),
        )
        .filter(TLS201_APPLN.ipr_type == "PI", ff)
        .group_by(TLS201_APPLN.docdb_family_id)
        .having(family_year.between(YEAR_MIN, YEAR_MAX))
        .subquery()
    )

    q_fam = (
        db.query(families.c.unit_id, families.c.year, TLS206_PERSON.psn_name)
        .select_from(families)
        .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == families.c.unit_id)
        .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
        .join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
        .filter(TLS207_PERS_APPLN.applt_seq_nr > 0)
        .distinct()
    )
    fam = patstat.df(q_fam)
    fam["applicant"] = fam["psn_name"].map(firm_of)
    fam = fam[["unit_id", "year", "applicant"]].drop_duplicates(["unit_id", "applicant"])

    # Quick check for exact harmonised names so nothing silently shows 0 families
    for kw in ["SUNGROW", "PANASONIC", "DELTA"]:
        matches = sorted(
            fam.loc[
                fam["applicant"].astype(str).str.upper().str.contains(kw, na=False),
                "applicant",
            ].unique()
        )
        print(f"Matches for '{kw}': {matches}")

    # Build cpc (unit_id, cpc) — all CPC symbols for those families
    q_cpc = (
        db.query(
            families.c.unit_id,
            func.replace(TLS224_APPLN_CPC.cpc_class_symbol, " ", "").label("cpc"),
        )
        .select_from(families)
        .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == families.c.unit_id)
        .join(TLS224_APPLN_CPC, TLS224_APPLN_CPC.appln_id == TLS201_APPLN.appln_id)
        .distinct()
    )
    cpc = patstat.df(q_cpc)

    # Build inv (unit_id, inventor_id) — inventors only
    q_inv = (
        db.query(families.c.unit_id, TLS206_PERSON.person_id.label("inventor_id"))
        .select_from(families)
        .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == families.c.unit_id)
        .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
        .join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
        .filter(TLS207_PERS_APPLN.invt_seq_nr > 0)
        .distinct()
    )
    inv = patstat.df(q_inv)

    # Run signals() and save CSV
    out = signals(fam, cpc, inv)
    top = top_subclasses(fam, cpc)
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    top.to_csv(TABLE_DIR / "core_signals_top_subclasses.csv", index=False)
    print("\n=== TOP SUBCLASSES ===\n" + top.to_string(index=False))
    for kw, s in name_variants(fam).items():
        print(f"\n=== Families per label containing '{kw}' ===\n" + s.to_string())
    out.to_csv(TABLE_DIR / "core_signals.csv", index=False)
    print("\n=== CORE SIGNALS ===")
    print(out.T.to_string())

    # --- robustness check: add Sungrow's name variants to the main label ---
    var = [
        "SUNGROW POWER SUPPLY",
        "SUNGROW ENERGY STORAGE TECHNOLOGY",
        "HEFEI SUNGROW RENEWABLE ENERGY SCI AND TECH",
        "SUNGROW RENEWABLES DEVELOPMENT",
        "SUNGROW HYDROGEN SCI AND TECH",
    ]
    fam2 = fam.copy()
    fam2.loc[fam2.applicant.isin(var), "applicant"] = "SUNGROW"
    fam2 = fam2.drop_duplicates(["unit_id", "applicant"])
    out2 = signals(fam2, cpc, inv)
    out2.to_csv(TABLE_DIR / "core_signals_robustness.csv", index=False)
    print("\n=== ROBUSTNESS: Sungrow with its name variants ===")
    print(out2.T.to_string())


def run_enel_fit_and_comparison(patstat, db):
    """Extract Enel portfolio, CPC counts, quadrant peer table, and Sungrow overlap."""
    sql_enel_filter = or_(
        func.upper(TLS206_PERSON.psn_name).like("ENEL %"),
        func.upper(TLS206_PERSON.psn_name).like("% ENEL %"),
        func.upper(TLS206_PERSON.psn_name).like("% ENEL"),
        func.upper(TLS206_PERSON.person_name).like("ENEL %"),
        func.upper(TLS206_PERSON.person_name).like("% ENEL %"),
        func.upper(TLS206_PERSON.person_name).like("% ENEL"),
        func.upper(TLS206_PERSON.psn_name).like("%E-DISTRIBUZIONE%"),
        func.upper(TLS206_PERSON.person_name).like("%E-DISTRIBUZIONE%"),
    )

    q_enel = (
        db.query(
            TLS201_APPLN.docdb_family_id,
            TLS201_APPLN.appln_id,
            TLS201_APPLN.appln_auth,
            TLS201_APPLN.appln_filing_year,
            TLS201_APPLN.earliest_filing_year,
            TLS201_APPLN.ipr_type,
            TLS201_APPLN.granted,
            TLS206_PERSON.person_name,
            TLS206_PERSON.psn_name,
            TLS206_PERSON.psn_sector,
            TLS206_PERSON.person_ctry_code,
        )
        .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
        .join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
        .filter(TLS207_PERS_APPLN.applt_seq_nr > 0, sql_enel_filter)
    )

    df_enel = patstat.df(q_enel).drop_duplicates()

    # Python refinement to catch variants like 'ENEL, SPA' or 'ENEL-...'
    strict_re = re.compile(r"(?<![A-Z0-9])ENEL(?![A-Z0-9])|E-DISTRIBUZIONE", re.IGNORECASE)
    df_enel = df_enel[
        df_enel["psn_name"].fillna("").str.contains(strict_re)
        | df_enel["person_name"].fillna("").str.contains(strict_re)
    ].copy()

    # Final cleanup of residual 'NOLSKIJ ENEL E' and deduplicated counts
    df_enel_final = df_enel[
        df_enel["psn_name"].fillna("").str.upper() != "NOLSKIJ ENEL E"
    ].copy()

    print(f"Unique Enel DOCDB families (PATSTAT PROD): {df_enel_final['docdb_family_id'].nunique():,}")
    print(f"Unique Enel applications (PATSTAT PROD): {df_enel_final['appln_id'].nunique():,}")

    # Fetch CPC classifications for Enel applications in batches
    enel_applns = df_enel_final["appln_id"].dropna().astype(int).unique().tolist()
    chunks = []
    for i in range(0, len(enel_applns), BATCH_SIZE):
        batch = enel_applns[i : i + BATCH_SIZE]
        q_cpc = (
            db.query(
                TLS201_APPLN.docdb_family_id,
                TLS201_APPLN.appln_id,
                TLS224_APPLN_CPC.cpc_class_symbol,
            )
            .join(TLS224_APPLN_CPC, TLS224_APPLN_CPC.appln_id == TLS201_APPLN.appln_id)
            .filter(TLS201_APPLN.appln_id.in_(batch))
        )
        chunks.append(patstat.df(q_cpc))

    df_cpc_raw = (
        pd.concat(chunks, ignore_index=True)
        if chunks
        else pd.DataFrame(columns=["docdb_family_id", "appln_id", "cpc_class_symbol"])
    )
    df_cpc_raw["cpc_code"] = df_cpc_raw["cpc_class_symbol"].astype(str).str.strip()

    # Aggregate unique DOCDB families and applications per CPC symbol
    df_enel_cpc = (
        df_cpc_raw.groupby("cpc_code", as_index=False)
        .agg(families=("docdb_family_id", "nunique"), applns=("appln_id", "nunique"))
        .sort_values(["families", "applns"], ascending=False)
        .reset_index(drop=True)
    )

    print(f"Unique CPC codes for Enel: {len(df_enel_cpc):,}")
    print(f"Unique Enel families with CPC: {df_cpc_raw['docdb_family_id'].nunique():,}")

    # Extract the 4-character CPC class (e.g., H02J, H02M, G01R, H01M)
    df_cpc_raw["cpc_class"] = df_cpc_raw["cpc_code"].str[:4]
    df_target = (
        df_cpc_raw[df_cpc_raw["cpc_class"].isin(TARGET_CLASSES)]
        .groupby("cpc_class", as_index=False)
        .agg(families=("docdb_family_id", "nunique"), applns=("appln_id", "nunique"))
    )

    # Ensure all 4 classes appear in table order (even if 0)
    df_table = (
        pd.DataFrame({"cpc_class": TARGET_CLASSES})
        .merge(df_target, on="cpc_class", how="left")
        .fillna(0)
    )
    df_table["families"] = df_table["families"].astype(int)
    df_table["applns"] = df_table["applns"].astype(int)
    df_table.to_csv(TABLE_DIR / "step6_enel_classes.csv", index=False)
    for row in df_table.itertuples(index=False):
        print(f"{row.cpc_class}: {row.families:,} unique families ({row.applns:,} applications)")

    enel_slide2 = (
        df_enel_cpc[norm_cpc(df_enel_cpc["cpc_code"]).isin(SLIDE2_SUBFIELDS)]
        .sort_values("families", ascending=False)
        .reset_index(drop=True)
    )
    enel_slide2.to_csv(TABLE_DIR / "step6_enel_subfields.csv", index=False)
    for row in enel_slide2.itertuples(index=False):
        print(f"{row.cpc_code}: {int(row.families):,} unique families")

    # ENEL comparison with the quadrant's firms
    q_cfg, p_cfg, f_cfg = CFG["quadrant"], CFG["present_score"], CFG["future_score"]
    years_window = (p_cfg["window"][0], f_cfg["newest_years"][1])
    min_newest = f_cfg["min_newest_families"]
    min_past = CFG["competition"]["min_families"]

    # Step 5's output of this run; without it, the submitted results
    quad_file = ROOT / q_cfg["output_csv"]
    if not quad_file.exists():
        quad_file = ROOT / "results/quadrant.csv"
    print(f"Quadrant read from {quad_file.relative_to(ROOT)}")
    quad = pd.read_csv(quad_file)
    missing = [f for f in ("step4_family_firms", "step4_families", "step4_groups")
               if not (TABLE_DIR / f"{f}.csv").exists()]
    if missing:
        raise FileNotFoundError(f"Run Step 4 on TIP first, it builds outputs/tables/{', '.join(missing)} (.csv)")
    ff = pd.read_csv(TABLE_DIR / "step4_family_firms.csv")
    s4_fam = pd.read_csv(TABLE_DIR / "step4_families.csv")
    s4_grp = pd.read_csv(TABLE_DIR / "step4_groups.csv")

    year_col_enel = next(
        (c for c in ["appln_filing_year", "earliest_filing_year", "priority_year", "filing_year"] if c in df_enel_final.columns),
        None,
    )
    if year_col_enel is None:
        raise KeyError("No filing/priority year column found in df_enel_final")

    df_enel_2010 = df_enel_final[pd.to_numeric(df_enel_final[year_col_enel], errors="coerce") >= CUTOFF_YEAR]

    if "appln_id" in df_cpc_raw.columns and "appln_id" in df_enel_2010.columns:
        valid_applns = set(df_enel_2010["appln_id"].dropna().astype(int).unique())
        cpc_enel_2010 = df_cpc_raw[df_cpc_raw["appln_id"].isin(valid_applns)]
    elif "docdb_family_id" in df_cpc_raw.columns and "docdb_family_id" in df_enel_2010.columns:
        valid_fids = set(df_enel_2010["docdb_family_id"].dropna().astype(int).unique())
        cpc_enel_2010 = df_cpc_raw[df_cpc_raw["docdb_family_id"].isin(valid_fids)]
    else:
        cpc_enel_2010 = df_cpc_raw

    enel_groups_2010 = set(to_main_group_series(cpc_enel_2010["cpc_code"]).unique())
    enel_groups_all = set(to_main_group_series(df_enel_cpc["cpc_code"]).unique())

    in_quad_window_fids = set(
        s4_fam[pd.to_numeric(s4_fam["priority_year"], errors="coerce").between(*years_window)]["docdb_family_id"]
        .dropna()
        .astype(int)
    )
    enel_fids_2010 = (
        set(df_enel_2010["docdb_family_id"].dropna().astype(int))
        if "docdb_family_id" in df_enel_2010.columns
        else set()
    )
    enel_quad_fids_2010 = sorted(enel_fids_2010 & in_quad_window_fids)
    enel_quad_groups_2010 = set(
        to_main_group_series(s4_grp[s4_grp["docdb_family_id"].isin(enel_quad_fids_2010)]["group"]).unique()
    )

    # Peer comparison for all firms of the quadrant, by their exact harmonised name (the same families as Step 5)
    rows = []
    for q_row in quad.itertuples(index=False):
        label = q_row.firm
        f_ids_win = sorted(set(ff.loc[ff["firm"] == label, "docdb_family_id"].astype(int)) & in_quad_window_fids)
        f_sub = s4_fam[s4_fam["docdb_family_id"].isin(f_ids_win)]
        g_sub = s4_grp[s4_grp["docdb_family_id"].isin(f_ids_win)]
        cand_groups = set(to_main_group_series(g_sub["group"]).unique())

        shared_tot_2010 = sorted(enel_groups_2010 & cand_groups)
        shared_quad_2010 = sorted(enel_quad_groups_2010 & cand_groups)

        newest_f, past_f = int(q_row.newest_families), int(q_row.past_families)
        few_pat = bool((1 <= newest_f < min_newest) or (past_f < min_past))

        advice_detail = q_row.advice if isinstance(q_row.advice, str) and q_row.advice.strip() else "-"
        if few_pat:
            advice_detail = f"{advice_detail} (rests on few patents)" if advice_detail != "-" else "rests on few patents"

        rows.append({
            "firm": label,
            "quadrant": q_row.quadrant,
            "advice_detail": advice_detail,
            "quad_families": int(q_row.families),
            "step4_fam_win": len(f_ids_win),
            "n_groups_win": len(cand_groups),
            # table 6.2: shared with any Enel patent, whatever its year, and added by the firm
            "shared_enel_all_years": len(enel_groups_all & cand_groups),
            "added_to_enel_all_years": len(cand_groups - enel_groups_all),
            "shared_enel_tot_2010": len(shared_tot_2010),
            "cov_enel_tot_pct": round(100 * len(shared_tot_2010) / max(len(cand_groups), 1), 1),
            "shared_enel_quad_2010": len(shared_quad_2010),
            "cov_enel_quad_pct": round(100 * len(shared_quad_2010) / max(len(cand_groups), 1), 1),
            "shared_quad_group_ids": ", ".join(shared_quad_2010) if shared_quad_2010 else "-",
            "avg_priority_year": round(f_sub["priority_year"].mean(), 1) if ("priority_year" in f_sub.columns and len(f_sub)) else None,
        })

    mq_comp_aligned = (
        pd.DataFrame(rows)
        .sort_values(["shared_enel_tot_2010", "shared_enel_quad_2010", "step4_fam_win"], ascending=[False, False, False])
        .reset_index(drop=True)
    )

    mq_comp_aligned.to_csv(TABLE_DIR / "step6_enel_overlap.csv", index=False)

    print(f"Enel applications >= {CUTOFF_YEAR}: {len(df_enel_2010):,}")
    print(f"Enel CPC main groups >= {CUTOFF_YEAR}: {len(enel_groups_2010):,}")
    print(f"Enel quadrant families >= {CUTOFF_YEAR}: {len(enel_quad_fids_2010):,}")
    print(f"Enel quadrant CPC main groups >= {CUTOFF_YEAR}: {len(enel_quad_groups_2010):,}")

    for _, r in mq_comp_aligned.iterrows():
        print(
            f"{r['firm']} | quad={r['quadrant']} | advice={r['advice_detail']} | "
            f"quad_fam={r['quad_families']} | fam_win={r['step4_fam_win']} | groups_win={r['n_groups_win']} | "
            f"shared_all_years={r['shared_enel_all_years']} | added={r['added_to_enel_all_years']} | "
            f"shared_tot={r['shared_enel_tot_2010']} ({r['cov_enel_tot_pct']}%) | "
            f"shared_quad={r['shared_enel_quad_2010']} ({r['cov_enel_quad_pct']}%) | "
            f"avg_yr={r['avg_priority_year']} | groups={r['shared_quad_group_ids']}"
        )

    # ENEL and the recommended firm: its families and CPC main groups in the quadrant's window (2010-2025)
    f_ids_sg_win = sorted(set(ff.loc[ff["firm"] == PICK, "docdb_family_id"].astype(int)) & in_quad_window_fids)

    sg_grp_slice = s4_grp[s4_grp["docdb_family_id"].isin(f_ids_sg_win)]["group"]
    sg_groups_win = set(to_main_group_series(sg_grp_slice).unique())

    # Enel CPC main groups (full PATSTAT PROD and >= 2010 / Step 4 quadrant subsets)
    enel_cpc_mg = set(to_main_group_series(df_enel_cpc["cpc_code"]).unique())

    missing_in_enel_2010 = sorted(sg_groups_win - enel_groups_2010)
    shared_enel_2010 = sorted(sg_groups_win & enel_groups_2010)
    missing_in_enel_quad = sorted(sg_groups_win - enel_quad_groups_2010)
    shared_enel_quad = sorted(sg_groups_win & enel_quad_groups_2010)
    shared_with_sg_all = sorted(enel_cpc_mg & sg_groups_win)
    sg_only_vs_enel_prod = sorted(sg_groups_win - enel_cpc_mg)

    print(f"Sungrow CPC main groups ({years_window}): {len(sg_groups_win)}")
    print(f"Shared with Enel >= 2010 ({len(shared_enel_2010)}): {', '.join(shared_enel_2010)}")
    print(f"Missing in Enel >= 2010 ({len(missing_in_enel_2010)}): {', '.join(missing_in_enel_2010)}")
    print(f"Shared with Enel step4/quad >= 2010 ({len(shared_enel_quad)}): {', '.join(shared_enel_quad)}")
    print(f"Missing in Enel step4/quad >= 2010 ({len(missing_in_enel_quad)}): {', '.join(missing_in_enel_quad)}")
    print(f"Enel main groups (PATSTAT PROD, all years): {len(enel_cpc_mg)}")
    print(f"Shared with Sungrow (all years, of {len(sg_groups_win)}): {len(shared_with_sg_all)} -> {', '.join(shared_with_sg_all)}")
    print(f"Sungrow-only vs Enel PROD (all years): {len(sg_only_vs_enel_prod)} -> {', '.join(sg_only_vs_enel_prod)}")

    category_of = {g: cat for cat, grp in CATEGORIES.items() for g in grp}
    pd.DataFrame({
        "group": sorted(sg_groups_win),
        "category": [category_of.get(g, "") for g in sorted(sg_groups_win)],
        "in_enel_all_years": [g in enel_cpc_mg for g in sorted(sg_groups_win)],
        "in_enel_since_2010": [g in enel_groups_2010 for g in sorted(sg_groups_win)],
        "in_enel_sector_families": [g in enel_quad_groups_2010 for g in sorted(sg_groups_win)],
    }).to_csv(TABLE_DIR / "step6_firm_groups.csv", index=False)

    print("\n--- Category comparison (all codes) ---")
    for cat, grp in CATEGORIES.items():
        shared_codes = sorted(grp & enel_cpc_mg & sg_groups_win)
        sg_only_codes = sorted((grp & sg_groups_win) - enel_cpc_mg)
        print(f"[{cat}]")
        print(f"  Shared ({len(shared_codes)}): {', '.join(shared_codes) if shared_codes else '-'}")
        print(f"  Sungrow-only ({len(sg_only_codes)}): {', '.join(sg_only_codes) if sg_only_codes else '-'}")


def specialisation(families, family_firms, groups, firms, window, classes=RTA_CLASSES):
    """Revealed Technological Advantage (Patel and Pavitt 1997) of each firm in each CPC class or main group:
    share of the firm's families in the class / share of all the sector's families in it. Above 1 = specialised.
    rank_companies ranks the families in the class against every company of the sector, not only the firms given."""
    year = families.drop_duplicates("docdb_family_id").set_index("docdb_family_id")["priority_year"]
    year = year[pd.to_numeric(year, errors="coerce").between(*window)]
    links = family_firms[family_firms["docdb_family_id"].isin(year.index)].drop_duplicates()
    groups = groups[groups["docdb_family_id"].isin(year.index)]

    rows = []
    for cls in classes:
        names = groups["group"].str[:4] if len(cls) == 4 else groups["group"]
        in_class = set(groups.loc[names == cls, "docdb_family_id"])
        sector_share = len(in_class) / len(year)
        per_company = links[links["docdb_family_id"].isin(in_class)].groupby("firm")["docdb_family_id"].nunique()
        for firm in firms:
            ids = set(links.loc[links["firm"] == firm, "docdb_family_id"])
            hits = ids & in_class
            share = len(hits) / len(ids) if ids else 0.0
            rows.append({
                "cpc": cls,
                "firm": firm,
                "firm_families": len(ids),
                "families_in_class": len(hits),
                "share_of_firm_pct": round(100 * share, 1),
                "share_of_sector_pct": round(100 * sector_share, 2),
                "active_years": int(year.loc[sorted(hits)].nunique()),
                "rta": round(share / sector_share, 2) if sector_share else None,
                "rank_companies": int((per_company > len(hits)).sum()) + 1 if hits else None,
            })
    out = pd.DataFrame(rows)
    out["rank_companies"] = out["rank_companies"].astype("Int64")
    out["order"] = out["cpc"].map({c: i for i, c in enumerate(classes)})
    return (out.sort_values(["order", "rta", "firm"], ascending=[True, False, True])
            .drop(columns="order").reset_index(drop=True))


def run_specialisation():
    """RTA of the quadrant's firms, from Step 4's cache and the same window as the quadrant (2010-2025)."""
    quad_file = ROOT / CFG["quadrant"]["output_csv"]
    if not quad_file.exists():
        quad_file = ROOT / "results/quadrant.csv"
    window = (CFG["present_score"]["window"][0], CFG["future_score"]["newest_years"][1])
    table = specialisation(
        pd.read_csv(TABLE_DIR / "step4_families.csv"),
        pd.read_csv(TABLE_DIR / "step4_family_firms.csv"),
        pd.read_csv(TABLE_DIR / "step4_groups.csv"),
        pd.read_csv(quad_file)["firm"].tolist(),
        window,
    )
    table.to_csv(TABLE_DIR / "step6_specialisation.csv", index=False)
    print(f"\n=== SPECIALISATION (RTA, families {window[0]}-{window[1]}) ===")
    print(table.to_string(index=False))


def main():
    patstat = PatstatClient(env=ENV)
    db = patstat.orm()

    try:
        run_core_signals(patstat, db)
        run_enel_fit_and_comparison(patstat, db)
        run_specialisation()
    finally:
        try:
            db.remove()
        except Exception:
            pass
        try:
            engine = getattr(patstat, "engine", None)
            if engine is not None:
                engine.dispose()
        except Exception:
            pass


if __name__ == "__main__":
    main()
