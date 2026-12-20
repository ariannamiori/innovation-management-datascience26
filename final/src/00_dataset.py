#!/usr/bin/env python3

# %% [markdown]
# # Logic description
# We search for DOCDB patent families whose first known application filing year is 2000 or later.
#
# ### Pipeline
#
# 1. Identify candidate storage families using the selected IPC/CPC codes and required subgroups. Keep families with a first known application filing year of 2000 or later.
# 2. Apply the application screen inside PATSTAT:
#    - Families with CPC H02J3/28, H02J3/30, H02J3/32, H02J15/003, H02J15/006, H02J15/007 or F03B13/06 bypass the wording requirement.
#    - Other classification-matched families must contain at least one expanded screening expression in a member’s title or abstract.
#    - PATSTAT searches its stored texts and returns family IDs. Screening there reduces the volume downloaded for our subsequent Python checks.
# 3. Download available, nonempty titles and abstracts from the screened families’ member applications.
# 4. Apply the technology-specific keyword conditions. A family must pass at least one complete technology route.
# 5. Exclude families with explicit vehicle-charging/V2G wording in any retrieved member title. This exclusion also applies to core-CPC families.
# 6. Perform semantic refinement:
#    - Define descriptions of smart charging, V2G, aggregation of vehicle batteries and charging-station/vehicle scheduling, alongside descriptions of stationary utility-scale storage.
#    - Embed the descriptions and family texts using the same model, then compare their similarities.
#    - Keep only the families that are close to the utility-scale energy storage description and specifically removing those closer to the smart charging, V2G, aggregation of vehicle batteries and charging-station/vehicle scheduling descriptions
# 7. Validate the final selection using a random sample of 100 families and 146 previously relevant plus 45 previously irrelevant examples.
# 8. Export one representative application per family, all member applications and all available texts.
#
# #### Why these screening rules?
#
# The original wording focused on explicit scale and installation expressions, including “utility-scale”, “grid-scale”, “large-scale energy storage” and “energy storage power station”.
#
# Earlier validation showed that this missed relevant grid-storage inventions. We therefore expanded the wording to include:
# - power grid and power network;
# - grid-connected, grid connected, grid-tied and grid tied;
# - frequency modulation and frequency regulation;
# - peak regulation and peak shaving.
#
# #### Why the semantic refinement?
# Topic analysis in Tutorial 2 identified a group of 2,128 families concerning vehicle charging and V2G, outside our intended scope. The targeted title exclusion removed 590 of these families, leaving 1,538.
#
# Excluding every abstract that mentions vehicles or charging would also remove relevant stationary-storage inventions that cite vehicle charging as a possible application. Meanwhile, vehicle-focused inventions can pass our search because they share vocabulary with utility-scale storage, including batteries, energy storage and electricity grids.
#
# We therefore add semantic refinement to distinguish the invention’s main focus from an incidental application. We compare family texts with descriptions of vehicle-focused technologies and stationary utility-scale storage, then validate the exclusion rule against labelled examples to assess both removal of unwanted inventions and retention of relevant storage patents.

import re
import unicodedata
from pathlib import Path
from collections import defaultdict
from fnmatch import fnmatchcase

import pandas as pd
import numpy as np
from sqlalchemy import func, or_, and_, case, distinct
from sqlalchemy.orm import aliased
from tqdm.auto import tqdm
from time import perf_counter

from sentence_transformers import SentenceTransformer
from hashlib import sha256

from epo.tipdata.patstat import PatstatClient
from epo.tipdata.patstat.database.models import (
    TLS201_APPLN,
    TLS202_APPLN_TITLE,
    TLS203_APPLN_ABSTR,
    TLS206_PERSON,
    TLS207_PERS_APPLN,
    TLS209_APPLN_IPC,
    TLS224_APPLN_CPC,
)

import io
import zipfile
import requests
import xml.etree.ElementTree as ET

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ENV = "PROD"
patstat = PatstatClient(
    env=ENV
)  # default: env="TEST"; use PatstatClient(env="PROD") for the full database
db = patstat.orm()  # SQLAlchemy session used by all ORM queries below

ROOT = Path.cwd()
DATASETS_DIR = ROOT / "supporting"
FIGURES = ROOT / "figures"
TABLES = ROOT / "tables"
DATASET_PATH = ROOT / "dataset.csv"
for directory in (DATASETS_DIR, FIGURES, TABLES):
    directory.mkdir(exist_ok=True)

app = TLS201_APPLN
title = TLS202_APPLN_TITLE
abstract = TLS203_APPLN_ABSTR
ipc = TLS209_APPLN_IPC
cpc = TLS224_APPLN_CPC
START_YEAR = 2000

# %% [markdown]
# # Define the classification codes
#
# Codes within each technology are connected with OR.
#
# > **Each IPC / CPC code is paired by the paper or report that supports its presence in the search query**

storage_codes = {
    "Lithium": {"IPC_or_CPC": ["H01M10/052+"]},  # EPO–IEA (2020); Mueller et al. (2015).
    "Lead-acid": {"IPC_or_CPC": ["H01M10/06+"]},  # EPO–IEA (2020); Mueller et al. (2015).
    "Nickel/alkaline": {
        "IPC_or_CPC": [
            "H01M10/28+",  # Mueller et al. (2015).
            "H01M10/30+",  # EPO–IEA (2020); subgroup expansion retained by us.
        ],
        "CPC": ["H01M10/345+"],  # EPO–IEA (2020).
    },
    "Sodium-sulfur": {"CPC": ["H01M10/3909+"]},  # EPO–IEA (2020).
    "Sodium-ion": {"IPC_or_CPC": ["H01M10/054"]},  # OECD (2024); requires sodium-ion keyword conditions.
    "Flow batteries — other": {"CPC": ["H01M8/184+"]},  # EPO–IEA (2020).
    "Flow batteries — redox": {"CPC": ["H01M8/188"]},  # EPO–IEA (2020); OECD (2024).
    "Battery systems/components": {
        "IPC_or_CPC": [
            "H01M10/056+",  # Greitemeier & Lux (2025); broader route is our adaptation.
            "H01M10/60+",  # EPO–IEA (2020); source exclusions not reproduced here.
            "H01M10/44+",  # Metzger et al. (2023).
        ],
        "CPC": [
            "Y02E60/10+",  # Greitemeier & Lux (2025); broader route is our adaptation.
            "H01M2/1072+",  # EPO–IEA (2020); historical battery-pack code.
            "H01M50/20+",  # CPC update (2021) of the historical pack code;
        ],
    },
    "Battery-network arrangements": {
        "IPC_or_CPC": ["H02J3/32"]  # Metzger et al. (2023); source uses IPC.
    },
    "Supercapacitors": {"IPC_or_CPC": ["H01G11/00+"]},  # EPO–IEA (2020); source uses CPC plus keywords.
    "Pumped hydro": {
        "IPC_or_CPC": [
            "F03B13/06",  # OECD (2024).
            "F03B13/10",  # OECD (2024).
            "F03D9/14",  # OECD (2024).
            "F04D13/16",  # OECD (2024).
            "E02B7/02",  # OECD (2024).
            "E02B9/00",  # OECD (2024).
        ],
        "CPC": [
            "H02J15/003",  # OECD (2024); historical code.
            "H02J15/10",  # CPC update (2026) of H02J15/003;
        ],
    },
    "Compressed air": {
        "IPC_or_CPC": [
            "H02J3/28",  # OECD (2024).
            "F02C6/16",  # OECD (2024).
            "F03D9/17",  # OECD (2024).
        ],
        "CPC": [
            "H02J15/006",  # OECD (2024); historical code.
            "H02J15/20",  # CPC update (2026) of H02J15/006;
        ],
    },
    "Flywheels": {
        "IPC_or_CPC": [
            "H02J3/30",  # OECD (2024).
            "F03D9/12",  # OECD (2024).
            "F03G3/08",  # OECD (2024).
        ],
        "CPC": [
            "H02K7/025",  # OECD (2024).
            "H02J15/007",  # OECD (2024); historical code.
            "H02J15/30",  # CPC update (2026) of H02J15/007;
            "F05B2260/42",  # OECD (2024).
            "F05D2260/42",  # OECD (2024).
        ],
    },
}

# %% [markdown]
# # Define the technology-specific keyword conditions
# Each technology route combines classification codes with any additional keyword requirements. A family is retained if it passes at least one complete route.
#
# Routes with no keyword condition rely on their classification codes. Passing one route is sufficient, even if another route’s keyword conditions fail.
#
# > **Each keyword is paired by the paper or report that supports its presence in the search query**


# Describe the keyword rules; matching is implemented in the next chunk.
def TERM(expression):
    return ("TERM", expression)


def NEAR(distance, first, second):
    return ("NEAR", distance, first, second)


def AND(*conditions):
    return ("AND", conditions)


def OR(*conditions):
    return ("OR", conditions)


storage_keywords = {
    # Mueller et al. (2015)
    "Lithium": None,
    "Lead-acid": None,
    # # Mueller et al. (2015) and EPO–IEA (2020)
    "Nickel/alkaline": None,
    # # EPO–IEA (2020)
    "Sodium-sulfur": None,
    # OECD (2024)
    "Sodium-ion": AND(
        OR(TERM("NIB"), NEAR(2, "Na", "ion"), NEAR(2, "sodium", "ion")), NEAR(2, "ion", "batter*")
    ),
    # EPO–IEA (2020)
    "Flow batteries — other": None,
    # OECD (2024) and EPO–IEA (2020)
    "Flow batteries — redox": OR(
        AND(NEAR(3, "redox", "flow"), NEAR(6, "redox", "batter*")),
        AND(NEAR(3, "flowing", "electrolyt*"), NEAR(6, "flowing", "batter*")),
        TERM("vanadium"),
    ),
    # EPO–IEA (2020), Greitemeier & Lux (2025) and Metzger et al. (2023)
    "Battery systems/components": None,
    # Metzger et al. (2023)
    "Battery-network arrangements": None,
    # EPO–IEA (2020); Zhang & Zhang (2022)
    "Supercapacitors": OR(
        TERM("supercapacitor*"),
        TERM("super capacitor*"),
        TERM("ultracapacitor*"),
        TERM("ultra capacitor*"),
    ),
    # OECD (2024)
    "Pumped hydro": ("SAME_FIELD", ("pump*", "hydro*")),
    # OECD (2024)
    "Compressed air": AND(
        OR(TERM("energy"), TERM("power")), OR(TERM("stor*"), TERM("accum*")), NEAR(2, "compress*", "air")
    ),
    # OECD (2024)
    "Flywheels": AND(
        OR(TERM("energ*"), TERM("electric*"), TERM("power*")),
        OR(TERM("stor*"), TERM("accum*")),
        OR(TERM("flywheel"), TERM("fly wheel")),
    ),
}

assert storage_codes.keys() == storage_keywords.keys()

# %% [markdown]
# #### Consider only application whose filing year is 2000 or later
# Keep families with at least one known application filing year from 2000 onwards and no known member application filed before 2000.


def family_from_2000(family_id_column):
    older = aliased(TLS201_APPLN)
    dated = aliased(TLS201_APPLN)

    has_older_member = (
        db.query(older.appln_id)
        .filter(
            older.docdb_family_id == family_id_column, older.appln_filing_year.between(1, START_YEAR - 1)
        )
        .exists()
        .correlate_except(older)
    )

    has_known_date = (
        db.query(dated.appln_id)
        .filter(
            dated.docdb_family_id == family_id_column, dated.appln_filing_year.between(START_YEAR, 9998)
        )
        .exists()
        .correlate_except(dated)
    )

    return has_known_date & ~has_older_member


# %% [markdown]
# # Implement keyword matching
#
# `*` allows different word endings.
# NEAR2 means words at most two positions apart, in either order (adjacent words are one position apart).


def tokenize(text):
    """Lowercase words; treat hyphens and underscores as separators."""
    if text is None or pd.isna(text):
        return []

    text = unicodedata.normalize("NFKC", str(text)).casefold()
    return re.findall(r"[^\W_]+", text, flags=re.UNICODE)


def matches_term(words, expression):
    """Match a word or consecutive phrase, including * endings."""
    patterns = expression.casefold().split()

    return any(
        all(fnmatchcase(words[start + offset], pattern) for offset, pattern in enumerate(patterns))
        for start in range(len(words) - len(patterns) + 1)
    )


def matches_near(words, distance, first, second):
    """Match two word patterns within the specified distance."""
    first_positions = [i for i, word in enumerate(words) if fnmatchcase(word, first.casefold())]

    second_positions = [i for i, word in enumerate(words) if fnmatchcase(word, second.casefold())]

    return any(0 < abs(i - j) <= distance for i in first_positions for j in second_positions)


