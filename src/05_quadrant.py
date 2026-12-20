"""
Step 5 · Magic Quadrant: place the scored firms on the two axes
Team 27 · Utility-scale energy storage · client Enel

Method: course notebook 50_predicting_future_value.ipynb, section 8 (draw_quadrant), and the kickoff (Deck Step 3:
"map the actors on the quadrant"; bubble size = number of families, the recommended firm highlighted). Every
choice and its reason: technical appendix, section 5.

    1. joins the present score (Step 3) and the future score (Step 4) of the same firms
    2. cuts both axes at the median of the firms (notebook 50) and labels each firm: Leader (high/high),
       Challenger (high present, low future), Visionary (low present, high future), Niche player (low/low)
    3. notebook 50's first advice: a Visionary small enough to buy is a possible acquisition target; a large
       Visionary or a Challenger a possible partner (the decision is Step 6)
    4. stability: the quadrant of each firm under every other present score of Step 3 (robustness weights) and
       every other future score of Step 4 (aggregations, rule-based)
    5. figure: bubble size = the firm's families, colour = the advice, the recommended firm (Step 6) marked

Input   outputs/tables/present_scores.csv, present_scores_robustness.csv (Step 3), future_scores.csv (Step 4),
        outputs/tables/step4_families.csv, step4_family_firms.csv (Step 4 cache: families per firm for the
        bubbles; without them the bubbles use Step 3's families) · config/sector.yaml (quadrant, recommendation)
Output  outputs/tables/quadrant.csv            one row per firm: scores, families, quadrant, advice, stability
        outputs/tables/quadrant_stability.csv  the quadrant of each firm in every setting
        outputs/figures/step5_magic_quadrant.png        the full figure (appendix)
        outputs/figures/step5_magic_quadrant_deck.png   the same quadrant at slide size, with plain labels

No PATSTAT query: it only reads the outputs of Steps 3 and 4. From the top folder of the repo:
    python src/05_quadrant.py
    python src/05_quadrant.py --plot     # only the slide-sized figure, from the saved quadrant.csv
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.transforms import Bbox

from common import CONFIG_PATH, load_config

ROOT = CONFIG_PATH.parents[1]                # top folder of the repo: the paths in the config are relative to it
QUADRANTS = ["Leader", "Challenger", "Visionary", "Niche player"]
FUTURE_SETTINGS = ["mean", "sum", "top_decile", "max", "top3", "rule_based"]   # Step 4: aggregations, rules
NAVY, ORANGE, BLUE, GREY, MID, LIGHT = "#002B49", "#EF7B00", "#4F7CA3", "#4A5A6A", "#8A9AAB", "#D9E1E8"


def build_config(path: str | Path = CONFIG_PATH) -> dict:
    """The parameters of this step, from config/sector.yaml."""
    y = load_config(path)
    q, p, f = y["quadrant"], y["present_score"], y["future_score"]
    present = ROOT / p["output_csv"]
    return dict(
        present_csv=present, robustness_csv=present.with_name(present.stem + "_robustness.csv"),
        future_csv=ROOT / f["output_csv"], cache=ROOT / f["cache"],
        output_csv=ROOT / q["output_csv"], figure=ROOT / q["figure"],
        split=q["split"], large_groups=set(q["large_groups"] or []), short_names=q["short_names"] or {},
        recommended=(y.get("recommendation") or {}).get("firm"),
        years=(p["window"][0], f["newest_years"][1]), min_newest=f["min_newest_families"],
        min_past=y["competition"]["min_families"], aggregation=f["aggregation"], future=f["future"],
    )


CONFIG = build_config()


# --------------------------------------------------------------------------- 1. data
def load_scores(cfg=CONFIG) -> pd.DataFrame:
    """One row per firm of the quadrant: present (Step 3), future (Step 4, the x-axis chosen there), the
    families each score rests on."""
    for path, step in [(cfg["present_csv"], "src/03_present_score.py"), (cfg["future_csv"], "src/04_future_score.py")]:
        if not Path(path).exists():
            raise SystemExit(f"{path} is missing: run {step} first.")
    present = pd.read_csv(cfg["present_csv"], index_col="firm")
    future = pd.read_csv(cfg["future_csv"], index_col="firm")
    missing = sorted(set(present.index) ^ set(future.index))
    if missing:
        raise SystemExit(f"Steps 3 and 4 do not score the same firms ({missing}): rerun Step 4 after Step 3.")
    return pd.DataFrame({"present": present.score, "future": future.future, "past_families": present.families,
                         "newest_families": future.newest_families.astype(int)})


def families_per_firm(firms, cfg=CONFIG) -> pd.Series | None:
    """For the bubbles: each firm's invention families from the start of Step 3's window to the newest year of
    Step 4 (the period both axes look at), from Step 4's cache. None without the cache."""
    fam_path = Path(cfg["cache"])
    firm_path = fam_path.with_name("step4_family_firms.csv")
    if not (fam_path.exists() and firm_path.exists()):
        return None
    year = pd.read_csv(fam_path, usecols=["docdb_family_id", "priority_year"], index_col=0).priority_year
    links = pd.read_csv(firm_path)
    links = links[links.firm.isin(firms) & links.docdb_family_id.map(year).between(*cfg["years"])]
    return links.groupby("firm").docdb_family_id.nunique().reindex(firms).fillna(0).astype(int)


