"""06_recommendation.py -- Step 6: four patent signals of core competence, per firm.

Signals (brief, Step 6 'From core competences to dynamic capabilities'):
  scope         distinct CPC subclasses (and an 'effective number' that accounts for balance)
  size          families per year, families 2023-25, distinct inventors
  experience    years from the firm's first sector family to the end of the window
  ambidexterity share of recent families that contain a CPC pair new to the firm
                (optionally: new to the whole sector)

INPUT: three tables you already have from Steps 2-5 (build them with the same filters:
PI only, DOCDB family as unit, earliest filing year as time, harmonised firm names).

  fam  columns: unit_id, year, applicant   one row per (family, harmonised applicant)
               unit_id = DOCDB family id; year = earliest filing (priority) year
               applicant = output of harmonize_firms.firm_of(psn_name)
  cpc  columns: unit_id, cpc               one row per (family, CPC symbol)
               from tls224_appln_cpc joined to the family; e.g. 'H02J3/32'
  inv  columns: unit_id, inventor_id       one row per (family, inventor)
               from tls207_pers_appln with invt_seq_nr > 0, joined to tls206_person.person_id

Usage:  python src/06_recommendation.py  (from the top folder of the repo, after harmonize_firms.py; firms and years: CONFIG block)
Output: outputs/tables/core_signals.csv, core_signals_top_subclasses.csv
"""

from itertools import combinations
from pathlib import Path
import sys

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

# ---- CONFIG (move to config/sector.yaml) -------------------------------------------------
FIRMS = ["SUNGROW", "PANASONIC", "DELTA ELECTRONICS"]  # use the exact harmonised names
YEAR_MIN, LAST_COMPLETE, YEAR_MAX = 2000, 2022, 2025   # 2000-2025 reproduces Step 2 (Sungrow 201);
                                                        # set YEAR_MIN = 2010 to compare with Step 5's window
RECENT_START = 2023          # 'recent' = 2023-2025 (same as the Step 4 future score)
PAIR_LEVEL = 4               # 4 = CPC subclass (H02J); use 8 or more for finer groups
NEW_TO = "firm"              # 'firm' or 'sector': what counts as a new pair

ROOT = Path(__file__).resolve().parents[1]           # top folder of the repo
HARMONIZE_SRC = ROOT / "src"
DATASET_FILE = ROOT / load_config()["families_csv"]  # data/dataset_V6.csv
TABLE_DIR = ROOT / "outputs/tables"
# -------------------------------------------------------------------------------------------


def subclass(c, n=PAIR_LEVEL):
    return str(c).replace(" ", "")[:n]


def effective_number(counts):
    """1 / sum(share^2): how many equally used subclasses would give the same spread."""
    s = counts / counts.sum()
    return float(1.0 / (s ** 2).sum())


def family_pairs(cpc):
    """set of unordered CPC-subclass pairs per family."""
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
        n_testable = 0  # recent families with at least two subclasses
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
            "left_censored": first <= YEAR_MIN + 4,  # first year inside the 2000-2004 burn-in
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
            rows.append({"firm": f, "rank": rank, "subclass": sub, "families": int(k),
                         "share_of_firm_families": round(k / len(ids), 2)})
    return pd.DataFrame(rows)


def name_variants(fam, keywords=("SUNGROW", "PANASONIC", "DELTA ELECTRONICS")):
    """Families per firm label that contains a keyword. Shows how large the labels are that the harmonisation
    map keeps apart (names outside the map, joint ventures). Do not merge them by hand: the team rule is
    'rules only' (appendix section 5); list the size in the limitations instead."""
    out = {}
    for kw in keywords:
        m = fam[fam["applicant"].astype(str).str.upper().str.contains(kw, na=False)]
        out[kw] = m.groupby("applicant").unit_id.nunique().sort_values(ascending=False)
    return out


def fid_filter(ids):
    """OR-of-chunks filter on docdb_family_id so >1,000 IDs never exceed SQL limits."""
    chunks = [ids[i:i + 1000] for i in range(0, len(ids), 1000)]
    return or_(*(TLS201_APPLN.docdb_family_id.in_(c) for c in chunks))


if __name__ == "__main__":
    # 1. Load your team harmonisation module
    if Path(HARMONIZE_SRC).exists():
        sys.path.insert(0, str(HARMONIZE_SRC))
    from harmonize_firms import firm_of

    # 2. Load the family IDs from dataset_V6.csv
    df_raw = pd.read_csv(DATASET_FILE, low_memory=False)
    merged_fids = sorted(
        pd.to_numeric(df_raw["docdb_family_id"], errors="coerce")
        .dropna()
        .astype(int)
        .unique()
        .tolist()
    )
    print(f"Loaded {len(merged_fids):,} family IDs from dataset_V6.csv")

    # 3. Connect to PATSTAT PROD
    patstat = PatstatClient(env="PROD")
    db = patstat.orm()
    ff = fid_filter(merged_fids)

    # 4. Build fam (unit_id, year, applicant) — PI only, 2000-2025, harmonised names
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
        db.query(
            families.c.unit_id,
            families.c.year,
            TLS206_PERSON.psn_name,
        )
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

    # 5. Build cpc (unit_id, cpc) — all CPC symbols for those families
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

    # 6. Build inv (unit_id, inventor_id) — inventors only
    q_inv = (
        db.query(
            families.c.unit_id,
            TLS206_PERSON.person_id.label("inventor_id"),
        )
        .select_from(families)
        .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == families.c.unit_id)
        .join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == TLS201_APPLN.appln_id)
        .join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
        .filter(TLS207_PERS_APPLN.invt_seq_nr > 0)
        .distinct()
    )
    inv = patstat.df(q_inv)

    # 7. Run signals() and save CSV
    out = signals(fam, cpc, inv)
    top = top_subclasses(fam, cpc)
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    top.to_csv(TABLE_DIR / "core_signals_top_subclasses.csv", index=False)
    print("\n=== TOP SUBCLASSES ===\n" + top.to_string(index=False))
    for kw, s in name_variants(fam).items():
        print(f"\n=== Families per label containing '{kw}' ===\n" + s.to_string())
    out_path = TABLE_DIR / "core_signals.csv"
    out.to_csv(out_path, index=False)
    print("\n=== CORE SIGNALS ===")
    print(out.T.to_string())

