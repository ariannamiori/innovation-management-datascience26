"""
Unit tests for the indicators (kickoff: tests/ unit tests for indicators). Run from the top folder of the repo: pytest tests/

Tested now: the name harmonisation (each step on a small hand-made example) and its evaluation metric, Steps 3 and 4.
To add as each step is written:
    Step 2   HHI / CR4 on a hand-computed example; entrant = first patent ever in the year
    Step 3   normalise_citations (1 = cohort mean, small cohorts use the year mean); success on decided filings only
    Step 4   notebook-50 ingredients on hand-made families; target per priority year; aggregations; end-to-end
    Step 5   quadrant labels at the cut-off
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from harmonize_firms import build_map, precision_recall_f1  # noqa: E402


def firms_of(names, **ids):
    df = pd.DataFrame({"psn_name": names, "families": 1, **ids})
    return build_map(df).set_index("psn_name").firm.to_dict()


def test_pairwise_f1_tutorial_example():
    """Tutorial 1, section 2.4: {NOKIA, NOKIA CORP, NOKIA OYJ} + NOKIAN TYRES all merged -> P 0.5, R 1, F1 0.67."""
    r = precision_recall_f1([1, 1, 1, 2], ["N", "N", "N", "N"])
    assert r["precision"] == 0.5 and r["recall"] == 1.0 and round(r["F1"], 2) == 0.67


def test_same_key_and_variant():
    f = firms_of(["LITHIUM ENERGY AND POWER & COMPANY", "LITHIUM ENERGY & POWER & COMPANY",
                  "DOOSAN HEAVY INDUSTRIES & CONSTRUCTION COMPANY", "DOOSAN HEAVY IND. & CONSTRUCTION"])
    assert f["LITHIUM ENERGY AND POWER & COMPANY"] == f["LITHIUM ENERGY & POWER & COMPANY"]          # step 1
    assert f["DOOSAN HEAVY INDUSTRIES & CONSTRUCTION COMPANY"] == f["DOOSAN HEAVY IND. & CONSTRUCTION"]  # step 2


def test_shared_id_needs_name_agreement():
    f = firms_of(["GS YUASA", "GS YUASA INTERNATIONAL", "TOSHIBA CORPORATION", "DENSO CORPORATION"],
                 doc_std_name_id=[1, 1, 2, 2], doc_std_name=["GS YUASA CORP"] * 2 + ["TOSHIBA KK"] * 2)
    assert f["GS YUASA"] == f["GS YUASA INTERNATIONAL"]
    assert f["TOSHIBA CORPORATION"] != f["DENSO CORPORATION"]          # same id, unrelated names: not merged


def test_missing_id_is_not_a_shared_id():
    """The export writes -1 when a name has no HAN / DOCDB id: two such names do not share an id."""
    names = ["GLOBAL ENERGY COMPANY", "GLOBAL ENERGY STORAGE COMPANY"]   # generic words: only step 3 can merge them
    f = firms_of(names, han_id=[-1, -1], han_name=["", ""], doc_std_name_id=[-1, -1], doc_std_name=["", ""])
    assert f[names[0]] != f[names[1]]
    f = firms_of(names, han_id=[7, 7], han_name=["GLOBAL ENERGY CO"] * 2)
    assert f[names[0]] == f[names[1]]


def test_co_owned_family_counts_once_per_firm():
    """A family filed under two names of one firm is one family of that firm (firm_list.csv)."""
    from harmonize_firms import count_families
    links = pd.DataFrame({"docdb_family_id": [1, 1, 2, 3], "priority_year": [2012, 2012, 2021, 2015],
                          "firm": ["STATE GRID", "STATE GRID", "STATE GRID", "HITACHI"]})
    c = count_families(links, "firm", (2010, 2019))
    assert c.loc["STATE GRID"].tolist() == [2, 1] and c.loc["HITACHI"].tolist() == [1, 1]


def test_group_name_positions_and_joint_ventures():
    f = firms_of(["STATE GRID CORPORATION OF CHINA", "STATE GRID JIANGSU ELECTRIC POWER COMPANY",
                  "NANJING POWER SUPPLY BRANCH OF STATE GRID JIANGSU ELECTRIC POWER COMPANY",
                  "CHINA HUANENG GROUP CORPORATION", "SICHUAN HUANENG KANGDING HYDROPOWER COMPANY",
                  "CHINA SALT HUANENG ENERGY STORAGE TECHNOLOGY COMPANY",
                  "TOSHIBA CORPORATION", "MITSUBISHI ELECTRIC CORPORATION",
                  "TOSHIBA MITSUBISHI-ELECTRIC INDUSTRIAL SYSTEM CORPORATION",
                  "EAST GROUP", "EAST CHINA ELECTRIC POWER RESEARCH INSTITUTE COMPANY"])
    assert f["NANJING POWER SUPPLY BRANCH OF STATE GRID JIANGSU ELECTRIC POWER COMPANY"] == "STATE GRID"   # after OF
    assert f["SICHUAN HUANENG KANGDING HYDROPOWER COMPANY"] == "HUANENG"                                  # after a place
    assert f["CHINA SALT HUANENG ENERGY STORAGE TECHNOLOGY COMPANY"] != "HUANENG"                         # not a position
    assert f["TOSHIBA MITSUBISHI-ELECTRIC INDUSTRIAL SYSTEM CORPORATION"] not in ("TOSHIBA", "MITSUBISHI ELECTRIC")
    assert f["EAST CHINA ELECTRIC POWER RESEARCH INSTITUTE COMPANY"] != f["EAST GROUP"]                   # EAST is generic


def test_catl_city_prefix_is_merged():
    """NINGDE is the Fujian city in CATL's Chinese name: rule 4 (group name after a place word) merges the two."""
    f = firms_of(["CONTEMPORARY AMPEREX TECHNOLOGY COMPANY", "NINGDE CONTEMPORARY AMPEREX TECHNOLOGY",
                  "JIANGSU CORE-CIRCLES AMPEREX TECHNOLOGY COMPANY"])
    assert f["NINGDE CONTEMPORARY AMPEREX TECHNOLOGY"] == f["CONTEMPORARY AMPEREX TECHNOLOGY COMPANY"]
    assert f["JIANGSU CORE-CIRCLES AMPEREX TECHNOLOGY COMPANY"] != f["CONTEMPORARY AMPEREX TECHNOLOGY COMPANY"]