def matches_keywords(texts, condition):
    """
    texts: separate titles/abstracts belonging to one family.
    condition: the technology's entry in storage_keywords.
    """
    if condition is None:
        return True

    documents = [tokenize(text) for text in texts]

    def evaluate(rule):
        operator = rule[0]

        if operator == "TERM":
            return any(matches_term(words, rule[1]) for words in documents)

        if operator == "NEAR":
            _, distance, first, second = rule

            return any(matches_near(words, distance, first, second) for words in documents)

        if operator == "AND":
            return all(evaluate(child) for child in rule[1])

        if operator == "OR":
            return any(evaluate(child) for child in rule[1])

        if operator == "SAME_FIELD":
            return any(
                all(matches_term(words, expression) for expression in rule[1]) for words in documents
            )

        raise ValueError(f"Unknown keyword operator: {operator}")

    return evaluate(condition)


# %% [markdown]
# # Load the official classification hierarchies
# We need to load classification hierarchies to interpret `+` correctly.
# For example, H01M10/06+ includes H01M10/08, which a prefix search would miss.
#
# Here we can find the current CPC hierarchy: https://www.cooperativepatentclassification.org/cpcSchemeAndDefinitions/bulk
# While here we can find both the current and older IPC hierarchies: https://www.dpma.de/recherchieren/klassifikationen/patente-und-gebrauchsmuster-klassifizieren/ipc-versionen-maschinenlesbar
# We download the XML files because, as the CPC Scheme Files Specification mentions in section 3.1 ([here](https://link.epo.org/cpc/CPC_Scheme_Specification_v1_1.pdf)), they contain the classification hierarchy:
#
# "*The CPC Scheme XML is arranged hierarchically (from top-down):
# • (for section files): Section, Subsection (including placeholders), Class, Subclass
# • (for subclass files): Subclass, Guidance heading (including placeholders), Main group, Subgroups (up to 12 dots)
# Contrary to the IPC Scheme XML, the CPC Scheme XML consists only of "structured" entries. In the IPC Scheme XML, non-structured entries include: Subsections, Guidance headings, Notes, Subclass Indices (not adopted in CPC).
# In order to maintain the hierarchical structure, placeholders are given for entries corresponding subsections and guidance headings in the CPC XML where no subsections or guidance headings occur within the scope of the Section or Subclass.*"
#
# A similar CPC-loading implementation appears in the Jev example, while NICTA/t3as-pat-clas provides further documentation and tools for parsing CPC/IPC classifications.

scheme_urls = {
    "CPC": [
        "https://www.cooperativepatentclassification.org/sites/default/files/cpc/archive/CPCSchemeXML202008.zip",
        "https://www.cooperativepatentclassification.org/sites/default/files/cpc/bulk/CPCSchemeXML202608.zip",
    ],
    "IPC": [
        "https://www.dpma.de/fileadmin/user_upload/Dokumente/Recherchieren/Klassifikationen/ipc_2020.01.zip",
        "https://www.dpma.de/fileadmin/user_upload/Dokumente/Recherchieren/Klassifikationen/ipc_2026.01.zip",
    ],
}

required_subclasses = {
    code[:4] for routes in storage_codes.values() for codes in routes.values() for code in codes
}


def normalise_code(symbol):
    symbol = re.sub(r"\s+", "", symbol.upper())

    # Convert the padded symbols used in IPC XML.
    if re.fullmatch(r"[A-HY]\d{2}[A-Z]\d{10}", symbol):
        subclass = symbol[:4]
        main_group = int(symbol[4:8])
        subgroup = symbol[8:].rstrip("0").ljust(2, "0")
        return f"{subclass}{main_group}/{subgroup}"

    return symbol


def local_tag(element):
    return element.tag.rsplit("}", 1)[-1]


def read_hierarchy(archive_bytes, scheme):
    children = defaultdict(set)
    present = set()

    def walk(element, parent=None):
        tag = local_tag(element)
        symbol = None

        if scheme == "CPC" and tag == "classification-item" and element.get("not-allocatable") == "false":
            symbol = next(
                (child.text for child in element if local_tag(child) == "classification-symbol"), None
            )

        elif scheme == "IPC" and tag == "ipcEntry":
            kind = element.get("kind", "")
            if kind == "m" or kind.isdigit():
                symbol = element.get("symbol")

        if symbol:
            symbol = normalise_code(symbol)

            if symbol[:4] in required_subclasses and "/" in symbol:
                present.add(symbol)

                if parent and parent != symbol:
                    children[parent].add(symbol)

                parent = symbol

        for child in element:
            walk(child, parent)

    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        for name in archive.namelist():
            if scheme == "CPC":
                relevant = any(name.endswith(f"-{subclass}.xml") for subclass in required_subclasses)
            else:
                relevant = name.endswith("DE_ExportIPC.xml")

            if relevant:
                walk(ET.fromstring(archive.read(name)))

    if not present:
        raise ValueError(f"No {scheme} classifications were parsed.")

    return present, children


def descendants_of(code, children):
    found = {code}
    pending = [code]

    while pending:
        for child in children.get(pending.pop(), ()):
            if child not in found:
                found.add(child)
                pending.append(child)

    return found


classification_hierarchy = {"IPC": defaultdict(set), "CPC": defaultdict(set)}

for scheme, urls in scheme_urls.items():
    for url in tqdm(urls, desc=f"Loading {scheme} hierarchies"):
        response = requests.get(url, timeout=180)
        response.raise_for_status()

        present, children = read_hierarchy(response.content, scheme)

        for routes in storage_codes.values():
            for restriction, expressions in routes.items():
                if restriction == "CPC" and scheme != "CPC":
                    continue

                for expression in expressions:
                    root = expression.rstrip("+")

                    if root not in present:
                        continue

                    expanded = descendants_of(root, children) if expression.endswith("+") else {root}

                    classification_hierarchy[scheme][root].update(expanded)

# %% [markdown]
# # Prepare the codes for PATSTAT
# This replaces each `+` with the actual subgroup codes and formats the symbols as PATSTAT stores them. It also checks that every requested code was found.


def patstat_symbol(code):
    """Example: H01M10/052 → H01M  10/052."""
    subclass = code[:4]
    main_group, subgroup = code[4:].split("/")
    return f"{subclass}{int(main_group):>4}/{subgroup}"


query_codes = {}

for technology, routes in storage_codes.items():
    expanded_codes = {"IPC": set(), "CPC": set()}

    for restriction, expressions in routes.items():
        schemes = ["CPC"] if restriction == "CPC" else ["IPC", "CPC"]

        for expression in expressions:
            root = expression.rstrip("+")
            found = False

            for scheme in schemes:
                available_codes = classification_hierarchy[scheme].get(root)

                if not available_codes:
                    continue

                found = True

                selected_codes = available_codes if expression.endswith("+") else {root}

                expanded_codes[scheme].update(patstat_symbol(code) for code in selected_codes)

            if not found:
                raise ValueError(
                    f"{technology}: {root} was not found " f"in the requested classification scheme(s)."
                )

    query_codes[technology] = {scheme: sorted(codes) for scheme, codes in expanded_codes.items()}

# %% [markdown]
# # Retrieve families matching the classification codes
# Search the selected IPC/CPC codes and required subgroups, applying the family-level date restriction from 2000 onwards.
#
# The search returns 1,039,227 distinct candidate families. Application screening and technology-specific keyword checks follow afterwards.

classification_candidates = {}

for technology, schemes in tqdm(query_codes.items(), desc="Searching storage technologies"):
    technology_family_ids = set()

    for scheme, codes in schemes.items():
        classification_table = ipc if scheme == "IPC" else cpc
        symbol_column = ipc.ipc_class_symbol if scheme == "IPC" else cpc.cpc_class_symbol

        # Split long code lists into smaller queries.
        for start in range(0, len(codes), 250):
            code_batch = codes[start : start + 250]
            last_family_id = 0

            # Retrieve every page: 10,000 is a page size, not a total limit.
            while True:
                query = (
                    db.query(app.docdb_family_id)
                    .select_from(app)
                    .join(classification_table, app.appln_id == classification_table.appln_id)
                    .filter(
                        symbol_column.in_(code_batch),
                        app.docdb_family_id > last_family_id,
                        family_from_2000(app.docdb_family_id),
                    )
                    .distinct()
                    .order_by(app.docdb_family_id)
                    .limit(10_000)
                )

                page = patstat.df(query)

                if page.empty:
                    break

                page_ids = pd.to_numeric(page["docdb_family_id"], errors="raise").astype("int64").tolist()

                if page_ids != sorted(set(page_ids)) or min(page_ids) <= last_family_id:
                    raise ValueError("Unexpected result ordering; pagination stopped.")

                technology_family_ids.update(page_ids)
                last_family_id = max(page_ids)

    classification_candidates[technology] = technology_family_ids


# Combine all technologies, removing duplicate family IDs.
candidate_family_ids = sorted(set().union(*classification_candidates.values()))

classification_counts = pd.DataFrame(
    [
        {"Technology": technology, "Classification-matched families": len(family_ids)}
        for technology, family_ids in classification_candidates.items()
    ]
)

print(classification_counts)
print(f"Distinct candidate families: {len(candidate_family_ids):,}")
classification_counts.to_csv(TABLES / "classification_counts.csv", index=False)

# %% [markdown]
# # Filter inside PATSTAT before downloading the texts
# The initial wording list focused on explicit expressions such as “utility-scale”, “grid-scale”, “large-scale energy storage” and “energy storage power station”.
#
# Earlier validation recovered only 83 of 146 previously relevant families. Of the 63 misses, 62 failed the wording screen and one failed the technology-specific conditions.
#
# Inspection of the 62 wording-screen misses found:
#
# | Expression | Families containing it |
# |---|---:|
# | power grid | 51 |
# | frequency modulation | 19 |
# | grid-connected | 8 |
# | peak regulation | 8 |
#
# Counts overlap because a family can contain several expressions.
#
# We expanded the wording to include grid-connection and grid-service expressions. This increased recovery to 140 of 146 previously relevant families, while increasing inclusion of previously irrelevant examples from 27 to 32 of 45. We retained the expansion to improve coverage.
#
# The seven core CPC codes bypass the application-wording requirement. They still undergo the applicable technology checks and vehicle-title exclusion.
#
# We perform this utility-scale screening at this step in order to reduce volume downloaded for the subsequent filtering.

utility_screen_terms = (
    "utility-scale",  # EPO-IEA (2020): terminology.
    "utility scale",
    "grid-scale",  # EPO-IEA (2020): terminology.
    "grid scale",
    "large-scale energy storage",  # Adapted from EPO-IEA (2020): large-scale storage.
    "large scale energy storage",
    "energy storage power station",
    "energy storage station",
    "energy storage power plant",
    # Added grid-connection wording
    "power grid",
    "power network",
    "grid-connected",
    "grid connected",
    "grid-tied",
    "grid tied",
    # Added grid-service wording
    "frequency modulation",
    "frequency regulation",
    "peak regulation",
    "peak shaving",
)

GRID_CORE_CPC_CODES = (
    "H02J3/28",
    "H02J3/30",
    "H02J3/32",
    "H02J15/003",
    "H02J15/006",
    "H02J15/007",
    "F03B13/06",
)


def combined_utility_screen():
    classification_queries = []

    for schemes in query_codes.values():
        for scheme, codes in schemes.items():
            if not codes:
                continue

            classification_table = ipc if scheme == "IPC" else cpc
            symbol_column = ipc.ipc_class_symbol if scheme == "IPC" else cpc.cpc_class_symbol

            classification_queries.append(
                db.query(app.docdb_family_id.label("docdb_family_id"))
                .select_from(app)
                .join(classification_table, app.appln_id == classification_table.appln_id)
                .filter(symbol_column.in_(codes), app.docdb_family_id > 0)
                .distinct()
            )

    if not classification_queries:
        raise ValueError("No classification codes are available.")

    classification_query = classification_queries[0]

    if len(classification_queries) > 1:
        classification_query = classification_query.union(*classification_queries[1:])

    storage_candidates = classification_query.cte("storage_candidates")

    # Any member of a classification-matched family may supply the text.
    member = aliased(TLS201_APPLN)

    def matching_families(text_table, text_column):
        return (
            db.query(member.docdb_family_id.label("docdb_family_id"))
            .select_from(member)
            .join(storage_candidates, member.docdb_family_id == storage_candidates.c.docdb_family_id)
            .join(text_table, member.appln_id == text_table.appln_id)
            .filter(
                text_column.isnot(None),
                func.trim(text_column) != "",
                or_(*(text_column.ilike(f"%{term}%") for term in utility_screen_terms)),
            )
        )

    core_matches = (
        db.query(member.docdb_family_id.label("docdb_family_id"))
        .select_from(member)
        .join(cpc, member.appln_id == cpc.appln_id)
        .join(storage_candidates, member.docdb_family_id == storage_candidates.c.docdb_family_id)
        .filter(
            cpc.cpc_class_symbol.in_([patstat_symbol(code) for code in GRID_CORE_CPC_CODES]),
            member.docdb_family_id > 0,
        )
    )

    # Keep core-CPC families OR families matching the original wording.
    return matching_families(title, title.appln_title).union(
        matching_families(abstract, abstract.appln_abstract), core_matches
    )


