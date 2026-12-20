"""
Appendix checks: the numbers of the technical appendix that the five steps do not print themselves
Team 27 · Utility-scale energy storage · client Enel

Nothing here changes a result. The script reads the locked files of results/, reruns the code of the steps with one
thing changed at a time, and writes what it finds to outputs/appendix_checks.txt
(the submitted run: results/run_appendix_checks.txt).

  1.5 · harmonisation   firms, precision, recall and F1 after each stage, and with one rule removed
    3 · present score   rank range over the robustness settings, leave one firm out
    4 · future score    the model without each group of ingredients, families filed only in China against the others,
                        the firms' order under other aggregations and without the families filed only in China
    5 · quadrant        stability per axis, leave one firm out, the cut at the average instead of the median

Input   results/ (in git) for parts 3 and 5. Part 1.5 also needs outputs/tables/firm_names.csv and firm_name_families.csv
        (src/export_firm_names.py), part 4 and the bubbles step4_families.csv and step4_family_firms.csv
        (src/04_future_score.py): they come from PATSTAT and are not in git. Without them the part is skipped.
        Part 4 uses notebook 50's 12 ingredients, without text novelty, so the abstracts are not needed.

Run from the top folder of the repo:  python src/appendix_checks.py          (a few minutes)
"""
from __future__ import annotations

import importlib
import sys
import types
import warnings
from pathlib import Path

import pandas as pd

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
sys.path.insert(0, str(SRC))
TABLES, RESULTS, OUT = ROOT / "outputs/tables", ROOT / "results", ROOT / "outputs/appendix_checks.txt"
lines: list[str] = []


def say(text="") -> None:
    print(text, flush=True)
    lines.append(str(text))


def has(*names) -> bool:
    missing = [n for n in names if not (TABLES / n).exists()]
    if missing:
        say(f"skipped: {', '.join(missing)} not in {TABLES.relative_to(ROOT)} (from PATSTAT, not in git)")
    return not missing


# --------------------------------------------------------------------------- 1.5 · harmonisation
NO_VARIANT = ("if len(key[a].split()) >= 2 and starts_with", "if False and starts_with")
NO_IDS = ('for col, id_name in (("han_id", "han_name"), ("doc_std_name_id", "doc_std_name")):',
          "for col, id_name in ():")
NO_GROUPS = ("        hits = found_in(n)\n", "        hits = []\n")
NO_JOINT = ("in_joint_firm = {n for n in psn if find(n) in joint_firms}", "in_joint_firm = set()")
STAGES = {
    "1 · identical cleaned names": [NO_VARIANT, NO_IDS, NO_GROUPS],
    "2 · + spelling variants": [NO_IDS, NO_GROUPS],
    "3 · + shared identifiers": [NO_GROUPS],
    "4 · + group names": [NO_JOINT],
    "5 · + joint-venture exception (final)": [],
}
RULES_REMOVED = {
    "text in brackets kept": [('re.sub(r"\\(.*?\\)", " ", s)', "s")],
    "CHINA at the beginning kept": [('    while words and words[0] == "CHINA":\n        words.pop(0)\n', "")],
    "no group name after a place": [("    if words and words[0] in PLACES:\n        yield 1\n", "")],
    "no group name after OF": [('        if w == "OF":', "        if False:")],
    "no group names from han_name": [('    if "han_name" in names:\n        alone', "    if False:\n        alone")],
    "ids without the name check": [(
        "agree = [n for n in sorted(set(rows.psn_name))\n"
        "                         if starts_with(*sorted((key[n].split(), id_words), key=len, reverse=True))]",
        "agree = sorted(set(rows.psn_name))")],
    "no joint-venture exception": [NO_JOINT],
    "alternative: rest of the name must be generic": [(
        "and groups[g] != n:",
        "and groups[g] != n and (anywhere or all(w in GENERIC for w in words[:i] + words[i + len(g):])):")],
}