def test_no_merge_without_evidence_in_the_names():
    f = firms_of(["PANASONIC CORPORATION", "SANYO ELECTRIC COMPANY"])     # owned by Panasonic, but nothing shows it
    assert f["SANYO ELECTRIC COMPANY"] != f["PANASONIC CORPORATION"]


def test_latin_letters_inside_a_cjk_name_are_not_a_name():
    f = firms_of(["三星SDI株式会社", "SDI CORPORATION", "LG电子株式会社", "LG伊诺特有限公司", "ＴＤＫ株式会社", "TDK CORPORATION",
                  "テンポラル・パワー・リミテッドＴＥＭＰＯＲＡＬ ＰＯＷＥＲ ＬＴＤ．", "TEMPORAL POWER"])
    assert f["三星SDI株式会社"] != f["SDI CORPORATION"]                   # Samsung SDI, not the Italian SDI
    assert f["LG电子株式会社"] != f["LG伊诺特有限公司"]                     # LG Electronics, LG Innotek
    assert f["ＴＤＫ株式会社"] == f["TDK CORPORATION"]                    # only a legal form in CJK script
    assert f["テンポラル・パワー・リミテッドＴＥＭＰＯＲＡＬ ＰＯＷＥＲ ＬＴＤ．"] == f["TEMPORAL POWER"]   # JP office: Latin name at the end


def test_shared_id_whose_name_contradicts_is_not_evidence():
    """HAN 7569 'SAMSUNG ELECT CO LTD' also holds SAMSUNG SDI: it confirms Samsung Electronics, not Samsung SDI
    (Samsung SDI may still join the SAMSUNG group name in step 4, but not through the shared id)."""
    df = pd.DataFrame({"psn_name": ["SAMSUNG CORPORATION", "SAMSUNG ELECTRONICS COMPANY", "SAMSUNG SDI COMPANY"],
                       "han_id": [7569] * 3, "han_name": ["SAMSUNG ELECT CO LTD"] * 3})
    m = build_map(df).set_index("psn_name")
    assert m.firm["SAMSUNG CORPORATION"] == m.firm["SAMSUNG ELECTRONICS COMPANY"]
    assert m.step["SAMSUNG SDI COMPANY"] != "3 shared id"


