"""
Unit tests for the indicators (kickoff: tests/ unit tests for indicators). Run from final/: pytest tests/

Tested now: the name harmonisation (each step on a small hand-made example) and its evaluation metric.
To add as each step is written:
    Step 2   HHI / CR4 on a hand-computed example; entrant = first patent ever in the year
    Step 3   normalise_citations (1 = cohort mean, small cohorts use the year mean); success on decided filings only
    Step 4   notebook-50 ingredients on hand-made families; target per priority year; end-to-end on synthetic data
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
    2 (2012): H01M10 + H02J3 + H02M7, a WO request, cites 10 (and 13 only in examination). 3 (2012): H01M10 + B60L53.
    4 (2013): H01M10 + H02J3, plus an indexing code and a Y tag."""
    d = pd.Timestamp
    members = pd.DataFrame({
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
    pubs = pd.DataFrame({"pat_publn_id": [1001, 2001, 3001], "appln_id": [101, 201, 301]})
    bw = pd.DataFrame({"pat_publn_id": [1001, 1001, 1001, 2001, 2001, 2001], "citn_replenished": 0,
                       "citn_id": [1, 2, 3, 1, 2, 3], "citn_origin": ["SEA", "SEA", "SEA", "SEA", "EXA", "SEA"],
                       "cited_pat_publn_id": [10, 11, 12, 10, 13, 0], "cited_npl_publn_id": ["0", "0", "0", "0", "0", "77"]})
    cat = pd.DataFrame({"pat_publn_id": [1001, 2001], "citn_replenished": 0, "citn_id": [1, 1], "citn_categ": ["X", "A"]})
    cited_cpc = pd.DataFrame({"cited_pat_publn_id": [10, 11, 12, 12, 12, 13],
                              "subclass": ["H01M", "H02J", "H01M", "H02J", "Y02E", "H01M"]})
    fcit = pd.DataFrame({"citing_family": [9, 8, 7, 1], "cited_family": [1, 1, 1, 1], "citing_year": [2012, 2013, 2016, 2011]})
    return dict(members=members, cpc=cpc, people=people, pubs=pubs, bw=bw, cat=cat, cited_cpc=cited_cpc, fcit=fcit)


def test_ingredients_of_notebook_50_on_hand_made_families():
    feat, links = fs.build_cache(raw_mini())
    # originality: 10 H01M, 11 H02J, 12 half each (the Y tag is left out) -> shares 0.5/0.5 -> 0.5; < 2 cited -> missing
    assert abs(feat.originality[1] - 0.5) < 1e-12 and np.isnan(feat.originality[2])
    assert feat.backward_pat[2] == 1 and feat.backward_npl[2] == 1       # the examination citation (13) is dropped
    assert feat.backward_xy[1] == 1 / 3                                  # 1 of the 3 cited documents is an X
    # the family at publication: the US filing came after the first publication; the WO request is a PCT
    assert feat.family_size_pub[1] == 1 and feat.us_pub[1] == 0 and feat.pct_pub[2] == 1
    assert feat.n_inventors[1] == 1 and feat.academic[2] == 1 and feat.academic[1] == 0
    # new CPC pairs: 1 is the first; 2 adds pairs with H02M7 (same section); 3 joins H and B; 4 repeats 1
    assert feat.new_pair.to_dict() == {1: 1, 2: 1, 3: 1, 4: 0}
    assert feat.new_pair_far.to_dict() == {1: 0, 2: 0, 3: 1, 4: 0}
    assert feat.n_groups[4] == 2                                         # no indexing code, no Y tag
    assert feat.fwd_3[1] == 2 and feat.fwd_5[1] == 2                     # 2016 is lag 6; a self-citation is dropped
    assert set(links.firm) == {fs.firm_of("ALPHA BATTERY"), fs.firm_of("GAMMA")}   # companies only


def test_at_publication_reads_only_applications_filed_by_the_first_publication():
    raw = raw_mini()
    raw["pubs"] = pd.concat([raw["pubs"], pd.DataFrame({"pat_publn_id": [1002], "appln_id": [102]})])
    raw["bw"] = pd.concat([raw["bw"], pd.DataFrame({"pat_publn_id": [1002], "citn_replenished": 0, "citn_id": [1],
                                                    "citn_origin": ["SEA"], "cited_pat_publn_id": [14],
                                                    "cited_npl_publn_id": ["0"]})])
    feat, _ = fs.build_cache(raw)
    assert feat.backward_pat[1] == 4 and feat.backward_pat_pub[1] == 3  # the US citation came after publication


def test_target_strictly_above_the_threshold_of_its_year():
    """2010: counts 0,0,0,1,3 -> 80th percentile 1.4 -> only 3 is highly cited. 2024: window not complete."""
    feat = pd.DataFrame({"priority_year": [2010] * 5 + [2024], "fwd_3": [0, 0, 0, 1, 3, 9], "fwd_5": 0})
    t = fs.add_target(feat)
    assert t.y.iloc[:5].tolist() == [0, 0, 0, 0, 1] and np.isnan(t.y.iloc[5])
    assert t.role.iloc[0] == "train" and t.role.iloc[5] == "newest"


def test_text_novelty_zero_for_a_copy_of_earlier_text():
    feat = pd.DataFrame({"priority_year": [2010, 2011, 2012]}, index=[1, 2, 3])
    text = pd.Series(["battery cell cooling plate", "flywheel rotor bearing", "battery cell cooling plate"], index=[1, 2, 3])
    n = fs.text_novelty(feat, text, k=1)
    assert np.isnan(n[1]) and abs(n[3]) < 1e-6 and n[2] > 0.99


def test_firm_aggregations_and_quadrant_labels():
    p = pd.Series([0.9, 0.1, 0.5, 0.4, 0.3], index=[1, 2, 3, 4, 5])
    links = pd.DataFrame({"docdb_family_id": [1, 2, 3, 4, 5], "firm": ["A", "A", "B", "B", "B"]})
    agg = fs.aggregate(p, links)
    assert agg.loc["A", "sum"] == 1.0 and round(agg.loc["B", "top3"], 9) == 0.4 and agg.loc["A", "top_decile"] == 0.5
    present = pd.Series({"A": 1, "B": 5, "C": 2, "D": 6, "E": 3, "F": 4})       # medians 3.5 on both axes
    future = pd.Series({"A": 6, "B": 1, "C": 5, "D": 4, "E": 2, "F": 3})
    q = fs.quadrant(present, future, large={"C"})
    assert q.quadrant.to_dict() == {"A": "Visionary", "B": "Challenger", "C": "Visionary", "D": "Leader",
                                    "E": "Niche player", "F": "Challenger"}
    assert q.advice.to_dict() == {"A": "acquisition target?", "B": "partner?", "C": "partner?", "D": "", "E": "",
                                  "F": "partner?"}                   # C is a large group: a partner, not a target
    t = pd.DataFrame({"x": [1.0, 3.0], "z": [2.0, np.nan]}, index=["A", "B"])
    assert fs.combine_mean(t, {"x": 1, "z": 1}).round(6).tolist() == [75.0, 75.0]      # B has no z: 0, as in the notebook


def test_models_and_experiments_on_synthetic_data(tmp_path):
    rng = np.random.default_rng(0)
    n = 1500
    feat = pd.DataFrame({"priority_year": rng.integers(2008, 2026, n)}, index=np.arange(1, n + 1))
    for c in sorted(set(sum(fs.variants().values(), []))):      # sorted: the same columns every run
        feat[c] = rng.poisson(2, n).astype(float)
    signal = feat.family_size_pub + feat.new_pair + rng.normal(0, 1, n)
    feat["fwd_3"] = rng.poisson(np.exp(signal / 3))
    feat["fwd_5"] = feat.fwd_3
    feat = fs.add_target(feat)
    table, chosen = fs.experiments(feat)
    assert chosen in fs.variants() and table.average_precision.between(0, 1).all()
    res = fs.test_stage(feat, chosen, dict(fs.CONFIG, bootstrap=20))
    assert res["best"] in fs.classifiers(feat.y.dropna()) and len(res["p_test"]) == len(res["test"])
    links = pd.DataFrame({"docdb_family_id": feat.index, "firm": rng.choice(list("ABCDEFG"), n)})
    check = fs.firm_check(res["test"], res["p_test"], links)
    assert check.abs().max().max() <= 1
    fs.plot_curves(res["test"].y, res["curves"], tmp_path / "pr.png")
    rules = fs.rule_based(feat, links, list("ABCDEFG"))
    assert rules.rule_score.notna().all()
    q = fs.quadrant(rules.rule_score, pd.Series(range(7), index=list("ABCDEFG"), dtype=float), set())
    fs.plot_quadrant(q, tmp_path / "q.png", "test")
    assert (tmp_path / "q.png").stat().st_size > 0