# --------------------------------------------------------------------------- 2. quadrants and advice
def quadrant(present: pd.Series, future: pd.Series, split: str = "median") -> pd.Series:
    """Notebook 50, 8: above the cut on both axes = Leader, only present = Challenger, only future = Visionary.
    The cut is the median of the firms (notebook 50) or 100, the average firm (split: average)."""
    if split == "median":
        top, right = present > present.median(), future > future.median()
    elif split == "average":
        top, right = present > 100, future > 100
    else:
        raise ValueError(f"quadrant.split must be median or average, not {split!r}")
    return pd.Series(np.select([right & top, top, right], QUADRANTS[:3], QUADRANTS[3]), index=present.index)


def advice(quad: pd.Series, large: set) -> pd.Series:
    """Notebook 50, 8.1: a Visionary small enough to buy is a possible acquisition target; a Visionary that is a
    large group, or a Challenger, a possible partner. Leaders and Niche players get no first advice."""
    big = quad.index.isin(list(large))
    return pd.Series(np.select([(quad == "Visionary") & ~big, (quad == "Visionary") | (quad == "Challenger")],
                               ["acquisition target?", "partner?"], ""), index=quad.index)


def stability(scores: pd.DataFrame, ranks: pd.DataFrame, future_table: pd.DataFrame) -> pd.DataFrame:
    """The quadrant of each firm in every pair (present setting, future setting): the present settings are the
    rankings of Step 3's robustness check, the future settings the aggregations and the rule-based score of
    Step 4. A median cut needs only the order, so the ranks are enough: above the median = rank < (n + 1) / 2."""
    n = len(scores)
    out = {}
    for p in ranks.columns:
        top = ranks[p].reindex(scores.index) < (n + 1) / 2
        for f in FUTURE_SETTINGS:
            if f not in future_table:
                continue
            x = future_table[f].reindex(scores.index).fillna(0)
            right = x > x.median()
            out[(p, f)] = pd.Series(np.select([right & top, top, right], QUADRANTS[:3], QUADRANTS[3]),
                                    index=scores.index)
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- 3. figure
def bubble_area(families, largest):
    """matplotlib's `s` is an area, so it is proportional to the families: twice the families, twice the area."""
    return 1500 * families / largest