def test_a_firm_with_a_joint_venture_name_stays_apart():
    tmeic = ["TOSHIBA MITSUBISHI ELEC", "TOSHIBA MITSUBISHI-ELECTRIC INDUSTRIAL SYSTEM CORPORATION"]   # same DOCDB id
    f = firms_of(["TOSHIBA CORPORATION", "MITSUBISHI ELECTRIC CORPORATION", *tmeic,
                  "STATE GRID CORPORATION OF CHINA", "STATE GRID JIANGSU ELECTRIC POWER COMPANY", "ELECTRIC POWERKEEPER GROUP COMPANY",
                  "THE AEROSPACE CORPORATION", "SHANGHAI AEROSPACE POWER TECHNOLOGY COMPANY"],
                 doc_std_name_id=[1, 2, 3, 3, 4, 5, 6, 7, 8],
                 doc_std_name=["", "", "TOSHIBA MITSUBISHI ELEC", "TOSHIBA MITSUBISHI ELEC", "", "", "", "", ""])
    assert f[tmeic[0]] == f[tmeic[1]] and f[tmeic[0]] not in ("TOSHIBA", "MITSUBISHI ELECTRIC")
    assert f["STATE GRID JIANGSU ELECTRIC POWER COMPANY"] == "STATE GRID"          # POWER is not POWERKEEPER
    assert f["SHANGHAI AEROSPACE POWER TECHNOLOGY COMPANY"] != f["THE AEROSPACE CORPORATION"]   # AEROSPACE is generic


def test_renames_and_spin_offs_stay_separate():
    """Only the names are evidence: a rename or a spin-off is not visible in them, so it is not merged."""
    f = firms_of(["LSIS COMPANY", "LS ELECTRIC COMPANY", "LG CHEM", "LG ENERGY SOLUTION"])
    assert f["LSIS COMPANY"] != f["LS ELECTRIC COMPANY"]
    assert f["LG CHEM"] != f["LG ENERGY SOLUTION"]


def test_brackets_and_accents_are_cleaned():
    """PATSTAT writes some names as 'ABBREVIATION (FULL NAME)', or adds a city in brackets; accents are dropped."""
    f = firms_of(["IHI CORPORATION", "IHI (ISHIKAWAJIMA-HARIMA HEAVY INDUSTRIES)",
                  "GOODWE (JIANGSU) POWER SUPPLY TECHNOLOGY", "GOODWE POWER SUPPLY TECHNOLOGY",
                  "ČESKA ENERGETICKO-AUDITORSKA SPOLEČNOST", "CESKA ENERGETICKO AUDITORSKA SPOLECNOST"])
    assert f["IHI (ISHIKAWAJIMA-HARIMA HEAVY INDUSTRIES)"] == f["IHI CORPORATION"] == "IHI"
    assert f["GOODWE (JIANGSU) POWER SUPPLY TECHNOLOGY"] == f["GOODWE POWER SUPPLY TECHNOLOGY"]
    assert f["ČESKA ENERGETICKO-AUDITORSKA SPOLEČNOST"] == f["CESKA ENERGETICKO AUDITORSKA SPOLECNOST"]


def test_deterministic():
    names = ["STATE GRID CORPORATION OF CHINA", "STATE GRID HUNAN ELECTRIC POWER COMPANY", "HITACHI", "HITACHI POWER SOLUTIONS COMPANY"]
    assert firms_of(names) == firms_of(list(reversed(names)))


# --------------------------------------------------------------------------- Step 3 · present score
import importlib  # noqa: E402

import numpy as np  # noqa: E402

ps = importlib.import_module("03_present_score")       # module name starts with a digit
ps.firm_of.lookup = {}                                 # without firm_map.csv: each test name is its own firm
STATE = {"state_words": ["STATE GRID", "POWER GRID", "POWER SUPPLY BUREAU"], "state_firms": {"NARI": "State Grid subsidiary"}}


def test_state_firms_by_word_in_the_label_or_by_the_list():
    firms = ["STATE GRID", "GUANGDONG POWER GRID", "SHENZHEN POWER SUPPLY BUREAU", "NARI", "ABB",
             "SUNGROW", "GOODWE POWER SUPPLY TECHNOLOGY"]
    out = ps.state_firms(firms, STATE)
    assert list(out) == ["STATE GRID", "GUANGDONG POWER GRID", "SHENZHEN POWER SUPPLY BUREAU", "NARI"]
    assert out["NARI"] == "State Grid subsidiary" and out["STATE GRID"] == "name contains STATE GRID"


def test_state_firms_are_never_scored():
    n = pd.Series({"STATE GRID": 600, "PANASONIC": 100, "NARI": 50, "NEC": 40, "SONY": 3})
    cfg = {**STATE, "firms_csv": None, "n_firms": 2, "min_families": 5}
    assert ps.select_firms(n, cfg, ps.state_firms(n.index, cfg)) == ["PANASONIC", "NEC"]