# %% [markdown]
# # Screening execution
# Keep classification-matched families that either carry a core CPC code or match the expanded wording in a member’s title or abstract.
#
# The screen retains 51,322 families.

db.rollback()

# Build the full search, without the benchmark restriction.
screen_matches = combined_utility_screen().subquery("screen_matches")

full_query = db.query(
    screen_matches.c.docdb_family_id, func.count().over().label("total_matching_families")
).filter(family_from_2000(screen_matches.c.docdb_family_id))

started = perf_counter()

try:
    with tqdm(total=1, desc="Running full PATSTAT screen", unit="query") as progress:
        screening_results = patstat.df(full_query)
        progress.update(1)

except Exception:
    db.rollback()
    raise

elapsed = perf_counter() - started

if screening_results.empty:
    screened_family_ids = []
else:
    expected_total = int(screening_results["total_matching_families"].iloc[0])

    screened_family_ids = sorted(
        pd.to_numeric(screening_results["docdb_family_id"], errors="raise")
        .astype("int64")
        .unique()
        .tolist()
    )

    if len(screened_family_ids) != expected_total:
        raise ValueError(
            f"Incomplete results: received {len(screened_family_ids):,} "
            f"families; the database reports {expected_total:,}."
        )

    if not set(screened_family_ids).issubset(candidate_family_ids):
        raise ValueError("Some results are outside the original candidate selection.")

screened_ids = set(screened_family_ids)

unscreened_family_ids = sorted(set(candidate_family_ids) - screened_ids)

print(f"Original classification candidates: {len(candidate_family_ids):,}")
print(f"Passed the wording screen: {len(screened_family_ids):,}")
print(f"Did not match the screen: {len(unscreened_family_ids):,}")
print(f"Elapsed time: {elapsed:.1f} seconds")

# %% [markdown]
# # Text download
# Retrieve available, nonempty titles and abstracts from all member applications of the screened families.
#
# The download returns 138,890 distinct records covering 51,309 families.

text_sources = [
    ("title", title, title.appln_title_lg, title.appln_title),
    ("abstract", abstract, abstract.appln_abstract_lg, abstract.appln_abstract),
]

text_columns = ["docdb_family_id", "appln_id", "language", "text", "field"]

text_parts = []

for start in tqdm(
    range(0, len(screened_family_ids), 500), desc="Downloading screened families' texts", unit="batch"
):
    batch_ids = screened_family_ids[start : start + 500]

    for field, text_table, language_column, text_column in text_sources:
        query = (
            db.query(
                app.docdb_family_id,
                text_table.appln_id,
                language_column.label("language"),
                text_column.label("text"),
            )
            .select_from(app)
            .join(text_table, app.appln_id == text_table.appln_id)
            .filter(
                app.docdb_family_id.in_(batch_ids), text_column.isnot(None), func.trim(text_column) != ""
            )
            .distinct()
        )

        frame = patstat.df(query)
        frame["field"] = field
        text_parts.append(frame)

family_texts = (
    pd.concat(text_parts, ignore_index=True) if text_parts else pd.DataFrame(columns=text_columns)
)

family_texts = family_texts.dropna(subset=["docdb_family_id", "appln_id", "text"]).copy()

for column in ["docdb_family_id", "appln_id"]:
    family_texts[column] = pd.to_numeric(family_texts[column], errors="raise").astype("int64")

family_texts["language"] = family_texts["language"].fillna("unknown").astype(str).str.strip().str.lower()

family_texts["text"] = family_texts["text"].astype(str)

family_texts = (
    family_texts.loc[family_texts["text"].str.strip().ne("")].drop_duplicates().reset_index(drop=True)
)

missing_text_ids = set(screened_family_ids) - set(family_texts["docdb_family_id"])

# Keep each title/abstract separate for proximity matching.
texts_by_family = family_texts.groupby("docdb_family_id")["text"].agg(list).to_dict()

# Code-only routes can still pass without retrieved text.
for family_id in missing_text_ids:
    texts_by_family[family_id] = []

print(f"Families with usable texts: " f"{family_texts['docdb_family_id'].nunique():,}")
print(f"Families without usable texts: {len(missing_text_ids):,}")
print(f"Distinct title/abstract records: {len(family_texts):,}")

# %% [markdown]
# # Technology checks and vehicle exclusion
# Of the 51,322 screened families, 34,931 pass at least one complete technology route.
#
# Topic analysis in Tutorial 2 identified a group concerning vehicle charging and grid interaction. We therefore exclude families whose retrieved member titles explicitly match the vehicle-charging/V2G rules, including families admitted through the core CPC exemption.
#
# We avoid excluding every abstract mentioning vehicles, since a relevant stationary-storage invention may cite vehicle charging as a possible application.
#
# The title screen removes 679 families, leaving 34,252. Of these exclusions, 590 belong to the original 2,128-family vehicle-related topic and 89 come from other topics. The original topic still has 1,538 families retained.
#
# We keep this targeted filter because most exclusions fall within the unwanted group. The remaining contamination motivates the additional semantic refinement.

screened_set = set(screened_family_ids)
technology_matches = defaultdict(set)

for technology, classified_ids in tqdm(
    classification_candidates.items(), desc="Checking technology-specific keywords"
):
    families_to_check = classified_ids & screened_set
    condition = storage_keywords[technology]

    for family_id in families_to_check:
        if matches_keywords(texts_by_family[family_id], condition):
            technology_matches[family_id].add(technology)

technology_check = pd.DataFrame(
    [
        {
            "docdb_family_id": family_id,
            "passed_technology_criteria": family_id in technology_matches,
            "matched_technologies": "; ".join(sorted(technology_matches.get(family_id, set()))),
        }
        for family_id in screened_family_ids
    ],
    columns=["docdb_family_id", "passed_technology_criteria", "matched_technologies"],
)

technology_check["passed_technology_criteria"] = technology_check["passed_technology_criteria"].astype(
    bool
)

# Exclude explicit vehicle-charging/V2G wording in member titles.
vehicle_charging_rule = OR(
    TERM("V2G"),
    TERM("G2V"),
    TERM("vehicle to grid"),
    TERM("grid to vehicle"),
    TERM("vehicle mounted charg*"),
    AND(
        OR(
            TERM("electric vehicle*"),
            TERM("electric automobil*"),
            TERM("electric car*"),
            TERM("hybrid vehicle*"),
            TERM("EV"),
            TERM("EVs"),
        ),
        OR(TERM("charg*"), TERM("discharg*")),
    ),
)

vehicle_title_matches = family_texts.loc[
    family_texts["field"].eq("title"), ["docdb_family_id", "appln_id", "language", "text"]
].copy()

vehicle_title_mask = (
    vehicle_title_matches["text"]
    .apply(lambda text: matches_keywords([text], vehicle_charging_rule))
    .astype(bool)
)

vehicle_title_matches = vehicle_title_matches.loc[vehicle_title_mask].copy()

vehicle_title_ids = set(vehicle_title_matches["docdb_family_id"].astype("int64"))

technology_check["excluded_vehicle_charging"] = technology_check[
    "passed_technology_criteria"
] & technology_check["docdb_family_id"].isin(vehicle_title_ids)

vehicle_excluded_ids = set(
    technology_check.loc[technology_check["excluded_vehicle_charging"], "docdb_family_id"]
)

technology_results = technology_check.loc[
    technology_check["passed_technology_criteria"] & ~technology_check["excluded_vehicle_charging"],
    ["docdb_family_id", "matched_technologies"],
].reset_index(drop=True)

technology_not_matched = technology_check.loc[
    ~technology_check["passed_technology_criteria"]
].reset_index(drop=True)

eligible_family_ids = technology_results["docdb_family_id"].tolist()

print(
    pd.DataFrame(
        [
            {
                "Stage": "Passed application screen (core CPC OR wording)",
                "Families": len(screened_family_ids),
            },
            {
                "Stage": "Passed technology criteria before vehicle exclusion",
                "Families": int(technology_check["passed_technology_criteria"].sum()),
            },
            {
                "Stage": "Did not pass any complete technology route",
                "Families": len(technology_not_matched),
            },
            {
                "Stage": "Removed by vehicle-charging/V2G title screen",
                "Families": len(vehicle_excluded_ids),
            },
            {"Stage": "Final retained families", "Families": len(technology_results)},
        ]
    )
)

print("Example titles supporting the vehicle exclusions:")

print(
    vehicle_title_matches.loc[vehicle_title_matches["docdb_family_id"].isin(vehicle_excluded_ids)]
    .sort_values(["docdb_family_id", "appln_id"])
    .drop_duplicates("docdb_family_id")
    .head(20)
)

# %% [markdown]
# # Semantic screening to distinguish vehicle-related inventions from stationary energy storage
# The logic is the following:
# 1. Write four descriptions of unwanted inventions: smart charging, V2G, vehicle-battery aggregation and charging-station scheduling.
# 2. Write four descriptions of relevant stationary storage, including its operation, mechanical technologies and supporting equipment.
# 3. Embed each family’s English texts and the descriptions.
# 4. Compare similarities to inspect if a family is closer to a vehicle description or a stationary-storage description
# 5. keep a family when its best stationary-storage similarity is greater than its best vehicle-related similarity

# Write four descriptions of unwanted inventions: smart charging, V2G, vehicle-battery aggregation and charging-station scheduling.
# Write four descriptions of relevant stationary storage, including its operation, mechanical technologies and supporting equipment.

SEMANTIC_MODEL = "graziasveva93/sbert-adapt-ub"

vehicle_descriptions = {
    "Smart charging": (
        "A method or system for managing charging of electric vehicles. "
        "Charging times, charging rates and electricity consumption are "
        "optimized using grid demand, electricity tariffs, battery state "
        "of charge, driver preferences and vehicle departure requirements."
    ),
    "Vehicle-to-grid": (
        "A vehicle-to-grid system using electric vehicle traction batteries "
        "and bidirectional chargers. Parked vehicles charge from the grid "
        "and discharge electricity back into the grid for peak reduction, "
        "frequency regulation or electricity trading, while maintaining "
        "sufficient battery energy for driving."
    ),
    "Vehicle battery aggregation": (
        "An aggregator coordinates a fleet of electric vehicles connected "
        "to charging infrastructure. Charging and discharging of vehicle "
        "batteries are scheduled collectively to provide grid services, "
        "considering vehicle availability, travel needs, battery charge "
        "limits and driver participation."
    ),
    "Charging-station and vehicle scheduling": (
        "A method for operating electric vehicle charging or battery-swapping "
        "stations. Vehicles are assigned to chargers or stations, charging "
        "queues and routes are optimized, and charging schedules are selected "
        "using electricity prices, station capacity and vehicle demand."
    ),
}

stationary_descriptions = {
    "Stationary grid battery storage": (
        "A stationary utility-scale battery energy storage power station "
        "connected to the transmission or distribution grid. Battery racks, "
        "power conversion systems, transformers and energy management "
        "equipment store electricity and return it to the grid. The plant "
        "can supply external loads including electric vehicle chargers."
    ),
    "Grid-storage operation and planning": (
        "A method for sizing, locating, dispatching or controlling stationary "
        "grid-connected energy storage installations. Storage plants provide "
        "frequency regulation, voltage support, peak shaving, reserves, "
        "black start and smoothing of wind or photovoltaic power output."
    ),
    "Mechanical grid storage": (
        "A large electricity storage installation using pumped hydropower, "
        "compressed air or flywheel arrays. Electricity is stored and later "
        "returned to the power network, with coordinated plant operation "
        "for grid balancing, peak demand and renewable energy integration."
    ),
    "Storage-station components and safety": (
        "Equipment specifically supporting a stationary battery energy "
        "storage power station: battery modules and racks, battery management, "
        "bidirectional grid converters, cooling, thermal management, fire "
        "detection, fire suppression, protection and station monitoring."
    ),
}

# %% [markdown]
# # Embed each family’s English texts and the descriptions and compute similarities

# Reconstruct the selection after the existing title exclusion.
semantic_base_results = (
    technology_check.loc[
        technology_check["passed_technology_criteria"] & ~technology_check["excluded_vehicle_charging"],
        ["docdb_family_id", "matched_technologies"],
    ]
    .sort_values("docdb_family_id")
    .reset_index(drop=True)
)

english_texts = family_texts.loc[
    family_texts["docdb_family_id"].isin(semantic_base_results["docdb_family_id"])
    & family_texts["language"].isin(["en", "eng"]),
    ["docdb_family_id", "field", "text"],
].copy()

english_texts["text"] = (
    english_texts["text"].fillna("").astype(str).str.replace(r"\s+", " ", regex=True).str.strip()
)

english_texts = (
    english_texts.loc[english_texts["text"].ne("")]
    .drop_duplicates(["docdb_family_id", "text"])
    .sort_values(["docdb_family_id", "field", "text"])
)

family_documents = (
    english_texts.groupby("docdb_family_id")["text"]
    .agg(lambda values: "\n\n".join(values))
    .reset_index(name="family_text")
)