def place_labels(ax, fig, points: list[tuple[float, float, float, str, dict]], cut: tuple[float, float]) -> None:
    """Labels at the edge of their bubble (x, y, radius in points), on the first side where they stay inside the
    frame and clear of the other labels, the bubbles and the two lines (cut); if there is none, on the right."""
    fig.canvas.draw()
    renderer, frame = fig.canvas.get_renderer(), ax.get_window_extent()
    px = fig.dpi / 72                                        # points -> pixels
    bubbles = []
    for x, y, r, _, _ in points:
        cx, cy = ax.transData.transform((x, y))
        bubbles.append(Bbox.from_extents(cx - r * px, cy - r * px, cx + r * px, cy + r * px))
    cx, cy = ax.transData.transform(cut)
    lines = [Bbox.from_extents(cx - 1, frame.y0, cx + 1, frame.y1), Bbox.from_extents(frame.x0, cy - 1, frame.x1, cy + 1)]
    placed = []
    for x, y, r, text, style in sorted(points, key=lambda p: -p[1]):
        d = r + 4
        for dx, dy, ha, va in [(d, 0, "left", "center"), (-d, 0, "right", "center"), (0, d, "center", "bottom"),
                               (0, -d, "center", "top"), (d, d, "left", "center"), (d, -d, "left", "center"),
                               (-d, d, "right", "center"), (-d, -d, "right", "center")]:
            t = ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, **style)
            box = t.get_window_extent(renderer)
            if (frame.x0 <= box.x0 and box.x1 <= frame.x1 and frame.y0 <= box.y0 and box.y1 <= frame.y1
                    and not any(box.overlaps(o) for o in placed + bubbles + lines)):
                placed.append(box)
                break
            t.remove()
        else:
            placed.append(ax.annotate(text, (x, y), xytext=(d, 0), textcoords="offset points", va="center", **style)
                          .get_window_extent(renderer))