def test_present_score_end_to_end_on_synthetic_data():
    """Three private firms and a state grid, 12 families each, 2010-2015: the state firm is left out but stays in
    the sector (volume denominator); utility models are dropped; ties at the cut go alphabetically."""
    rows, owners, cpc = [], [], []
    firms = {"ALPHA": 1, "BETA": 2, "GAMMA": 3, "STATE GRID": 4}
    for name, k in firms.items():
        for i in range(12):
            fam = 1000 * k + i
            for j, office in enumerate(["CN", "US"][: 1 + (k == 1)]):
                aid = 10 * fam + j
                rows.append(dict(appln_id=aid, docdb_family_id=fam, appln_auth=office, appln_kind="A",
                                 ipr_type="PI", granted="Y" if i % k == 0 else "N",
                                 earliest_filing_year=2010 + i % 6, earliest_publn_year=2012 + i % 6))
                owners.append(dict(appln_id=aid, psn_name=name, psn_sector="COMPANY"))
                cpc.append(dict(appln_id=aid, cpc="H01M10/42"))
    um = dict(appln_id=99, docdb_family_id=1000, appln_auth="CN", appln_kind="U", ipr_type="UM", granted="Y",
              earliest_filing_year=2010, earliest_publn_year=2011)
    apps = pd.DataFrame(rows + [um])
    owners = pd.DataFrame(owners + [dict(appln_id=99, psn_name="ALPHA", psn_sector="COMPANY")])
    cites = pd.DataFrame({"citing_family": [9001, 9002, 9003], "cited_family": [1000, 1001, 2000],
                          "citing_year": [2013, 2014, 2013]})
    cfg = {**ps.CONFIG, "firms_csv": None, "n_firms": 2, "min_families": 10, "window": (2010, 2018),
           "min_cohort": 10, "log_volume": False}
    firms, left_out = ps.compute_indicators(apps, pd.DataFrame(cpc), owners, cites, cfg)
    assert list(firms.index) == ["ALPHA", "BETA"]                    # 12 families each: ties alphabetical
    assert list(left_out.index) == ["STATE GRID"]
    assert firms.loc["ALPHA", "volume"] == 12 / 48                     # the state firm stays in the sector
    assert firms.loc["ALPHA", "globalization"] == 2 and firms.loc["BETA", "globalization"] == 1
    assert firms.loc["ALPHA", "success"] == 1.0                        # the granted utility model is not counted
    scored = ps.score(firms, cfg)
    ps.explain(scored, cfg)
    assert set(ps.robustness(scored, cfg).columns) >= {"ours", "impact first", "size first", "log volume"}


# --------------------------------------------------------------------------- Step 4 · future score
fs = importlib.import_module("04_future_score")        # module name starts with a digit


def raw_mini():
    """Four families. 1 (2010): H01M10 + H02J3, filed CN then US after its first publication, cites 10, 11, 12.
    2 (2012): H01M10 + H02J3 + H02M7, a WO request, cites 10 and a paper (13 only in examination).
    3 (2012): H01M10 + B60L53. 4 (2013): H01M10 + H02J3, plus an indexing code and a Y tag."""
    d = pd.Timestamp
    apps = pd.DataFrame({
        "appln_id": [101, 102, 201, 202, 301, 401], "docdb_family_id": [1, 1, 2, 2, 3, 4],
        "appln_auth": ["CN", "US", "CN", "WO", "CN", "CN"], "ipr_type": "PI",
        "appln_filing_date": [d("2010-01-01"), d("2012-06-01"), d("2012-01-01"), d("2012-02-01"), d("2012-01-01"),
                              d("2013-01-01")],
        "earliest_filing_year": [2010, 2010, 2012, 2012, 2012, 2013],
        "earliest_publn_date": [d("2011-07-01"), d("2013-01-01"), d("2013-07-01"), d("2013-08-01"), d("2013-07-01"),
                                d("2014-07-01")]})
    cpc = pd.DataFrame({"appln_id": [101, 101, 201, 201, 201, 301, 301, 401, 401, 401, 401],
                        "cpc": ["H01M10/42", "H02J3/32", "H01M10/42", "H02J3/32", "H02M7/48", "H01M10/42", "B60L53/00",
                                "H01M10/42", "H02J3/32", "H01M2220/20", "Y02E60/10"]})
    people = pd.DataFrame({"appln_id": [101, 101, 201, 301, 401], "person_id": [1, 2, 3, 4, 5],
                           "applt_seq_nr": [1, 0, 1, 1, 1], "invt_seq_nr": [0, 1, 0, 1, 0],
                           "psn_name": ["ALPHA BATTERY", "JOHN DOE", "BETA UNIVERSITY", "GAMMA", "ALPHA BATTERY"],
                           "psn_sector": ["COMPANY", "INDIVIDUAL", "UNIVERSITY", "COMPANY", "COMPANY"]})
    bw = pd.DataFrame({"pat_publn_id": [1001, 1001, 1001, 2001, 2001, 2001],
                       "appln_id": [101, 101, 101, 201, 201, 201],
                       "citn_origin": ["SEA", "SEA", "SEA", "SEA", "EXA", "SEA"],
                       "cited_pat_publn_id": [10, 11, 12, 10, 13, 0], "cited_npl_publn_id": ["0", "0", "0", "0", "0", "77"]})
    cited_cpc = pd.DataFrame({"cited_pat_publn_id": [10, 11, 12, 12, 12, 13],
                              "cpc": ["H01M10/42", "H02J3/32", "H01M10/42", "H02J3/32", "Y02E60/10", "H01M4/00"]})
    fcit = pd.DataFrame({"citing_family": [9, 8, 7, 1], "cited_family": [1, 1, 1, 1],
                         "citing_year": [2012, 2013, 2016, 2011]})
    return dict(apps=apps, cpc=cpc, people=people, bw=bw, cited_cpc=cited_cpc, fcit=fcit)