def harmoniser(changes) -> types.ModuleType:
    """src/harmonize_firms.py with some lines replaced, in memory only. A line that is no longer there is an error."""
    code = (SRC / "harmonize_firms.py").read_text(encoding="utf-8")
    for old, new in changes:
        if old not in code:
            raise SystemExit(f"harmonize_firms.py has changed, this check no longer applies: {old!r}")
        code = code.replace(old, new)
    module = types.ModuleType("harmonize_variant")
    module.__file__ = str(SRC / "harmonize_firms.py")
    exec(compile(code, module.__file__, "exec"), module.__dict__)
    return module


def check_harmonisation() -> None:
    say("=== Section 1.5 · harmonisation of applicant names ===")
    if not has("firm_names.csv", "firm_name_families.csv"):
        return
    names = pd.read_csv(TABLES / "firm_names.csv")
    links = pd.read_csv(TABLES / "firm_name_families.csv")
    shown = ["STATE GRID", "SUNGROW", "SAMSUNG SDI", "SAMSUNG", "TOSHIBA"]
    say(f"{names.psn_name.nunique():,} psn_name, {names.han_name.nunique():,} han_name, "
        f"{links.docdb_family_id.nunique():,} families")
    for title, variants in [("Each stage added", STAGES), ("One rule removed", RULES_REMOVED)]:
        rows = {}
        for label, changes in variants.items():
            m = harmoniser(changes)
            firm = m.build_map(names).set_index("psn_name").firm
            gold = m.evaluate_on_gold().iloc[-1]           # no ids in the gold standard: stage 3 is not tested
            families = links.assign(firm=links.psn_name.map(firm)).groupby("firm").docdb_family_id.nunique()
            rows[label] = {"firms": firm.nunique(), **gold[["precision", "recall", "F1"]].round(3).to_dict(),
                           **{f: int(families.get(f, 0)) for f in shown}}
        say(f"\n{title} (firms; gold standard; families of five firms, 0 = no firm with that label):")
        say(pd.DataFrame(rows).T.astype({"firms": int, **{f: int for f in shown}}).to_string())


# --------------------------------------------------------------------------- 3 · present score
def check_present() -> None:
    say("\n=== Section 3 · present score ===")
    step3 = importlib.import_module("03_present_score")
    firms = pd.read_csv(RESULTS / "present_scores.csv", index_col="firm")
    ranks = pd.read_csv(RESULTS / "present_scores_robustness.csv", index_col="firm")
    say("Rank of each firm: ours, and the range over ours and the 8 other settings")
    say(pd.DataFrame({"ours": ranks.ours, "best": ranks.min(axis=1), "worst": ranks.max(axis=1)}).to_string())

    def score(table):
        table = table.assign(volume=table.families.astype(float))    # the file rounds the share of small firms
        return step3.combine(step3.for_scoring(table, False), step3.CONFIG["weights"], "mean")
    out = {f: score(firms.drop(f)).corr(firms.score.drop(f), method="spearman") for f in firms.index}
    say(f"\nLeave one firm out: lowest Spearman correlation with our order {min(out.values()):.3f} "
        f"({min(out, key=out.get)})")


# --------------------------------------------------------------------------- 4 · future score
GROUPS = {
    "team": ["n_inventors", "n_applicants", "academic"],
    "filing strategy": ["family_size_pub", "pct_pub"],
    "prior knowledge": ["backward_pat", "backward_npl"],
    "originality": ["originality"],
    "recombination": ["new_pair", "new_pair_far"],
    "breadth": ["n_groups", "n_subclasses"],
}


def moved(locked: pd.Series, other: pd.Series) -> str:
    a, b = set(locked.index[locked > locked.median()]), set(other.index[other > other.median()])
    return f"out: {', '.join(sorted(a - b)) or '-'} · in: {', '.join(sorted(b - a)) or '-'}"