def draw(table: pd.DataFrame, cfg=CONFIG, path: Path | None = None) -> None:
    """Notebook 50's draw_quadrant with the kickoff's bubbles: area = families, colour = first advice
    (orange = acquisition target?, blue = partner?), the recommended firm with an orange ring. A hatched bubble
    rests on few patents: 1-4 newest families (future) or under 10 families in Step 3's window (present)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x, y = table.future.astype(float), table.present.astype(float)
    if cfg["split"] == "median":
        xm, ym = x.median(), y.median()
    else:
        xm, ym = 100.0, 100.0
    fig, ax = plt.subplots(figsize=(11, 7.6))
    padx, pady = (x.max() - x.min()) * 0.12, (y.max() - y.min()) * 0.14
    ax.set_xlim(x.min() - padx, x.max() + 2 * padx)                # room for the labels on the right
    ax.set_ylim(y.min() - pady, y.max() + pady * 1.5)
    ax.axvline(xm, color=GREY, lw=0.8)
    ax.axhline(ym, color=GREY, lw=0.8)
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    for text, xx, yy, ha, va in [("Challengers", x0, y1, "left", "top"), ("Leaders", x1, y1, "right", "top"),
                                 ("Niche players", x0, y0, "left", "bottom"),
                                 ("Visionaries", x1, y0, "right", "bottom")]:
        ax.text(xx, yy, f" {text} ", ha=ha, va=va, fontsize=12, color=MID, weight="bold")
    colour = table.advice.map({"acquisition target?": ORANGE, "partner?": BLUE}).fillna(NAVY).replace("", NAVY)
    size = bubble_area(table.families, table.families.max())
    few = table.few_patents
    for f in table.index:
        ax.scatter(x[f], y[f], s=size[f], color=colour[f], alpha=0.35 if few[f] else 0.75, zorder=3,
                   edgecolor=colour[f], linewidth=1.2, hatch="///" if few[f] else None)
        if f == cfg["recommended"]:
            ax.scatter(x[f], y[f], s=size[f] * 1.6, facecolor="none", edgecolor=ORANGE, linewidth=2.5, zorder=4)
    points = []
    for f in table.index:
        label = cfg["short_names"].get(f, f.title())
        if table.advice[f]:
            label += f"\n{table.advice[f]}"
        if f == cfg["recommended"]:
            label = "★ " + label + " (recommended)"
        points.append((x[f], y[f], np.sqrt(size[f] / np.pi), label, dict(fontsize=8.5, color=colour[f], zorder=5,
                                                                     weight="bold" if f == cfg["recommended"] else "normal")))
    colours = [ax.scatter([], [], s=80, color=ORANGE, alpha=0.75, label="acquisition target?"),
               ax.scatter([], [], s=80, color=BLUE, alpha=0.75, label="partner? (Challenger, or a large Visionary)"),
               ax.scatter([], [], s=80, color=NAVY, alpha=0.75, label="no first advice"),
               ax.scatter([], [], s=80, color=NAVY, alpha=0.35, hatch="///", label="rests on few patents")]
    sizes = [ax.scatter([], [], s=bubble_area(k, table.families.max()), color=LIGHT, edgecolor=MID,
                        label=f"{k} families") for k in (10, 50, 150)]
    first = ax.legend(handles=colours, loc="upper left", bbox_to_anchor=(0, -0.09), ncol=4, frameon=False,
                      fontsize=8.5)
    ax.add_artist(first)
    ax.legend(handles=sizes, loc="upper left", bbox_to_anchor=(0, -0.15), ncol=3, frameon=False, fontsize=8.5,
              borderpad=1.2, columnspacing=3, handletextpad=1.5)
    cut = "median of the firms" if cfg["split"] == "median" else "100 = average firm"
    ax.set_xlabel(f"Completeness of vision · future score (Step 4, {cfg['future']}, {cfg['aggregation']})")
    ax.set_ylabel("Ability to execute · present score (Step 3)")
    ax.set_title(f"Magic Quadrant of utility-scale energy storage · lines: {cut} · bubbles: families "
                 f"{cfg['years'][0]}–{cfg['years'][1]}", loc="left", weight="bold", fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    place_labels(ax, fig, points, (xm, ym))                        # last: the positions are final only now
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(path, dpi=160)
    plt.close(fig)


def draw_deck(table: pd.DataFrame, cfg=CONFIG) -> None:
    """The same quadrant for the slide: drawn at its size there, so the text stays readable, without the advice
    under every name (the colour says it) and with plain axis names."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    x, y = table.future.astype(float), table.present.astype(float)
    xm, ym = (x.median(), y.median()) if cfg["split"] == "median" else (100.0, 100.0)
    fig, ax = plt.subplots(figsize=(5.7, 3.8))
    ax.set_xlim(-25, x.max() * 1.22)
    ax.set_ylim(y.min() - 20, y.max() + 24)
    ax.axvline(xm, color=GREY, lw=0.7)
    ax.axhline(ym, color=GREY, lw=0.7)
    for text, xx, yy, ha, va in [("Challengers", 0.01, 0.99, "left", "top"), ("Leaders", 0.99, 0.99, "right", "top"),
                                 ("Niche players", 0.01, 0.01, "left", "bottom"),
                                 ("Visionaries", 0.99, 0.01, "right", "bottom")]:
        ax.text(xx, yy, text, transform=ax.transAxes, ha=ha, va=va, fontsize=9, color=MID, weight="bold")
    colour = table.advice.map({"acquisition target?": ORANGE, "partner?": BLUE}).fillna(NAVY)
    size = bubble_area(table.families, table.families.max()) * 0.3
    points = []
    for f in table.index:
        few, best = table.few_patents[f], f == cfg["recommended"]
        ax.scatter(x[f], y[f], s=size[f], color=colour[f], alpha=0.35 if few else 0.75, zorder=3,
                   edgecolor=colour[f], linewidth=0.8, hatch="/////" if few else None)
        if best:
            ax.scatter(x[f], y[f], s=size[f] * 1.8, facecolor="none", edgecolor=ORANGE, linewidth=1.8, zorder=4)
        label = cfg["short_names"].get(f, f.title())
        points.append((x[f], y[f], np.sqrt(size[f] / np.pi) - 1, f"★ {label}" if best else label,
                       dict(fontsize=8.5, zorder=5, weight="bold" if best or colour[f] == ORANGE else "normal",
                            color="#A85200" if colour[f] == ORANGE else colour[f])))    # darker orange: readable text
    handles = [ax.scatter([], [], s=40, color=c, alpha=0.75, label=text)
               for c, text in [(ORANGE, "possible target"), (BLUE, "possible partner"), (NAVY, "no first advice")]]
    handles.append(ax.scatter([], [], s=40, color=NAVY, alpha=0.35, hatch="/////", label="few patents"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.46, -0.1), ncol=4, frameon=False, fontsize=8,
              handletextpad=0.1, columnspacing=1.0)
    ax.set_xlabel("Promise of the new inventions (future score) →", fontsize=8.5)
    ax.set_ylabel("Strength today (present score) →", fontsize=8.5)
    ax.set_xticks([])                                              # only the position counts; scores: quadrant.csv
    ax.set_yticks([])
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(pad=0.3)
    place_labels(ax, fig, points, (xm, ym))
    path = Path(cfg["figure"])
    path = path.with_name(path.stem + "_deck.png")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=300)
    plt.close(fig)
    print(f"Figure saved to {path}")