def test_ingredients_of_notebook_50_on_hand_made_families():
    feat, links = fs.build_cache(raw_mini())
    # originality: 10 H01M, 11 H02J, 12 half each (the Y tag is left out) -> shares 0.5/0.5 -> 0.5; < 2 cited -> missing
    assert abs(feat.originality[1] - 0.5) < 1e-12 and np.isnan(feat.originality[2])
    assert feat.backward_pat[2] == 1 and feat.backward_npl[2] == 1       # the examination citation (13) is dropped
    # the family at publication: the US filing came after the first publication; the WO request is a PCT, not an office
    assert feat.family_size_pub[1] == 1 and feat.pct_pub[1] == 0 and feat.family_size_pub[2] == 1 and feat.pct_pub[2] == 1
    assert feat.n_inventors[1] == 1 and feat.n_applicants[1] == 1 and feat.academic[2] == 1 and feat.academic[1] == 0
    # new CPC pairs: 1 is the first; 2 adds pairs with H02M7 (same section); 3 joins H and B; 4 repeats 1
    assert feat.new_pair.to_dict() == {1: 1, 2: 1, 3: 1, 4: 0}
    assert feat.new_pair_far.to_dict() == {1: 0, 2: 0, 3: 1, 4: 0}
    assert feat.n_groups[4] == 2 and feat.n_subclasses[4] == 2           # no indexing code, no Y tag
    assert feat.fwd_h3[1] == 2 and feat.fwd_h5[1] == 2                   # 2016 is lag 6; a self-citation is dropped
    assert feat.cn_only.to_dict() == {1: 0, 2: 0, 3: 1, 4: 1} and feat.y02e[4] and not feat.y02e[1]
    assert set(links.firm) == {fs.firm_of("ALPHA BATTERY"), fs.firm_of("GAMMA")}   # companies only


def test_originality_of_the_lecture_example():
    """Lecture slide 'Originality': B cites B65D, B65D, A47J, B29C -> 0.625; C cites four classes -> 0.75."""
    links = pd.DataFrame({"docdb_family_id": ["B"] * 4 + ["C"] * 4, "cited_pat_publn_id": [1, 2, 3, 4, 1, 3, 4, 5]})
    cited = pd.DataFrame({"cited_pat_publn_id": [1, 2, 3, 4, 5], "cpc": ["B65D85/804", "B65D65/46", "A47J31/36",
                                                                         "B29C45/00", "G06Q10/00"]})
    o = fs.originality(links, cited)
    assert round(o["B"], 6) == 0.625 and round(o["C"], 6) == 0.75


def test_target_strictly_above_the_threshold_of_its_year():
    """Notebook 6.3: 100 families, 70 with 0 citations, 15 with 1, 10 with 2, 5 with 3 -> threshold 1, 15 % highly
    cited. A family of 2024 has no complete window: no target."""
    counts = [0] * 70 + [1] * 15 + [2] * 10 + [3] * 5
    feat = pd.DataFrame({"priority_year": [2012] * 100 + [2024], "fwd_h3": counts + [9], "fwd_h5": counts + [9]})
    t = fs.add_target(feat)
    assert t.threshold.iat[0] == 1 and t.y.iloc[:100].mean() == 0.15 and np.isnan(t.y.iat[100])
    assert t.role.iat[0] == "train" and t.role.iat[100] == "newest"
    assert [fs.role(y) for y in (1999, 2010, 2026)] == ["history", "history", "later"]   # after the newest years