def check_future() -> None:
    say("\n=== Section 4 · future score ===")
    locked = pd.read_csv(RESULTS / "future_scores.csv", index_col="firm")
    say("Other ways to combine a firm's families, against the top 3 (firms right of the median):")
    for a in ["mean", "max", "top_decile", "sum", "rule_based"]:
        say(f"  {a:11s} Spearman {locked[a].corr(locked.top3, method='spearman'):.2f} · {moved(locked.top3, locked[a])}")
    if not has("step4_families.csv", "step4_family_firms.csv"):
        return

    from sklearn.base import clone
    from sklearn.metrics import average_precision_score as ap
    step4 = importlib.import_module("04_future_score")
    feat, links = step4.load_or_build(step4.CONFIG)
    feat = step4.add_target(feat, step4.CONFIG)
    columns, X = step4.FEATURES, feat[step4.FEATURES].fillna(0)
    train, test = (feat.index[(feat.role == r) & feat.y.notna()] for r in ("train", "test"))
    new, y = feat.index[feat.role == "newest"], feat.y
    models = {k: m for k, m in step4.classifiers(y[train].astype(int), quiet=True).items()
              if k in ("Boosted trees", "Logistic regression")}

    def predict(model, cols, fit_on, score_on):
        return clone(models[model]).fit(X.loc[fit_on, cols], y[fit_on].astype(int)).predict_proba(
            X.loc[score_on, cols])[:, 1]

    say("\nAverage precision on the test years without one group of ingredients (12 ingredients, no text novelty):")
    say(pd.DataFrame({g: {m: ap(y[test], predict(m, [c for c in columns if c not in out], train, test))
                          for m in models} for g, out in {"none": [], **GROUPS}.items()}).T.round(3).to_string())

    p, cn = predict("Boosted trees", columns, train, test), (feat.cn_only[test] == 1).values
    say("\nBoosted trees on the test families, by office:")
    for label, k in [("filed only in China", cn), ("all others", ~cn)]:
        base, value = y[test][k].mean(), ap(y[test][k], p[k])
        say(f"  {label:20s} {k.sum():,} families · highly cited {base:.1%} · AP {value:.3f} · lift {value / base:.2f}")
    say("Share of families filed only in China: "
        + " · ".join(f"{r} {feat.cn_only[feat.role == r].mean():.1%}" for r in ("train", "test", "newest"))
        + f" · originality missing for {feat.originality[feat.role == 'newest'].isna().mean():.0%} of the newest")

    known = feat.index[feat.role.isin(["train", "test"]) & y.notna()]
    say("\nTop 3 per firm with the 12-ingredient boosted trees, against the final score:")
    for label, drop, keep in [("12 ingredients", [], new),
                              ("without families filed only in China", [], new[feat.cn_only[new] == 0]),
                              ("without the filing strategy", GROUPS["filing strategy"], new)]:
        cols = [c for c in columns if c not in drop]
        prob = pd.Series(predict("Boosted trees", cols, known, keep), index=keep)
        firm = step4.aggregate(prob, links).reindex(locked.index).fillna(0)
        say(f"  {label:36s} Spearman {firm.top3.corr(locked.top3, method='spearman'):.2f} · {moved(locked.top3, firm.top3)}")


# --------------------------------------------------------------------------- 5 · quadrant
def check_quadrant() -> None:
    say("\n=== Section 5 · Magic Quadrant ===")
    step5 = importlib.import_module("05_quadrant")
    q = pd.read_csv(RESULTS / "quadrant.csv", index_col="firm")
    settings = pd.read_csv(RESULTS / "quadrant_stability.csv", index_col="firm").reindex(q.index)
    say(f"Share of the {settings.shape[1]} settings per quadrant, and on the upper and the right side:")
    share = pd.DataFrame({k: settings.eq(k).mean(axis=1) for k in step5.QUADRANTS})
    share["upper"], share["right"] = share.Leader + share.Challenger, share.Leader + share.Visionary
    say(share.assign(ours=q.quadrant).round(2).to_string())

    say("\nLeave one firm out (the medians move), firms that change quadrant:")
    for f in q.index:
        rest = q.drop(f)
        now = step5.quadrant(rest.present, rest.future)
        diff = now[now != rest.quadrant]
        if len(diff):
            say(f"  without {f}: " + ", ".join(f"{g} -> {v}" for g, v in diff.items()))
    average = step5.quadrant(q.present, q.future, "average")
    diff = average[average != q.quadrant]
    say("Cut at the average (100) instead of the median: "
        + (", ".join(f"{g}: {q.quadrant[g]} -> {v}" for g, v in diff.items()) or "no change"))


if __name__ == "__main__":
    warnings.filterwarnings("ignore")
    check_harmonisation()
    check_present()
    check_future()
    check_quadrant()
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nSaved: {OUT}")