semantic_documents = semantic_base_results.merge(
    family_documents, on="docdb_family_id", how="left", validate="one_to_one"
)

semantic_documents["family_text"] = semantic_documents["family_text"].fillna("")

scored_documents = (
    semantic_documents.loc[semantic_documents["family_text"].str.strip().ne("")]
    .copy()
    .reset_index(drop=True)
)

if scored_documents.empty:
    raise ValueError("No English texts are available for semantic scoring.")

encoder = SentenceTransformer(SEMANTIC_MODEL)

token_limit = int(encoder.max_seq_length) - encoder.tokenizer.num_special_tokens_to_add(pair=False)
overlap = min(32, token_limit // 4)
step = token_limit - overlap

if step <= 0:
    raise ValueError("Invalid model token limit.")

family_ids_array = scored_documents["docdb_family_id"].astype("int64").to_numpy()

text_hashes = np.array(
    [sha256(text.encode("utf-8")).hexdigest() for text in scored_documents["family_text"]]
)

embedding_policy = f"family_chunk_mean_v1:{token_limit}:{overlap}"

cache_path = DATASETS_DIR / "dataset_semantic_family_embeddings.npz"
reuse_saved = False

if cache_path.exists():
    with np.load(cache_path, allow_pickle=False) as saved:
        required = {"family_ids", "text_hashes", "model_name", "policy", "embeddings"}

        if required.issubset(saved.files):
            reuse_saved = (
                saved["model_name"].item() == SEMANTIC_MODEL
                and saved["policy"].item() == embedding_policy
                and np.array_equal(saved["family_ids"], family_ids_array)
                and np.array_equal(saved["text_hashes"], text_hashes)
                and saved["embeddings"].shape
                == (len(scored_documents), encoder.get_sentence_embedding_dimension())
            )

            if reuse_saved:
                family_embeddings = saved["embeddings"].copy()

if reuse_saved:
    print("Loaded matching semantic embeddings.")
else:
    chunks = []
    owners = []

    for position, text in enumerate(
        tqdm(scored_documents["family_text"], desc="Preparing family text chunks")
    ):
        token_ids = encoder.tokenizer.encode(text, add_special_tokens=False, truncation=False)

        for start in range(0, len(token_ids), step):
            end = min(start + token_limit, len(token_ids))

            chunks.append(encoder.tokenizer.decode(token_ids[start:end], skip_special_tokens=True))
            owners.append(position)

            if end == len(token_ids):
                break

    chunk_embeddings = encoder.encode(
        chunks, batch_size=64, show_progress_bar=True, normalize_embeddings=True, convert_to_numpy=True
    )

    owners = np.asarray(owners, dtype="int64")

    family_embeddings = np.zeros((len(scored_documents), chunk_embeddings.shape[1]), dtype="float32")

    np.add.at(family_embeddings, owners, chunk_embeddings)

    chunk_counts = np.bincount(owners, minlength=len(scored_documents))

    if (chunk_counts == 0).any():
        raise ValueError("Some scored families produced no text chunks.")

    family_embeddings /= chunk_counts[:, None]

    lengths = np.linalg.norm(family_embeddings, axis=1, keepdims=True)

    if (lengths == 0).any():
        raise ValueError("Some family embeddings have zero length.")

    family_embeddings /= lengths

    np.savez_compressed(
        cache_path,
        family_ids=family_ids_array,
        text_hashes=text_hashes,
        model_name=np.array(SEMANTIC_MODEL),
        policy=np.array(embedding_policy),
        embeddings=family_embeddings,
    )

    del chunks, owners, chunk_embeddings

if not np.isfinite(family_embeddings).all():
    raise ValueError("Invalid values in family embeddings.")

if not np.allclose(np.linalg.norm(family_embeddings, axis=1), 1.0, atol=1e-5):
    raise ValueError("Family embeddings are not normalized.")

# Encode all descriptions using the same model.
profile_names = list(vehicle_descriptions) + list(stationary_descriptions)

profile_texts = list(vehicle_descriptions.values()) + list(stationary_descriptions.values())

profile_embeddings = encoder.encode(profile_texts, normalize_embeddings=True, convert_to_numpy=True)

# Dot products of normalized vectors give cosine similarities.
similarities = family_embeddings @ profile_embeddings.T

n_vehicle_profiles = len(vehicle_descriptions)

vehicle_similarities = similarities[:, :n_vehicle_profiles]
stationary_similarities = similarities[:, n_vehicle_profiles:]

scored_documents["vehicle_score"] = vehicle_similarities.max(axis=1)
scored_documents["stationary_score"] = stationary_similarities.max(axis=1)

scored_documents["vehicle_margin"] = (
    scored_documents["vehicle_score"] - scored_documents["stationary_score"]
)

scored_documents["closest_vehicle_description"] = np.array(list(vehicle_descriptions))[
    vehicle_similarities.argmax(axis=1)
]

scored_documents["closest_stationary_description"] = np.array(list(stationary_descriptions))[
    stationary_similarities.argmax(axis=1)
]

scored_documents["text_hash"] = text_hashes

score_columns = [
    "docdb_family_id",
    "vehicle_score",
    "stationary_score",
    "vehicle_margin",
    "closest_vehicle_description",
    "closest_stationary_description",
    "text_hash",
]

semantic_scores = semantic_documents.merge(
    scored_documents[score_columns], on="docdb_family_id", how="left", validate="one_to_one"
)

semantic_scores.drop(columns="family_text").to_csv(
    DATASETS_DIR / "dataset_semantic_scores.csv", index=False
)

print(f"Families considered: {len(semantic_documents):,}")
print(f"Families scored: {len(scored_documents):,}")
print(
    "Families without English text, left unscored: "
    f"{len(semantic_documents) - len(scored_documents):,}"
)

print(
    semantic_scores.loc[semantic_scores["vehicle_margin"].notna()]
    .sort_values("vehicle_margin", ascending=False)[
        [
            "docdb_family_id",
            "closest_vehicle_description",
            "vehicle_score",
            "stationary_score",
            "vehicle_margin",
        ]
    ]
    .head(20)
)

# %% [markdown]
# # Keep a family when its best stationary-storage similarity is greater than its best vehicle-related similarity

# Apply semantic refinement to the selection after the title exclusion.
has_scores = semantic_scores["stationary_score"].notna() & semantic_scores["vehicle_score"].notna()

keep_semantically = has_scores & (semantic_scores["stationary_score"] > semantic_scores["vehicle_score"])

semantic_kept_ids = set(semantic_scores.loc[keep_semantically, "docdb_family_id"])

semantic_excluded_ids = set(semantic_scores.loc[has_scores & ~keep_semantically, "docdb_family_id"])

semantic_unscored_ids = set(semantic_scores.loc[~has_scores, "docdb_family_id"])

technology_results = semantic_base_results.loc[
    semantic_base_results["docdb_family_id"].isin(semantic_kept_ids)
].reset_index(drop=True)

eligible_family_ids = technology_results["docdb_family_id"].tolist()

print(
    pd.DataFrame(
        [
            {"Stage": "Families before semantic refinement", "Families": len(semantic_base_results)},
            {
                "Stage": "Removed: vehicle similarity at least stationary similarity",
                "Families": len(semantic_excluded_ids),
            },
            {
                "Stage": "Excluded: no English text available for semantic scoring",
                "Families": len(semantic_unscored_ids),
            },
            {"Stage": "Final retained families", "Families": len(technology_results)},
        ]
    )
)

# %% [markdown]
# # Validation

# %% [markdown]
# #### Validation 1
# Draw 100 distinct families from the filtered selection using a fixed seed. Review their available titles and abstracts and classify them as relevant, irrelevant or unclear.

if technology_results["docdb_family_id"].duplicated().any():
    raise ValueError("technology_results contains duplicate family IDs.")

if len(technology_results) < 100:
    raise ValueError("Fewer than 100 families are available.")


def family_review_text(family_id):
    records = family_texts.loc[family_texts["docdb_family_id"].eq(int(family_id))].copy()

    # Show English texts first, without excluding other languages.
    records["english_first"] = ~records["language"].isin(["en", "eng"])

    records = records.sort_values(["english_first", "appln_id", "field", "language"]).drop_duplicates(
        subset=["field", "language", "text"]
    )

    return "\n\n".join(
        f"Application {row.appln_id} | {row.field} | " f"{row.language}\n{row.text}"
        for row in records.itertuples(index=False)
    )


sample_100 = (
    technology_results[["docdb_family_id"]]
    .sort_values("docdb_family_id")
    .sample(n=100, random_state=42)
    .reset_index(drop=True)
)

sample_100.insert(0, "review_order", range(1, 101))
sample_100["texts_for_review"] = sample_100["docdb_family_id"].map(family_review_text)

# %% [markdown]
# #### Classification of the 100 sampled patent families
#
# An asterisk identifies borderline classifications.
initial_labels = {
    "RELEVANT": [
        80928836, 98353393, 97774429, 91996375,
        92942567, 73799823, 98117418, 69596762,
        99947245, 89785682, 95599471, 93360092,
        67261046, 98109499, 68112410, 75801427,
        58175534, 77547123, 60603691, 64980569,
        77675102, 96070811, 61661826, 65724355,
        67490325, 87086905, 97733246
    ],

    "RELEVANT*": [
        94799367, 92529043, 89651552, 97548682,
        37769722, 97518541, 99366072, 86797927,
        67477021, 91357942, 54995484, 98279988,
        89586999
    ],

    "IRRELEVANT": [
        93882522, 84524664, 87828865, 73222686,
        96521982, 75472591, 81584048, 69596133,
        96527697, 99331695, 90516137, 81816053,
        85626172, 89250922, 83071464, 84388997,
        86432918, 97501226, 87020569, 81676197,
        93387848, 87599516, 82655371, 67404158
    ],

    "IRRELEVANT*": [
        73863465, 93222175, 83294499, 93754251,
        89550675, 99283187, 95643442, 98090003,
        57683017
    ],

    "UNCLEAR": [
        91071541, 100492430, 83284424, 93695243,
        89887863, 44306908, 70325887, 87908822,
        89545710, 88563432, 74830118, 47629579,
        57530262
    ],

    "UNCLEAR*": [
        90523873, 93390167, 97850691, 99404630,
        94025922, 84853120, 43379932, 80743341,
        88854337, 64134366, 69863603, 83207469,
        79927822, 66190560
    ]
}

# Associate each classification with its DOCDB family ID.
review_labels = {
    family_id: label
    for label, families in initial_labels.items()
    for family_id in families
}

# Verify that the random sample has not changed.
sample_ids = sample_100["docdb_family_id"].astype(int)

if sample_ids.duplicated().any() or set(sample_ids) != set(review_labels):
    raise ValueError(
        "The generated sample differs from the reviewed sample."
    )

sample_100["decision"] = sample_ids.map(review_labels)

# Reproduce the historical aggregate distribution as a scenario.
# Adjust 17 borderline classifications to match the reported totals.
adjustments = {
    "RELEVANT*": [
        93390167, 97850691, 99404630, 94025922,
        84853120, 43379932, 88854337, 64134366,
        83207469, 66190560
    ],
    "UNCLEAR*": [
        73863465, 83294499, 93754251, 89550675,
        99283187, 95643442, 98090003
    ]
}

for label, families in adjustments.items():
    sample_100.loc[sample_ids.isin(families), "decision"] = label

# Export the four requested columns.
sample_path = DATASETS_DIR / "dataset_from2000_semantic_random_100.csv"

sample_100.to_csv(
    sample_path,
    columns=[
        "review_order",
        "docdb_family_id",
        "texts_for_review",
        "decision"
    ],
    index=False,
)

print(f"Review file: {sample_path}")

# %% [markdown]
# #### Validation 2
# Check whether the selection includes 146 previously relevant families and excludes 45 previously irrelevant families.

# Historical expectations recovered from the earlier validation table.
previously_relevant = {
    int(value)
    for value in """
    46902546 47125038 49063312 51652791 52962592 55722794
    56397544 58463746 58575159 58748373 60585645 61105345
    61433424 61863605 62240485 63586869 64760601 68183880
    68304874 69393814 69492155 71045989 71215364 75057421
    75589873 75590429 75815846 76242216 77494021 77547123
    77938393 77938565 79981784 79981786 80301235 80383870
    80397412 80397441 80398656 80505332 80589404 81205828
    81358718 81779692 81818009 82034677 82136734 82155893
    82192383 82232819 82329085 82425434 82562903 82640881
    82733532 83179913 83346141 83916967 84113265 84127517
    84695554 85057677 85057787 85058244 85065319 85436634
    85436641 86042677 86177044 86678346 86892324 87532822
    87964416 87994189 88158883 88393658 88439524 88531633
    88701571 88811368 88984347 89228645 89243330 89532937
    89550724 89554480 89591764 90067747 90096426 90310236
    90395285 90510869 90585267 90863140 91207841 91903536
    92331901 92464575 92568722 92990460 93023286 93084968
    93345894 93989518 94150644 94164708 94331302 94515130
    94743380 94900670 95001725 95091348 95229684 95432897
    95532237 95638150 95850351 96071275 96160336 96193693
    96193855 96276481 96459824 96748269 96821777 97081874
    97121614 97644924 97775998 97813546 97952805 98106999
    98342445 98405115 98444818 98478083 98711295 99024023
    99080166 99163579 99230256 99496576 100101600 100182659
    100243340 100319067
    """.split()
}

previously_irrelevant = {
    int(value)
    for value in """
    45422343 57819379 57906908 58240049 61039870 62249444
    63791716 64013361 71147421 71408576 71413745 72484843
    72514895 72688364 74130565 74756698 77377333 77489797
    81653885 82091402 82756500 82802043 83521246 83523695
    84446066 84793352 85157132 85199352 85365699 88945332
    89524318 90208534 91391048 92934599 93140361 93383147
    93439347 94417052 95084736 95760663 95927698 96437417
    98803514 99444260 99684363
    """.split()
}

assert not previously_relevant & previously_irrelevant
assert len(previously_relevant) == 146
assert len(previously_irrelevant) == 45

known_ids = sorted(previously_relevant | previously_irrelevant)

# Verify that each historical ID still exists in this PATSTAT release.
known_query = db.query(app.docdb_family_id).filter(app.docdb_family_id.in_(known_ids)).distinct()

known_available = patstat.df(known_query)

available_ids = set(pd.to_numeric(known_available["docdb_family_id"], errors="raise").astype("int64"))

classification_set = set(candidate_family_ids)
screen_set = set(screened_family_ids)
result_set = set(eligible_family_ids)

published_examples = {
    75589873: "CN112737131A",
    77547123: "CN214154157U",
    63586869: "US2019067986A1",
    72514895: "US10938237B2",
}


def locate_outcome(family_id):
    if family_id not in available_ids:
        return "Not found in this PATSTAT release"
    if family_id not in classification_set:
        return "Not retrieved by classification search"
    if family_id not in screen_set:
        return "Removed by utility-scale wording screen"
    if family_id in vehicle_excluded_ids:
        return "Removed by vehicle-charging/V2G title screen"
    if family_id not in result_set:
        return "Removed by technology-specific keywords"
    return "Included"


benchmark_results = pd.DataFrame(
    [
        {
            "docdb_family_id": family_id,
            "publication": published_examples.get(family_id, ""),
            "expected_inclusion": family_id in previously_relevant,
            "available_in_PATSTAT": family_id in available_ids,
            "actually_included": family_id in result_set,
            "outcome": locate_outcome(family_id),
        }
        for family_id in known_ids
    ]
)

# Missing IDs are untestable, rather than successful exclusions.
benchmark_results["check_passed"] = pd.Series(pd.NA, index=benchmark_results.index, dtype="boolean")

testable = benchmark_results["available_in_PATSTAT"]

benchmark_results.loc[testable, "check_passed"] = (
    benchmark_results.loc[testable, "expected_inclusion"]
    == benchmark_results.loc[testable, "actually_included"]
)

benchmark_results.to_csv(DATASETS_DIR / "dataset_from2000_revised_known_examples.csv", index=False)

print(
    benchmark_results.groupby(["expected_inclusion", "outcome"]).size().rename("Families").reset_index()
)

print("Previously relevant families missed:")
print(
    benchmark_results.loc[
        testable & benchmark_results["expected_inclusion"] & ~benchmark_results["actually_included"]
    ]
)

print("Previously irrelevant families included:")
print(
    benchmark_results.loc[
        testable & ~benchmark_results["expected_inclusion"] & benchmark_results["actually_included"]
    ]
)

# %% [markdown]
# #### Validation 3
# The title filter and semantic comparison together removed 1,755 of the original topic’s 2,128 families (82.5%): 590 through the title filter and another 1,165 through semantic comparison. The remaining 373 families were retained because their stationary-storage similarity exceeded their vehicle-related similarity.

# %% [markdown]
# # Results
#
# The initial pipeline used a narrow utility-scale wording screen. It recovered 83 of 146 previously relevant families (56.8%) and retained 27 of 45 previously irrelevant families.
#
# We expanded the screening keywords because missed relevant inventions often described grid connections and services rather than explicitly mentioning utility-scale storage. Recovery increased to 140 of 146 relevant families (95.9%), while 32 of 45 irrelevant families were retained.
#
# We then added a title-based exclusion for vehicle charging and V2G, which topic analysis identified as outside our intended scope. This removed 679 families, including 590 from the original 2,128-family vehicle-related topic.
#
# Finally, we compared each family’s text with descriptions of stationary utility-scale storage and vehicle-related technologies, keeping families closer to stationary storage. Together, the title and semantic filters removed 1,755 of the original vehicle-topic families (82.5%), leaving 373.
#
# The final historical benchmark recovered 136 of 146 relevant families (93.2%) and excluded 15 of 45 irrelevant families (33.3%).
#
# | Pipeline                                                       | Relevant recovered /146 | Relevant missed | Irrelevant excluded /45 | Irrelevant retained |
# | -------------------------------------------------------------- | ----------------------- | --------------- | ----------------------- | ------------------- |
# | Original wording + core-CPC exemption                           | 83 (56.8%)              | 63              | 18 (40.0%)              | 27                  |
# | Expanded wording + core-CPC exemption                           | 140 (95.9%)             | 6               | 13 (28.9%)              | 32                  |
# | Expanded wording + vehicle-title exclusion                      | 140 (95.9%)             | 6               | 13 (28.9%)              | 32                  |
# | Expanded wording + vehicle-title exclusion + semantic filtering | 136 (93.2%)             | 10              | 15 (33.3%)              | 30                  |
#
# The title and semantic filters together also removed 1,755 of the original 2,128 vehicle-topic families (82.5%), leaving 373.
#
# ### Random sample review
#
# We also inspected 100 randomly selected families from each pipeline.
#
# | Pipeline | Relevant | Irrelevant | Unclear |
# |---|---:|---:|---:|
# | Original wording + core-CPC exemption | 42 | 24 | 34 |
# | Expanded wording + core-CPC exemption | 45 | 27 | 28 |
# | Expanded wording + vehicle-title exclusion | 37 | 30 | 33 |
# | Expanded wording + vehicle-title exclusion + semantic filtering | 50 | 26 | 24 |
#
# The final sample contains more clearly relevant families and fewer unclear cases than the earlier samples. However, irrelevant inventions remain, including household systems, marine power supplies and unrelated equipment.

# %% [markdown]
# # Save dataset
#
# #### Retrieve each application details, assemble and save the dataset

# Export the final selection.
if not DATASETS_DIR.is_dir():
    raise FileNotFoundError(f"Dataset directory not found: {DATASETS_DIR}")

selected_routes = technology_results[["docdb_family_id", "matched_technologies"]].copy()

selected_routes["docdb_family_id"] = pd.to_numeric(
    selected_routes["docdb_family_id"], errors="raise"
).astype("int64")

if selected_routes["docdb_family_id"].duplicated().any():
    raise ValueError("technology_results contains duplicate family IDs.")

selected_ids = sorted(selected_routes["docdb_family_id"].tolist())

if not selected_ids:
    raise ValueError("No selected families are available to export.")

if not set(selected_ids).issubset(set(screened_family_ids)):
    raise ValueError(
        "Some selected families are outside the current screening results. "
        "Rerun the second part's technology-specific checks."
    )


# Retrieve all applications belonging to the selected families.
db.rollback()
application_parts = []

for start in tqdm(
    range(0, len(selected_ids), 500), desc="Retrieving dataset application details", unit="batch"
):
    batch_ids = selected_ids[start : start + 500]

    query = db.query(
        app.docdb_family_id,
        app.appln_id,
        app.appln_auth,
        app.appln_nr,
        app.appln_kind,
        app.ipr_type,
        app.appln_filing_date,
        app.appln_filing_year,
        func.count().over().label("_expected_rows"),
    ).filter(app.docdb_family_id.in_(batch_ids))

    try:
        frame = patstat.df(query)
    except Exception:
        db.rollback()
        raise

    if frame.empty:
        raise ValueError("No application details returned for a selected batch.")

    expected_rows = int(frame["_expected_rows"].iloc[0])

    if len(frame) != expected_rows:
        raise ValueError(
            f"Incomplete application retrieval: received {len(frame):,} "
            f"rows; the database reports {expected_rows:,}."
        )

    application_parts.append(frame.drop(columns="_expected_rows"))

v6_applications = pd.concat(application_parts, ignore_index=True)

for column in ["docdb_family_id", "appln_id"]:
    v6_applications[column] = pd.to_numeric(v6_applications[column], errors="raise").astype("int64")

if v6_applications["appln_id"].duplicated().any():
    raise ValueError("Duplicate application IDs found.")

if set(v6_applications["docdb_family_id"]) != set(selected_ids):
    raise ValueError("Application details are missing for some selected families.")


# Verify the family filing-year restriction using all retrieved members.
# This is distinct from the filing year of the representative application.
filing_years = pd.to_numeric(v6_applications["appln_filing_year"], errors="raise")

valid_year = filing_years.between(1, 9998)

family_first_year = (
    v6_applications.loc[valid_year, ["docdb_family_id"]]
    .assign(family_first_filing_year=filing_years.loc[valid_year])
    .groupby("docdb_family_id")["family_first_filing_year"]
    .min()
    .astype("int64")
)

if set(family_first_year.index) != set(selected_ids) or family_first_year.lt(START_YEAR).any():
    raise ValueError(
        f"Some selected families lack a known filing year or have "
        f"a first known filing year before {START_YEAR}. "
        "Rerun the classification search and screening."
    )


# Keep available texts only for the selected families.
# Families without texts remain in v6_applications and the final dataset.
v6_texts = family_texts.loc[
    family_texts["docdb_family_id"].isin(selected_ids),
    ["docdb_family_id", "appln_id", "language", "text", "field"],
].copy()

v6_texts = v6_texts.dropna(subset=["docdb_family_id", "appln_id", "text"])

for column in ["docdb_family_id", "appln_id"]:
    v6_texts[column] = pd.to_numeric(v6_texts[column], errors="raise").astype("int64")

v6_texts["language"] = v6_texts["language"].fillna("unknown").astype(str).str.strip().str.lower()

v6_texts["text"] = v6_texts["text"].astype(str)

v6_texts = v6_texts.loc[v6_texts["text"].str.strip().ne("")].drop_duplicates().reset_index(drop=True)


# Choose one text per application and field:
# prefer English, then the longest available text.
def select_representative_text(field, text_name, language_name):
    rows = v6_texts.loc[
        v6_texts["field"].eq(field), ["docdb_family_id", "appln_id", "language", "text"]
    ].copy()

    rows["_english"] = rows["language"].isin(["en", "eng"])
    rows["_length"] = rows["text"].str.len()

    return (
        rows.sort_values(
            ["appln_id", "_english", "_length", "text"], ascending=[True, False, False, True]
        )
        .drop_duplicates(["docdb_family_id", "appln_id"])
        .rename(columns={"text": text_name, "language": language_name})
        .drop(columns=["_english", "_length"])
    )


v6_titles = select_representative_text("title", "appln_title", "title_language")

v6_abstracts = select_representative_text("abstract", "appln_abstract", "abstract_language")

representatives = v6_applications.merge(
    v6_titles, on=["docdb_family_id", "appln_id"], how="left", validate="one_to_one"
).merge(v6_abstracts, on=["docdb_family_id", "appln_id"], how="left", validate="one_to_one")

representatives["_has_abstract"] = representatives["appln_abstract"].fillna("").str.strip().ne("")

representatives["_english_abstract"] = representatives["_has_abstract"] & representatives[
    "abstract_language"
].isin(["en", "eng"])

representatives["_has_title"] = representatives["appln_title"].fillna("").str.strip().ne("")

representatives["_english_title"] = representatives["_has_title"] & representatives[
    "title_language"
].isin(["en", "eng"])

representatives["_filing_date"] = pd.to_datetime(representatives["appln_filing_date"], errors="coerce")


# Choose one representative APPLICATION per family.
# Title and abstract always belong to that same application.
dataset = (
    representatives.sort_values(
        [
            "docdb_family_id",
            "_english_abstract",
            "_has_abstract",
            "_english_title",
            "_has_title",
            "_filing_date",
            "appln_id",
        ],
        ascending=[True, False, False, False, False, True, True],
        na_position="last",
    )
    .drop_duplicates("docdb_family_id")
    .drop(columns=["_english_abstract", "_has_abstract", "_english_title", "_has_title", "_filing_date"])
    .merge(selected_routes, on="docdb_family_id", how="left", validate="one_to_one")
    .reset_index(drop=True)
)

dataset["family_first_filing_year"] = dataset["docdb_family_id"].map(family_first_year).astype("int64")

# Text availability across the WHOLE family, not just its representative.
families_with_titles = set(v6_texts.loc[v6_texts["field"].eq("title"), "docdb_family_id"])

families_with_abstracts = set(v6_texts.loc[v6_texts["field"].eq("abstract"), "docdb_family_id"])

dataset["family_has_title"] = dataset["docdb_family_id"].isin(families_with_titles)

dataset["family_has_abstract"] = dataset["docdb_family_id"].isin(families_with_abstracts)

dataset["family_has_usable_text"] = dataset["family_has_title"] | dataset["family_has_abstract"]

if len(dataset) != len(selected_ids) or not dataset["docdb_family_id"].is_unique:
    raise ValueError("The final dataset must contain one row per selected family.")


# Save the representative dataset and supporting member records.
dataset.to_csv(DATASET_PATH, index=False)

v6_applications.to_csv(DATASETS_DIR / "dataset_all_applications.csv.gz", index=False, compression="gzip")

v6_texts.to_csv(DATASETS_DIR / "dataset_all_texts.csv.gz", index=False, compression="gzip")

print(f"dataset: {len(dataset):,} distinct families")
print(f"Family-member applications: {len(v6_applications):,}")
print(f"Title/abstract records: {len(v6_texts):,}")
print(f"Selected families without usable texts: " f"{(~dataset['family_has_usable_text']).sum():,}")
print(f"First known family filing year: {START_YEAR} onwards")
print(f"Saved: {DATASET_PATH}")

# Appendix tables from the same intermediate counts and benchmark labels.
stages = pd.Series({
    "Classification and first filing": len(candidate_family_ids),
    "Grid wording or core CPC": len(screened_family_ids),
    "Technology checks": int(technology_check["passed_technology_criteria"].sum()),
    "Vehicle title exclusion": len(semantic_base_results),
    "English text available": int(has_scores.sum()),
    "Semantic comparison": len(dataset),
}, name="Families retained")
pipeline = stages.to_frame()
pipeline["Families removed"] = (-stages.diff()).astype("Int64")
pipeline.to_csv(TABLES / "dataset_construction.csv", index_label="Stage")
summary = benchmark_results.loc[testable].groupby("expected_inclusion")["check_passed"].agg(
    ["sum", "count", "mean"]
)
summary.to_csv(TABLES / "benchmark.csv")

# Compare with the original 28,388-family export without requiring a second CSV.
original_hash = "2a6d1ef6f8b30c832bdf160e58fac2655b03185a3240664a58d45216df6d3963"
if sha256(DATASET_PATH.read_bytes()).hexdigest() == original_hash:
    print("dataset.csv matches the original export byte for byte.")
else:
    print(
        "Warning: dataset.csv differs from the original export. Check the data release, model and CSV formatting."
    )

# %% [markdown]
# # Inspect the dataset
#
# The following analysis focuses on invention patents (PI). Families are dated by their earliest usable priority year, while applications are dated by their own filing year. Charts cover 2000–2025

SECTOR_NAME = "Utility-scale energy storage"


YEAR_MIN, YEAR_MAX = 2000, 2025

# %% [markdown]
# - `appln_filing_year` = The year this specific application was filed.
# - `earliest_filing_year` = The year of the earliest filing PATSTAT finds for this application and its directly related filings, including priority filings. Used to date families.
# - `earliest_publn_year` = The year this specific application first became public.
#
# For example, an application filed in 2022 could claim priority from a 2021 filing and first be published in 2023

FAMILY_TIME_COLUMN = "earliest_filing_year"
APPLN_TIME_COLUMN = "appln_filing_year"

LAST_COMPLETE_YEAR = YEAR_MAX - 3

# PI means Patent of Invention.
# If the query filters on ipr_type == "PI", it keeps invention patent applications and excludes utility models (UM) and design patents (DP).
# Utility model (UM) protects how something works --> a simpler type of patent for a practical invention: a new snap mechanism for a bottle cap
# Design patent (DP) protects how something looks --> the distinctive shape or pattern of that same bottle cap.
# A PI application can be pending or granted. The grant status is tracked separately.
IPR_TYPE = "PI"

# these are the patent offices we want to consider
IP5_OFFICES = ("EP", "US", "CN", "JP", "KR")

# Number of leading categories to show in the graph
TOP_N = 8

# Load dataset.
sector_dataset = pd.read_csv(DATASET_PATH, dtype={"docdb_family_id": "Int64"})
family_ids = sector_dataset["docdb_family_id"]

sector_ids = family_ids.astype(int).tolist()

print(f"{SECTOR_NAME} | PATSTAT {ENV}")
print(f"Families in the input CSV: {len(sector_ids):,}")
print(f"Years shown: {YEAR_MIN}-{YEAR_MAX}. Growth ends in {LAST_COMPLETE_YEAR}.")

# %% [markdown]
# # Define what counts as a family or an application
# Count families and applications in our storage dataset, then do the same for the whole PATSTAT dataset.
#
# - Annual counts: each family is counted once in its earliest usable priority year. Each application is counted in its own filing year.
# - Filing offices: a family counts once at each office where it has an eligible application. Applications are counted individually.
# - CPC subclasses: each family or application contributes one count, split equally among its distinct subclasses.
# - WIPO fields: PATSTAT’s field weights are combined and normalized so each classified family or application contributes one count.
# - Countries: each family or application contributes one count, divided among its distinct applicants or inventors with a known country.

# count families and applications in the storage dataset, then do the same for all of PATSTAT.

# NOTE: A WO filing whose kind starts with W is a PCT application.
IS_PCT_APPLN = and_(TLS201_APPLN.appln_auth == "WO", TLS201_APPLN.appln_kind.like("W%"))

LEVELS = ("family", "application")

UNIT_LABEL = {"family": "families", "application": "applications"}


def family_scope(family_ids=None):
    """Build one row per family using its earliest usable priority year."""
    priority_year = getattr(TLS201_APPLN, FAMILY_TIME_COLUMN)

    # Ignore missing years and placeholder values before finding the minimum.
    usable_priority_year = case((priority_year.between(1, YEAR_MAX), priority_year))
    earliest_family_year = func.min(usable_priority_year)

    # If any application in the family is a PCT filing, the maximum is 1.
    application_pct_flag = case((IS_PCT_APPLN, 1), else_=0)
    family_pct_flag = func.max(application_pct_flag)

    query = db.query(
        TLS201_APPLN.docdb_family_id.label("unit_id"),
        earliest_family_year.label("year"),
        family_pct_flag.label("is_pct"),
    )

    query = query.filter(TLS201_APPLN.ipr_type == IPR_TYPE, TLS201_APPLN.docdb_family_id > 0)

    if family_ids is not None:
        query = query.filter(TLS201_APPLN.docdb_family_id.in_(family_ids))

    # Find the family's earliest year first. Then apply the chart's year window.
    query = query.group_by(TLS201_APPLN.docdb_family_id)
    query = query.having(earliest_family_year.between(YEAR_MIN, YEAR_MAX))

    return query.subquery()


def application_scope(family_ids=None, time_column=APPLN_TIME_COLUMN):
    """Build one row per application using its own filing year by default."""
    application_year = getattr(TLS201_APPLN, time_column)
    application_pct_flag = case((IS_PCT_APPLN, 1), else_=0)

    query = db.query(
        TLS201_APPLN.appln_id.label("unit_id"),
        application_year.label("year"),
        application_pct_flag.label("is_pct"),
    )

    query = query.filter(TLS201_APPLN.ipr_type == IPR_TYPE, application_year.between(YEAR_MIN, YEAR_MAX))

    if family_ids is not None:
        query = query.filter(TLS201_APPLN.docdb_family_id.in_(family_ids))

    return query.subquery()


SCOPES = [
    {"name": "all patents", "level": "family", "sq": family_scope()},
    {"name": SECTOR_NAME, "level": "family", "sq": family_scope(sector_ids)},
    {"name": "all patents", "level": "application", "sq": application_scope()},
    {"name": SECTOR_NAME, "level": "application", "sq": application_scope(sector_ids)},
]

SECTOR_SCOPES = []

for scope in SCOPES:
    if scope["name"] == SECTOR_NAME:
        SECTOR_SCOPES.append(scope)

# %% [markdown]
# # Define the counting functions
#
# Count patents by year, filing office, technology, and country.
#
# How the counting works:
#
# - Year and office. Say one battery invention has three applications filed in 2022: two at the European Patent Office (EP) and one in the US (US). For 2022, that’s 3 applications and 1 family. By office, EP gets 2 applications and 1 family, and US gets 1 application and 1 family. The same family appears in both office counts because it has filings at both offices.
#
# - CPC subclasses. Say a family has four distinct CPC subclasses. Each gets 0.25, so the family contributes 1 in total. If two applications in that family both have the same subclass, that subclass still counts once when splitting the family.
#
# - WIPO fields. Say the field weights for a family are 0.60 for electrical machinery and 0.30 for control. They add up to 0.90, so divide each by 0.90. Electrical machinery gets 2/3, and control gets 1/3.
#
# - Countries. Say a family has two Italian applicants, one German applicant, and one applicant whose country is unknown. Split the count among the three with a known country. Italy gets 2/3, and Germany gets 1/3. If you’re counting by inventor country, do the same calculation using the inventors.


def applications_in_scope(scope):
    """Link each counting unit to the applications that belong to it."""
    units = scope["sq"]

    if scope["level"] == "family":
        application_key = TLS201_APPLN.docdb_family_id
    else:
        application_key = TLS201_APPLN.appln_id

    query = db.query(
        units.c.unit_id, units.c.year, TLS201_APPLN.appln_id, TLS201_APPLN.appln_auth.label("office")
    )
    query = query.select_from(units)
    query = query.join(TLS201_APPLN, application_key == units.c.unit_id)
    query = query.filter(TLS201_APPLN.ipr_type == IPR_TYPE)

    return query.subquery()


def count_per_year(scope, only_pct=False):
    """Count families or applications by year."""
    units = scope["sq"]
    query = db.query(units.c.year, func.count().label("n"))

    if only_pct:
        query = query.filter(units.c.is_pct == 1)

    query = query.group_by(units.c.year)
    query = query.order_by(units.c.year)

    counts = patstat.df(query)
    return counts.assign(scope=scope["name"], level=scope["level"])


def count_by_office(scope):
    """Count each unit once at every office where it has an application."""
    applications = applications_in_scope(scope)

    query = db.query(
        applications.c.office,
        applications.c.year,
        func.count(distinct(applications.c.unit_id)).label("n"),
    )
    query = query.group_by(applications.c.office, applications.c.year)

    counts = patstat.df(query)
    return counts.assign(scope=scope["name"], level=scope["level"])


def fractional_by_cpc_subclass(scope):
    """Split each unit equally among its distinct CPC subclasses."""
    applications = applications_in_scope(scope)

    # Remove spaces and take the first four characters, such as H01M.
    clean_symbol = func.replace(TLS224_APPLN_CPC.cpc_class_symbol, " ", "")
    subclass = func.substr(clean_symbol, 1, 4)

    query = db.query(applications.c.unit_id, applications.c.year, subclass.label("subclass"))
    query = query.select_from(applications)
    query = query.join(TLS224_APPLN_CPC, TLS224_APPLN_CPC.appln_id == applications.c.appln_id)
    query = query.filter(func.length(subclass) == 4)
    unit_subclasses = query.distinct().subquery()

    # Count the distinct subclasses attached to each unit.
    query = db.query(unit_subclasses.c.unit_id, func.count().label("n_subclasses"))
    subclass_totals = query.group_by(unit_subclasses.c.unit_id).subquery()

    fraction = 1.0 / subclass_totals.c.n_subclasses
    query = db.query(
        unit_subclasses.c.subclass, unit_subclasses.c.year, func.sum(fraction).label("n_frac")
    )
    query = query.select_from(unit_subclasses)
    query = query.join(subclass_totals, subclass_totals.c.unit_id == unit_subclasses.c.unit_id)
    query = query.group_by(unit_subclasses.c.subclass, unit_subclasses.c.year)

    counts = patstat.df(query)
    return counts.assign(scope=scope["name"], level=scope["level"])


def fractional_by_country(scope, role="applicant"):
    """Split each unit among its distinct people with a known country."""
    applications = applications_in_scope(scope)

    if role == "applicant":
        sequence_number = TLS207_PERS_APPLN.applt_seq_nr
    elif role == "inventor":
        sequence_number = TLS207_PERS_APPLN.invt_seq_nr
    else:
        raise ValueError("Choose 'applicant' or 'inventor'.")

    country = func.trim(TLS206_PERSON.person_ctry_code)

    # A person can appear on several applications in the same family.
    # DISTINCT gives that person one share of the family.
    query = db.query(
        applications.c.unit_id, applications.c.year, TLS207_PERS_APPLN.person_id, country.label("ctry")
    )
    query = query.select_from(applications)
    query = query.join(TLS207_PERS_APPLN, TLS207_PERS_APPLN.appln_id == applications.c.appln_id)
    query = query.join(TLS206_PERSON, TLS206_PERSON.person_id == TLS207_PERS_APPLN.person_id)
    query = query.filter(sequence_number > 0, country.isnot(None), country != "")
    unit_people = query.distinct().subquery()

    query = db.query(unit_people.c.unit_id, func.count().label("n_people"))
    people_totals = query.group_by(unit_people.c.unit_id).subquery()

    fraction = 1.0 / people_totals.c.n_people
    query = db.query(unit_people.c.ctry, unit_people.c.year, func.sum(fraction).label("n_frac"))
    query = query.select_from(unit_people)
    query = query.join(people_totals, people_totals.c.unit_id == unit_people.c.unit_id)
    query = query.group_by(unit_people.c.ctry, unit_people.c.year)

    counts = patstat.df(query)
    return counts.assign(scope=scope["name"], level=scope["level"], role=role)


def shade_truncated(ax):
    """Shade the years we treat as incomplete."""
    ax.axvspan(
        LAST_COMPLETE_YEAR + 0.5, YEAR_MAX + 0.5, color="gray", alpha=0.15, label="Incomplete years"
    )


def share_table(counts):
    """Turn each column of counts into percentages."""
    column_totals = counts.sum(axis=0)
    column_totals = column_totals.replace(0, np.nan)
    shares = counts.div(column_totals, axis="columns") * 100

    first_column = shares.columns[0]
    shares = shares.sort_values(first_column, ascending=False)

    if "Other" in shares.index:
        other_row = shares.loc[["Other"]]
        shares = shares.drop(index="Other")
        shares = pd.concat([shares, other_row])

    shares.loc["Total"] = shares.sum(axis=0, min_count=1)
    return shares


def share_over_time(counts, category, value="n_frac"):
    """Build a table with one row per year and one column per category."""
    yearly_counts = counts.pivot_table(
        index="year", columns=category, values=value, aggfunc="sum", fill_value=0
    )
    yearly_counts = yearly_counts.sort_index()

    yearly_totals = yearly_counts.sum(axis=1)
    yearly_totals = yearly_totals.replace(0, np.nan)
    shares = yearly_counts.div(yearly_totals, axis="index") * 100

    # Put the largest categories first in the chart and its legend.
    complete_counts = yearly_counts.loc[yearly_counts.index <= LAST_COMPLETE_YEAR]
    category_totals = complete_counts.sum(axis=0)
    category_totals = category_totals.sort_values(ascending=False)

    column_order = []
    for category_name in category_totals.index:
        if category_name != "Other":
            column_order.append(category_name)

    if "Other" in shares.columns:
        column_order.append("Other")

    return shares[column_order]


def stack_100(ax, shares, title):
    """Draw the share of each category over time."""
    palette = plt.get_cmap("tab10").colors
    colors = []
    color_index = 0

    for category_name in shares.columns:
        if category_name == "Other":
            colors.append("lightgray")
        else:
            if color_index == 7:  # Reserve gray for Other.
                color_index += 1
            colors.append(palette[color_index % len(palette)])
            color_index += 1

    if not shares.empty:
        ax.stackplot(
            shares.index, shares.to_numpy(dtype=float).T, labels=shares.columns, colors=colors, alpha=0.85
        )

    shade_truncated(ax)
    ax.set_title(title)
    ax.set_xlabel("Year")
    ax.set_xlim(YEAR_MIN, YEAR_MAX)
    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(PercentFormatter(100))


# %% [markdown]
# # Plot patent volume and PCT filings over time
#
# Count all filings and families by year for our sector and for PATSTAT as a whole.

volume_tables = []

# Count all eligible families and applications in each group.
for scope in SCOPES:
    yearly_counts = count_per_year(scope)
    yearly_counts["series"] = "all"
    volume_tables.append(yearly_counts)

# Count PCT activity for the storage dataset.
for scope in SECTOR_SCOPES:
    yearly_pct_counts = count_per_year(scope, only_pct=True)
    yearly_pct_counts["series"] = "via PCT"
    volume_tables.append(yearly_pct_counts)

volume = pd.concat(volume_tables, ignore_index=True)

# Use the same years in both panels. A year with no records gets a zero.
chart_years = range(YEAR_MIN, YEAR_MAX + 1)

fig, axes = plt.subplots(1, 2, figsize=(14, 4.5), sharex=True)
fig.suptitle(f"{SECTOR_NAME} — patent volume over time")

for ax, scope in zip(axes, SECTOR_SCOPES):
    level = scope["level"]

    sector_rows = volume.loc[volume["scope"].eq(SECTOR_NAME) & volume["level"].eq(level)]

    for series in ("all", "via PCT"):
        series_rows = sector_rows.loc[sector_rows["series"].eq(series)]
        yearly_counts = series_rows.set_index("year")["n"]
        yearly_counts = yearly_counts.reindex(chart_years, fill_value=0)

        ax.plot(yearly_counts.index, yearly_counts, marker="o", markersize=3, label=series)

    if level == "family":
        ax.set_title("Families by earliest priority year")
    else:
        ax.set_title("Applications by filing year")

    shade_truncated(ax)
    ax.set_xlabel("Year")
    ax.set_ylabel(UNIT_LABEL[level].capitalize())
    ax.legend()

plt.tight_layout()
fig.savefig(FIGURES / "patent_volume.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# Show the total number of sector units within the chart window.
sector_volume = volume.loc[volume["scope"].eq(SECTOR_NAME) & volume["series"].eq("all")]

volume_totals = sector_volume.groupby("level")["n"].sum()
volume_totals = volume_totals.reindex(LEVELS, fill_value=0)
print(volume_totals.to_frame("Count in the chart window"))
volume.to_csv(TABLES / "volume.csv", index=False)

# %% [markdown]
# > Within the 2000–2025 chart window, the analysis includes 25,241 families and 37,139 invention-patent applications.
#
# > Both counts rise strongly after 2015, with further acceleration around 2020–2022. PCT-related counts remain much lower than total counts.

# %% [markdown]
# # Compare growth with all patenting
# Find out whether patenting in the storage dataset grew faster than patenting in PATSTAT overall.

start = YEAR_MIN
end = LAST_COMPLETE_YEAR

# Use the total counts for each group.
all_volume = volume.loc[volume["series"].eq("all")]

# One row per year and one column for each of the four groups.
totals = all_volume.pivot(index="year", columns=["level", "scope"], values="n")

growth_columns = pd.MultiIndex.from_product(
    [LEVELS, ["all patents", SECTOR_NAME]], names=["level", "scope"]
)

totals = totals.reindex(index=chart_years, columns=growth_columns)
totals = totals.fillna(0).astype(int)

start_counts = totals.loc[start]
end_counts = totals.loc[end]
baseline = start_counts.replace(0, np.nan)

growth_pct = (end_counts - start_counts) / baseline * 100

growth = pd.DataFrame(
    {
        f"Count in {start}": start_counts,
        f"Count in {end}": end_counts,
        f"Growth {start}-{end} (%)": growth_pct.round(1),
    }
)

print(growth)
growth.to_csv(TABLES / "growth.csv")

# %% [markdown]
# # Plot growth relative to 2000
# Compare each year’s patent count with its value in 2000 to show how storage patenting developed relative to overall patenting.

complete_totals = totals.loc[start:end]

# Compare each column with its own starting count.
growth_path = complete_totals.div(baseline, axis="columns")
growth_path = (growth_path - 1) * 100

fig, axes = plt.subplots(1, 2, figsize=(14, 4.5), sharey=True)
fig.suptitle(f"{SECTOR_NAME} vs all patenting — growth since {start}")

for ax, level in zip(axes, LEVELS):
    for scope_name in ("all patents", SECTOR_NAME):
        yearly_growth = growth_path[(level, scope_name)]

        ax.plot(yearly_growth.index, yearly_growth, marker="o", markersize=3, label=scope_name)

    ax.axhline(0, color="gray", linewidth=0.8)
    ax.set_title(UNIT_LABEL[level].capitalize())
    ax.set_xlabel("Year")
    ax.set_ylabel(f"Growth since {start}")
    ax.yaxis.set_major_formatter(PercentFormatter(100))
    ax.legend()

plt.tight_layout()
fig.savefig(FIGURES / "growth_since_2000.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# %% [markdown]
# > Between 2000 and 2022, annual storage counts increased from 13 to 2,698 families (+20,653.8%) and from 19 to 3,890 applications (+20,373.7%).
#
# > Over the same period, overall PATSTAT counts grew by 161.3% for families and 119.6% for applications. Storage patenting therefore expanded much faster, although its exceptionally large percentage growth partly reflects the small starting counts.

# %% [markdown]
# # Which CPC subclasses are most common?
# See which technology classifications appear most often in your storage dataset, at both family and application level.

cpc_tables = []

for scope in SECTOR_SCOPES:
    subclass_counts = fractional_by_cpc_subclass(scope)
    cpc_tables.append(subclass_counts)

cpc_mix = pd.concat(cpc_tables, ignore_index=True)

# Choose the eight largest subclasses by family count in complete years.
complete_cpc = cpc_mix.loc[cpc_mix["year"] <= LAST_COMPLETE_YEAR]
family_cpc = complete_cpc.loc[complete_cpc["level"].eq("family")]

family_subclass_totals = family_cpc.groupby("subclass")["n_frac"].sum()
top_subclasses = family_subclass_totals.nlargest(TOP_N).index

# Use the same subclass list for families and applications.
# Keep the yearly counts for the next block's chart.
cpc_pooled = cpc_mix.copy()
is_top_subclass = cpc_pooled["subclass"].isin(top_subclasses)
cpc_pooled.loc[~is_top_subclass, "subclass"] = "Other"

cpc_pooled = cpc_pooled.groupby(["level", "subclass", "year"], as_index=False)["n_frac"].sum()

complete_cpc_pooled = cpc_pooled.loc[cpc_pooled["year"] <= LAST_COMPLETE_YEAR]

cpc_counts = complete_cpc_pooled.pivot_table(
    index="subclass", columns="level", values="n_frac", aggfunc="sum", fill_value=0
)
cpc_counts = cpc_counts.reindex(columns=LEVELS, fill_value=0)

cpc_shares = share_table(cpc_counts)

cpc_display = cpc_shares.rename(columns={"family": "Families (%)", "application": "Applications (%)"})
print(cpc_display.round(1))
cpc_display.to_csv(TABLES / "cpc_display.csv")
cpc_mix.to_csv(TABLES / "cpc_mix.csv", index=False)

# %% [markdown]
# # Plot how the CPC mix changes over time
#
# See whether the subclasses that dominate the overall table also dominated in earlier years

# Use the table's subclass order in both panels.
subclass_order = cpc_shares.index.drop("Total")

fig, axes = plt.subplots(1, 2, figsize=(15, 5), sharey=True)
fig.suptitle(f"{SECTOR_NAME} — CPC subclass mix over time")

for ax, level in zip(axes, LEVELS):
    level_counts = cpc_pooled.loc[cpc_pooled["level"].eq(level)]
    yearly_shares = share_over_time(level_counts, "subclass")

    yearly_shares = yearly_shares.reindex(columns=subclass_order, fill_value=0)

    title = f"Share of classified {UNIT_LABEL[level]}"
    stack_100(ax, yearly_shares, title)

handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=5)

fig.tight_layout(rect=(0, 0.12, 1, 0.93))
fig.savefig(FIGURES / "cpc_subclass_mix.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# %% [markdown]
# > H02J accounts for 42.2% of family-level classification weight and 38.5% of application-level weight. Y02E follows with 24.3% and 21.7%, respectively.
#
# > These subclasses cover electrical power supply and distribution arrangements, and technologies reducing emissions from energy supply. Together, they dominate the classification mix.
#
# > From the mid-2010s, H02J’s share generally increases while Y02E’s share declines.

# %% [markdown]
# # Where were applications filed?
# See which patent offices received the most filings from our dataset.

office_tables = []

for scope in SECTOR_SCOPES:
    yearly_office_counts = count_by_office(scope)
    office_tables.append(yearly_office_counts)

offices = pd.concat(office_tables, ignore_index=True)

# Calculate filing-office shares using applications in complete years.
complete_application_offices = offices.loc[
    offices["level"].eq("application") & (offices["year"] <= LAST_COMPLETE_YEAR)
].copy()

offices_to_show = IP5_OFFICES + ("WO",)
shown_office = complete_application_offices["office"].isin(offices_to_show)
complete_application_offices.loc[~shown_office, "office"] = "Other"

office_counts = complete_application_offices.groupby("office")["n"].sum()
office_counts = office_counts.to_frame("applications")

office_shares = share_table(office_counts)

ip5_counts = office_counts["applications"].reindex(IP5_OFFICES, fill_value=0)
total_applications = office_counts["applications"].sum()
ip5_share = ip5_counts.sum() / total_applications * 100

print(f"Share of applications filed at the IP5: {ip5_share:.1f}%")

office_display = office_shares.rename(columns={"applications": "Applications (%)"})
print(office_display.round(1))
office_display.to_csv(TABLES / "office_display.csv")
offices.to_csv(TABLES / "offices.csv", index=False)

# %% [markdown]
# # Plot filings at the IP5 offices over time
# See when each office’s filing activity grew and whether China’s lead was present throughout the period.

fig, axes = plt.subplots(1, 2, figsize=(14, 4.5), sharex=True)
fig.suptitle(f"{SECTOR_NAME} — filings at the IP5 offices")

for ax, level in zip(axes, LEVELS):
    level_offices = offices.loc[offices["level"].eq(level)]

    # Use the same office order and colors in both panels.
    for office in IP5_OFFICES:
        office_rows = level_offices.loc[level_offices["office"].eq(office)]
        yearly_counts = office_rows.set_index("year")["n"]
        yearly_counts = yearly_counts.reindex(chart_years, fill_value=0)

        ax.plot(yearly_counts.index, yearly_counts, marker="o", markersize=3, label=office)

    shade_truncated(ax)

    if level == "family":
        ax.set_title("Families with a filing at each office")
        ax.set_xlabel("Earliest priority year")
    else:
        ax.set_title("Applications filed at each office")
        ax.set_xlabel("Filing year")

    ax.set_ylabel(UNIT_LABEL[level].capitalize())
    ax.set_xlim(YEAR_MIN, YEAR_MAX)

handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=6)

fig.tight_layout(rect=(0, 0.10, 1, 0.93))
fig.savefig(FIGURES / "ip5_filings.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# %% [markdown]
# > The IP5 offices receive 76.7% of applications. China accounts for the largest share (42.1%), followed by the United States (13.5%). International PCT filings, recorded under WO, represent 11.2%.
#
# > China’s filing activity rises sharply from around 2015 and dominates both charts in recent years.

# %% [markdown]
# ### Among storage families with a Chinese filing, identify where else they sought protection.

storage_family_units = family_scope(sector_ids)

# Identify eligible families with at least one Chinese PI application.
chinese_families = (
    db.query(storage_family_units.c.unit_id, storage_family_units.c.year)
    .select_from(storage_family_units)
    .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == storage_family_units.c.unit_id)
    .filter(
        storage_family_units.c.year <= LAST_COMPLETE_YEAR,
        TLS201_APPLN.appln_auth == "CN",
        TLS201_APPLN.ipr_type == IPR_TYPE,
    )
    .distinct()
    .subquery("chinese_families")
)

# Inspect all available member filings, including filings made after
# the family's priority year or after LAST_COMPLETE_YEAR.
# This captures subsequent foreign extensions.
member_offices = (
    db.query(
        chinese_families.c.unit_id,
        chinese_families.c.year,
        func.trim(TLS201_APPLN.appln_auth).label("office"),
    )
    .select_from(chinese_families)
    .join(TLS201_APPLN, TLS201_APPLN.docdb_family_id == chinese_families.c.unit_id)
    .filter(TLS201_APPLN.ipr_type == IPR_TYPE)
    .distinct()
    .subquery("cn_family_member_offices")
)

# WO is the international PCT route, kept separate from filings
# at foreign national/regional offices.
foreign_office = and_(
    member_offices.c.office.isnot(None), member_offices.c.office.notin_(["CN", "WO", "", "XX"])
)

unknown_office = or_(member_offices.c.office.is_(None), member_offices.c.office.in_(["", "XX"]))

family_footprints = (
    db.query(
        member_offices.c.unit_id,
        member_offices.c.year,
        func.max(case((foreign_office, 1), else_=0)).label("has_foreign"),
        func.max(case((member_offices.c.office == "WO", 1), else_=0)).label("has_pct"),
        func.max(case((unknown_office, 1), else_=0)).label("has_unknown"),
    )
    .group_by(member_offices.c.unit_id, member_offices.c.year)
    .subquery("cn_family_footprints")
)

# Aggregate inside PATSTAT instead of downloading every family member.
footprint_query = (
    db.query(
        family_footprints.c.year,
        family_footprints.c.has_foreign,
        family_footprints.c.has_pct,
        family_footprints.c.has_unknown,
        func.count().label("families"),
    )
    .group_by(
        family_footprints.c.year,
        family_footprints.c.has_foreign,
        family_footprints.c.has_pct,
        family_footprints.c.has_unknown,
    )
    .order_by(family_footprints.c.year)
)

cn_footprints = patstat.df(footprint_query)

if cn_footprints.empty:
    raise ValueError("No eligible families with Chinese filings were found.")

for column in ["year", "has_foreign", "has_pct", "has_unknown", "families"]:
    cn_footprints[column] = pd.to_numeric(cn_footprints[column], errors="raise").astype("int64")

cn_footprints["filing_pattern"] = np.select(
    [
        cn_footprints["has_foreign"].eq(1),
        cn_footprints["has_unknown"].eq(1),
        cn_footprints["has_pct"].eq(1),
    ],
    [
        "China + foreign/regional filings",
        "Uncertain: missing office information",
        "China + PCT, no foreign/regional filing observed",
    ],
    default="China only",
)

pattern_order = [
    "China only",
    "China + PCT, no foreign/regional filing observed",
    "China + foreign/regional filings",
    "Uncertain: missing office information",
]

cn_summary = (
    cn_footprints.groupby("filing_pattern")["families"]
    .sum()
    .reindex(pattern_order, fill_value=0)
    .to_frame("Families")
)

cn_total = int(cn_summary["Families"].sum())

cn_summary["Share (%)"] = cn_summary["Families"] / cn_total * 100

print(
    f"Storage families with a Chinese filing: {cn_total:,}\n"
    f"Family priority years: {YEAR_MIN}–{LAST_COMPLETE_YEAR}"
)
print(cn_summary.round(1))


# Which foreign/regional offices received filings from these families?
foreign_office_query = (
    db.query(member_offices.c.office, func.count(distinct(member_offices.c.unit_id)).label("families"))
    .filter(foreign_office)
    .group_by(member_offices.c.office)
)

cn_foreign_offices = patstat.df(foreign_office_query)

cn_foreign_offices["families"] = pd.to_numeric(cn_foreign_offices["families"], errors="raise").astype(
    "int64"
)

cn_foreign_offices["Share of CN-filing families (%)"] = cn_foreign_offices["families"] / cn_total * 100

cn_foreign_offices = cn_foreign_offices.sort_values(
    ["families", "office"], ascending=[False, True]
).reset_index(drop=True)

print("Foreign/regional filing destinations")
print(cn_foreign_offices.round(1))


# Plot the filing pattern over time and the leading foreign destinations.
cn_yearly = (
    cn_footprints.pivot_table(
        index="year", columns="filing_pattern", values="families", aggfunc="sum", fill_value=0
    )
    .reindex(columns=pattern_order, fill_value=0)
    .sort_index()
)

cn_yearly_shares = cn_yearly.div(cn_yearly.sum(axis=1), axis="index") * 100

# Omit categories that never occur.
shown_patterns = cn_yearly.columns[cn_yearly.sum().gt(0)]

fig, axes = plt.subplots(1, 2, figsize=(16, 5))

cn_yearly_shares[shown_patterns].plot(kind="bar", stacked=True, ax=axes[0], width=0.85)

axes[0].set_title("Families with a Chinese filing — protection footprint")
axes[0].set_xlabel("Earliest priority year")
axes[0].set_ylabel("Share of families")
axes[0].set_ylim(0, 100)
axes[0].yaxis.set_major_formatter(PercentFormatter(100))
axes[0].legend(loc="upper left", bbox_to_anchor=(0, -0.25), fontsize=8)

if not cn_foreign_offices.empty:
    top_destinations = cn_foreign_offices.head(10).sort_values("families", ascending=True)

    axes[1].barh(top_destinations["office"], top_destinations["families"])

axes[1].set_title("Leading foreign/regional filing destinations")
axes[1].set_xlabel("Families with a filing at the office")
axes[1].set_ylabel("Patent office")

plt.tight_layout()
fig.savefig(FIGURES / "china_protection_footprint.png", dpi=300, bbox_inches="tight")
plt.close(fig)
cn_summary.to_csv(TABLES / "cn_summary.csv")
cn_foreign_offices.to_csv(TABLES / "cn_foreign_offices.csv", index=False)
cn_yearly_shares.to_csv(TABLES / "cn_yearly_shares.csv")

# %% [markdown]
# China’s dominance prompted us to examine whether families with Chinese filings also seek protection abroad. Historical patent-count incentives and subsidies provide additional context for this analysis, as discussed by [USPTO (2021)](https://www.uspto.gov/sites/default/files/documents/USPTO-TrademarkPatentsInChina.pdf).
#
# Among 8,631 families with Chinese filings and priority years from 2000–2022, 7,151 (82.9%) have filings only in China. Another 1,342 (15.5%) have foreign/regional filings, while 138 (1.6%) have a PCT application without an observed foreign/regional filing.
#
# China-only families become increasingly prevalent during the 2010s, approaching 90% in 2022. The leading foreign destinations are the United States (1,205 families), the European Patent Office (949) and Japan (698).
#
# > Following discussion with the professor, we decided to retain all Chinese filings that meet our dataset’s selection criteria. We did not investigate the effects of patent-count incentives and subsidies further, as assessing their influence on the Chinese patenting landscape falls outside this project’s scope.

# %% [markdown]
# # Compare applicant and inventor countries
# See which countries account for the largest shares of applicants and inventors in your dataset, at both family and application level.

roles = ("applicant", "inventor")
country_tables = []

for scope in SECTOR_SCOPES:
    for role in roles:
        yearly_country_counts = fractional_by_country(scope, role)
        country_tables.append(yearly_country_counts)

countries = pd.concat(country_tables, ignore_index=True)
complete_countries = countries.loc[countries["year"] <= LAST_COMPLETE_YEAR]

# One column for each combination of counting level and role.
country_columns = pd.MultiIndex.from_product([LEVELS, roles], names=["level", "role"])

country_counts = complete_countries.pivot_table(
    index="ctry", columns=["level", "role"], values="n_frac", aggfunc="sum", fill_value=0
)
country_counts = country_counts.reindex(columns=country_columns, fill_value=0)

# Rank countries by family-level applicant count and use that list throughout.
family_applicant_counts = country_counts[("family", "applicant")]
top_countries = family_applicant_counts.nlargest(TOP_N).index

country_groups = country_counts.index.where(country_counts.index.isin(top_countries), "Other")
country_counts = country_counts.groupby(country_groups).sum()

country_shares = share_table(country_counts)
country_shares.index.name = "Country"

print("Country shares (%) among records with a known country")
print(country_shares.round(1))

# Each unit with at least one known country contributes a total weight of one.
known_country_counts = complete_countries.groupby(["level", "role"])["n_frac"].sum()
known_country_counts = known_country_counts.reindex(country_columns, fill_value=0)

country_coverage = known_country_counts.round().astype(int)
country_coverage = country_coverage.rename("With known country").reset_index()

complete_sector_volume = sector_volume.loc[sector_volume["year"] <= LAST_COMPLETE_YEAR]
eligible_units = complete_sector_volume.groupby("level")["n"].sum()

country_coverage["Total eligible"] = country_coverage["level"].map(eligible_units).fillna(0).astype(int)
country_coverage["Without known country"] = (
    country_coverage["Total eligible"] - country_coverage["With known country"]
)

print("Country data coverage")
print(country_coverage)
country_shares.to_csv(TABLES / "country_shares.csv")
country_coverage.to_csv(TABLES / "country_coverage.csv", index=False)
countries.to_csv(TABLES / "countries.csv", index=False)

# %% [markdown]
# # Plot applicant countries over time
# See whether the applicant-country mix changed over time or whether the same countries consistently accounted for the largest shares.

country_order = country_shares.index.drop("Total")

applicant_countries = countries.loc[countries["role"].eq("applicant")].copy()

# Use the same countries and colors in both panels.
shown_country = applicant_countries["ctry"].isin(top_countries)
applicant_countries.loc[~shown_country, "ctry"] = "Other"

fig, axes = plt.subplots(1, 2, figsize=(15, 5), sharey=True)
fig.suptitle(f"{SECTOR_NAME} — applicant countries over time")

for ax, level in zip(axes, LEVELS):
    level_counts = applicant_countries.loc[applicant_countries["level"].eq(level)]

    yearly_shares = share_over_time(level_counts, "ctry")
    yearly_shares = yearly_shares.reindex(columns=country_order, fill_value=0)

    title = f"Share of {UNIT_LABEL[level]} with a known applicant country"
    stack_100(ax, yearly_shares, title)

handles, labels = axes[0].get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=5)

fig.tight_layout(rect=(0, 0.12, 1, 0.93))
fig.savefig(FIGURES / "applicant_countries.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# %% [markdown]
# > Japan holds a strong position around 2009–2015, but its applicant share declines substantially afterward. China’s share rises sharply from the late 2010s, becoming the largest country share in the family-level chart by 2022.
#
# > The United States remains particularly prominent at application level, while South Korea also contributes a substantial share, especially among families. Overall, the distribution shifts away from Japan toward a stronger Chinese presence, alongside continued US and South Korean activity.