def test_hot_subfield_compares_shares_of_the_two_windows_before():
    """Window 1: group G holds 1 of 4 sector families in 2000 and 2 of 4 in 2001, so a 2002 family in G gets
    log2(0.5 / 0.25) = 1. A group with no family in the earlier window has no growth (tutorial 1): missing."""
    py = pd.Series([2000] * 4 + [2001] * 4 + [2002] * 2, index=range(1, 11))
    groups = pd.DataFrame({"docdb_family_id": [1, 5, 6, 9, 9, 10], "group": ["G", "G", "G", "G", "K", "H"]})
    h = fs.hot_subfield(groups, py, window=1)
    assert h[9] == 1 and np.isnan(h[10])


def test_text_novelty_against_earlier_abstracts_only():
    """A copy of an earlier abstract is not novel, a text with only unseen words is; the first year has no prior
    art (missing); the ingredient is the percentile within the priority year."""
    topics = ["lithium ion battery cell cathode electrolyte", "flow battery vanadium electrolyte tank pump",
              "inverter grid converter power control", "thermal storage molten salt heat exchanger",
              "compressed air storage cavern turbine", "flywheel rotor bearing vacuum energy",
              "battery management state charge estimation", "supercapacitor electrode carbon porous",
              "pumped hydro reservoir turbine generator", "hydrogen electrolyser fuel storage tank",
              "battery container cooling fan module", "grid frequency regulation storage dispatch"]
    texts = pd.Series(topics + [topics[1], "quantum zebra telescope saxophone"], index=range(1, 15))
    py = pd.Series([2000] * 12 + [2001, 2001], index=texts.index)
    t = fs.text_novelty(texts, py, k=1)
    assert t.text_novelty_raw[13] < 0.05 and t.text_novelty_raw[14] == 1
    assert t.text_novelty[14] > t.text_novelty[13] and t.text_novelty.iloc[:12].isna().all()
    pairs = fs.text_novelty(texts, py, k=1, ngrams=(1, 2), max_features=50)       # --text-check variants
    assert pairs.text_novelty_raw[13] < 0.05 and pairs.text_novelty_raw[14] == 1
    assert fs.text_novelty(texts, py, k=1, last_year=2000).text_novelty.isna().all()   # stops before 2001


def test_firm_aggregations_and_quadrant_labels():
    p = pd.Series([0.9, 0.1, 0.5, 0.4, 0.3], index=[1, 2, 3, 4, 5])
    links = pd.DataFrame({"docdb_family_id": [1, 2, 3, 4, 5], "firm": ["A", "A", "B", "B", "B"]})
    agg = fs.aggregate(p, links)
    assert agg.loc["A", "sum"] == 1.0 and round(agg.loc["B", "top3"], 9) == 0.4 and agg.loc["A", "top_decile"] == 0.5
    assert agg.loc["A", "max"] == 0.9 and agg.newest_families.to_dict() == {"A": 2, "B": 3}
    present = pd.Series({"A": 1, "B": 5, "C": 2, "D": 6, "E": 3, "F": 4})       # medians 3.5 on both axes
    future = pd.Series({"A": 6, "B": 1, "C": 5, "D": 4, "E": 2, "F": 3})
    assert fs.quadrant(present, future).quadrant.to_dict() == {
        "A": "Visionary", "B": "Challenger", "C": "Visionary", "D": "Leader", "E": "Niche player", "F": "Challenger"}
    t = pd.DataFrame({"x": [1.0, 3.0], "z": [2.0, np.nan]}, index=["A", "B"])
    assert fs.combine_mean(t, {"x": 1, "z": 1}).round(6).tolist() == [75.0, 75.0]      # B has no z: 0, as in the notebook