# --------------------------------------------------------------------------- main
def main(cfg=CONFIG) -> pd.DataFrame:
    scores = load_scores(cfg)
    families = families_per_firm(scores.index, cfg)
    scores["families"] = families if families is not None else scores.past_families
    print(f"{len(scores)} firms · bubbles: families {cfg['years'][0]}-{cfg['years'][1]}"
          + ("" if families is not None else " (no Step 4 cache: Step 3's window only)"))
    scores["quadrant"] = quadrant(scores.present, scores.future, cfg["split"])
    scores["large"] = scores.index.isin(list(cfg["large_groups"]))
    scores["advice"] = advice(scores.quadrant, cfg["large_groups"])
    scores["few_patents"] = (scores.newest_families.between(1, cfg["min_newest"] - 1)    # 0 = stopped filing: known
                             | (scores.past_families < cfg["min_past"]))

    ranks = pd.read_csv(cfg["robustness_csv"], index_col="firm") if Path(cfg["robustness_csv"]).exists() else \
        scores.present.rank(ascending=False).to_frame("ours")
    settings = stability(scores, ranks, pd.read_csv(cfg["future_csv"], index_col="firm"))
    same = settings.eq(scores.quadrant, axis=0)
    scores["stability"] = same.mean(axis=1)
    scores["other_quadrant"] = settings.where(~same).apply(
        lambda r: r.value_counts().idxmax() if r.notna().any() else "", axis=1)
    print(f"Stability: {settings.shape[1]} settings = {ranks.shape[1]} present (Step 3 robustness) x "
          f"{settings.shape[1] // ranks.shape[1]} future (Step 4 aggregations, rule-based)")

    order = scores.quadrant.map({q: i for i, q in enumerate(QUADRANTS)})
    table = scores.assign(_o=order).sort_values(["_o", "future"], ascending=[True, False]).drop(columns="_o")
    print("\nMagic Quadrant (cut: %s):" % cfg["split"])
    print(table[["present", "future", "families", "newest_families", "past_families", "quadrant", "advice",
                 "stability", "other_quadrant", "few_patents"]].round(2).to_string())
    print(f"\nRank correlation present vs future (Spearman): {table.present.corr(table.future, method='spearman'):.2f}")
    if cfg["recommended"] and cfg["recommended"] not in table.index:
        print(f"WARNING: recommendation.firm {cfg['recommended']!r} is not on the quadrant")

    path = Path(cfg["output_csv"])
    path.parent.mkdir(parents=True, exist_ok=True)
    table.round(4).to_csv(path)
    settings.set_axis([f"{p} | {f}" for p, f in settings.columns], axis=1).to_csv(
        path.with_name(path.stem + "_stability.csv"))
    draw(table, cfg, cfg["figure"])
    draw_deck(table, cfg)
    print(f"\nSaved: {path}, {path.stem}_stability.csv, {cfg['figure']}")
    return table


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Step 5 · Magic Quadrant. Parameters from config/sector.yaml.")
    parser.add_argument("--config", default=CONFIG_PATH)
    parser.add_argument("--plot", action="store_true", help="only redraw the slide-sized figure from quadrant.csv")
    args = parser.parse_args()
    cfg = build_config(args.config)
    if args.plot:
        draw_deck(pd.read_csv(cfg["output_csv"], index_col="firm").fillna({"advice": ""}), cfg)
    else:
        main(cfg)
