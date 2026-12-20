#!/usr/bin/env python3
"""
Step 1 · General description of the sector: size, growth, technology mix, geography
Team 27 · Utility-scale energy storage · client Enel

    1. volume      families per priority year and applications per filing year, also via PCT
    2. growth      2000-2022, against all PATSTAT families and applications
    3. technology  CPC subclass mix, overall and over time
    4. geography   filing offices, where families with a Chinese filing are also protected, applicant and
                   inventor countries

Input   data/dataset_V6.csv (Step 0, config `families_csv`) · PATSTAT (TIP)
Output  outputs/step1/tables/*.csv, outputs/step1/figures/*.png

Patents or secrecy (the last question of Step 1) is argued from the literature and has no code.
Run from the top folder of the repo:  python src/01_description.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import PercentFormatter
from sqlalchemy import and_, case, distinct, func, or_

from epo.tipdata.patstat import PatstatClient
from epo.tipdata.patstat.database.models import (
    TLS201_APPLN,
    TLS206_PERSON,
    TLS207_PERS_APPLN,
    TLS224_APPLN_CPC,
)

from common import load_config

ENV = "PROD"
patstat = PatstatClient(env=ENV)  # use env="TEST" while developing
db = patstat.orm()  # SQLAlchemy session used by all ORM queries below

ROOT = Path(__file__).resolve().parents[1]  # top folder of the repo
FIGURES = ROOT / "outputs/step1/figures"
TABLES = ROOT / "outputs/step1/tables"
DATASET_PATH = ROOT / load_config()["families_csv"]
for directory in (FIGURES, TABLES):
    directory.mkdir(parents=True, exist_ok=True)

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