def test_future_score_end_to_end_on_synthetic_data(tmp_path):
    """A fake cache: the run trains, evaluates, scores the newest families and the firms, and writes its files.
    A firm with no newest family gets 0; a state firm is never in the all-firms table."""
    rng = np.random.default_rng(0)
    n = 2500
    feat = pd.DataFrame({"priority_year": rng.integers(2005, 2026, n)}, index=pd.Index(np.arange(1, n + 1),
                                                                                       name="docdb_family_id"))
    for c in fs.FEATURES:
        feat[c] = rng.poisson(2, n).astype(float)
    feat["originality"] = rng.uniform(0, 1, n)
    feat["published"], feat["cn_only"], feat["y02e"] = feat.priority_year + 1, rng.integers(0, 2, n), False
    feat["fwd_h3"] = rng.poisson(np.exp((feat.family_size_pub + feat.new_pair + rng.normal(0, 1, n)) / 3))
    feat["fwd_h5"] = feat.fwd_h3
    old = feat.index[feat.priority_year < 2023][:30]
    firms = np.where(feat.index.isin(old), "OLD", rng.choice(list("ABCDEF") + ["STATE GRID X"], n))
    fam_firm = pd.DataFrame({"docdb_family_id": feat.index, "firm": firms})
    words = np.array("battery cell grid inverter storage thermal flow hydrogen pump heat module control".split())
    pd.DataFrame({"docdb_family_id": feat.index, "appln_abstract": [" ".join(rng.choice(words, 12)) for _ in
                                                                    range(n)]}).to_csv(tmp_path / "step4_abstracts.csv",
                                                                                       index=False)
    pd.DataFrame({"docdb_family_id": feat.index, "group": rng.choice(["H01M10", "H02J3", "F28D20"], n)}).to_csv(
        tmp_path / "step4_groups.csv", index=False)
    feat.to_csv(tmp_path / "step4_families.csv")
    fam_firm.to_csv(tmp_path / "step4_family_firms.csv", index=False)
    pd.DataFrame({"firm": ["A", "B", "C", "OLD"], "score": [120, 100, 90, 80],
                  "families": [40, 30, 20, 10]}).to_csv(tmp_path / "present.csv", index=False)
    cfg = {**fs.CONFIG, "cache": tmp_path / "step4_families.csv", "present_csv": tmp_path / "present.csv",
           "output_csv": tmp_path / "future_scores.csv", "figures": tmp_path, "state_words": ["STATE GRID"]}
    fs.main(cfg)
    out = pd.read_csv(tmp_path / "future_scores.csv", index_col="firm")
    assert list(out.index) == ["A", "B", "C", "OLD"] and out.loc["OLD", "prediction_based"] == 0
    assert abs(out.prediction_based.mean() - 100) < 1e-3 and set(out.quadrant) <= {
        "Leader", "Challenger", "Visionary", "Niche player"}
    every = pd.read_csv(tmp_path / "future_scores_all.csv", index_col="firm")
    assert "STATE GRID X" not in every.index and set(every.index[~every.in_quadrant]) == {"D", "E", "F"}
    ev = pd.read_csv(tmp_path / "future_scores_evaluation.csv", index_col=0)
    assert ev.best.sum() == 1 and "Random ranking" in ev.index and ev.average_precision.between(0, 1).all()
    assert (tmp_path / "step4_precision_recall.png").stat().st_size > 0
    assert (tmp_path / "step4_top10.png").exists() and (tmp_path / "step4_future_score.png").exists()
    extras = pd.read_csv(tmp_path / "future_scores_extras.csv", index_col=0)
    assert {"notebook 50", "+ text_novelty", "+ hot_subfield"} <= set(extras.index)
    assert set(pd.read_csv(tmp_path / "future_scores_horizons.csv", index_col=0).columns) == {"H = 3", "H = 5"}
    fs.main(cfg, text_only=True)                                          # --text-check
    text = pd.read_csv(tmp_path / "future_scores_text_check.csv", index_col=0)
    assert list(text.index) == ["notebook 50"] + [f"+ text, {v}" for v in fs.TEXT_VARIANTS]
    assert text["mean"].between(0, 1).all() and text["alone"].iloc[1:].between(0, 1).all()


# --------------------------------------------------------------------------- Step 5 · Magic Quadrant
mq = importlib.import_module("05_quadrant")


def test_quadrant_cut_and_first_advice():
    """Notebook 50, 8: median cut; a Visionary small enough to buy is a target, a large one or a Challenger a
    partner; Leaders and Niche players get no first advice."""
    present = pd.Series({"A": 130, "B": 120, "C": 80, "D": 70, "E": 90, "F": 110})
    future = pd.Series({"A": 150, "B": 50, "C": 160, "D": 40, "E": 170, "F": 60})
    q = mq.quadrant(present, future)
    assert q.to_dict() == {"A": "Leader", "B": "Challenger", "C": "Visionary", "D": "Niche player",
                           "E": "Visionary", "F": "Challenger"}
    a = mq.advice(q, large={"E"})
    assert a.to_dict() == {"A": "", "B": "partner?", "C": "acquisition target?", "D": "", "E": "partner?",
                           "F": "partner?"}
    assert mq.quadrant(present, future, "average").to_dict()["F"] == "Challenger"


def test_stability_counts_every_present_and_future_setting():
    """Ranks are enough for a median cut; a firm that changes side in one of two present settings is stable in
    half of them."""
    scores = pd.DataFrame({"present": [130, 120, 80, 70], "future": [150, 50, 160, 40]}, index=list("ABCD"))
    ranks = pd.DataFrame({"ours": [1, 2, 3, 4], "other": [3, 2, 1, 4]}, index=list("ABCD"))
    future = pd.DataFrame({"top3": [150, 50, 160, 40]}, index=list("ABCD"))
    s = mq.stability(scores, ranks, future)
    assert s.shape == (4, 2)
    assert s[("ours", "top3")].to_dict() == {"A": "Leader", "B": "Challenger", "C": "Visionary", "D": "Niche player"}
    assert s[("other", "top3")]["A"] == "Visionary" and s[("other", "top3")]["C"] == "Leader"


def test_quadrant_end_to_end(tmp_path):
    """The run joins Steps 3 and 4, writes the table, the settings and the figure."""
    firms = list("ABCDEF")
    pd.DataFrame({"firm": firms, "families": [50, 40, 3, 20, 30, 25], "score": [130, 120, 80, 70, 90, 110]}).to_csv(
        tmp_path / "present.csv", index=False)
    pd.DataFrame({"firm": firms, "ours": range(1, 7), "log volume": [2, 1, 3, 4, 6, 5]}).to_csv(
        tmp_path / "present_robustness.csv", index=False)
    fut = pd.DataFrame({"firm": firms, "newest_families": [10, 0, 30, 2, 8, 6], "future": [150, 0, 160, 40, 170, 60]})
    for c in mq.FUTURE_SETTINGS:
        fut[c] = fut.future
    fut.to_csv(tmp_path / "future.csv", index=False)
    cfg = {**mq.CONFIG, "present_csv": tmp_path / "present.csv", "robustness_csv": tmp_path / "present_robustness.csv",
           "future_csv": tmp_path / "future.csv", "cache": tmp_path / "none.csv", "output_csv": tmp_path / "q.csv",
           "figure": tmp_path / "q.png", "large_groups": {"E"}, "recommended": "C", "short_names": {}}
    t = mq.main(cfg)
    assert t.loc["C", "advice"] == "acquisition target?" and t.loc["E", "advice"] == "partner?"
    assert t.loc["B", "few_patents"] == False and t.loc["D", "few_patents"] == True   # 0 newest = stopped filing
    assert t.stability.between(0, 1).all() and (tmp_path / "q.png").stat().st_size > 0
    assert pd.read_csv(tmp_path / "q_stability.csv", index_col=0).shape == (6, 12)


def test_bubble_area_is_proportional_to_the_families():
    assert mq.bubble_area(50, 200) * 2 == mq.bubble_area(100, 200)


# --------------------------------------------------------------------------- the locked results of Steps 3-5
def test_code_and_config_still_give_the_locked_results():
    """results/ is the final run. If this fails, the code or the config has changed since: do not edit results/."""
    from pathlib import Path
    results = Path(__file__).resolve().parents[1] / "results"
    present, future, quad = (pd.read_csv(results / f"{n}.csv", index_col=0)
                             for n in ["present_scores", "future_scores", "quadrant"])
    shortlist = set(pd.read_csv(ps.CONFIG["firms_csv"]).firm)
    assert set(present.index) == set(future.index) == set(quad.index) and set(quad.index) <= shortlist
    assert not ps.state_firms(quad.index, ps.CONFIG)
    score = ps.combine(ps.for_scoring(present.assign(volume=present.families), ps.CONFIG["log_volume"]),
                       ps.CONFIG["weights"], ps.CONFIG["method"])
    top = future[fs.CONFIG["aggregation"]]
    vision = 100 * top / top.mean()
    assert np.allclose(score, present.score, atol=0.01)
    assert np.allclose(vision, future.future, atol=0.01)
    label = mq.quadrant(score, vision.reindex(score.index), mq.CONFIG["split"])
    assert label.reindex(quad.index).equals(quad.quadrant)
    assert mq.advice(quad.quadrant, mq.CONFIG["large_groups"]).tolist() == quad.advice.fillna("").tolist()
