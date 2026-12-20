# Technical appendix · Step 5 · Magic Quadrant

> **Final results, locked 2026-12-15:** `results/` (what each file holds: `results/README.md`).

Code `src/05_quadrant.py` · Parameters `config/sector.yaml` (sections `quadrant`, `recommendation`) · Input `outputs/tables/present_scores.csv`, `_robustness.csv` (Step 3), `future_scores.csv` and the Step 4 cache (`step4_families.csv`, `step4_family_firms.csv`) · Output `outputs/tables/quadrant.csv`, `quadrant_stability.csv`, `outputs/figures/step5_magic_quadrant.png`

The quadrant is the centrepiece of the deck. It places the scored firms on two axes:
- **Ability to execute** (y): the present score of Step 3.
- **Completeness of vision** (x): the future score of Step 4.

The method is Gartner's Magic Quadrant with patent indicators in place of analyst judgement (kickoff; Brockhoff, 1992; Ernst, 1998), drawn as in notebook 50, section 8. No PATSTAT query: the step reads only the outputs of Steps 3 and 4, so it runs anywhere.

## How it works

1. **Firms.** The firms scored by both Steps 3 and 4: Step 3's 10 largest and the private firms added from Step 4's candidates.
2. **Quadrants.** Both axes are cut at the median of the firms:
   - **Leader:** above both lines.
   - **Challenger:** above on present only.
   - **Visionary:** above on future only.
   - **Niche player:** below both.
3. **First advice** (notebook 50, 8.1):
   - A Visionary small enough for Enel to buy is a possible **acquisition target**.
   - A Visionary that is a large group, or a Challenger, is a possible **partner**.
   - The decision, with its arguments, is Step 6.
4. **Stability.** The quadrant of every firm is recomputed with every other present score of Step 3 and every other future score of Step 4:
   - 9 present settings: Step 3's robustness check.
   - 6 future settings: the 5 aggregations and the rule-based score.
   - Stability is the share of the 54 settings that give the same quadrant.
5. **Figure.**
   - Bubble area = the firm's families 2010–2025.
   - Colour = the first advice.
   - Hatched = the position rests on few patents.
   - The firm recommended in Step 6 gets an orange ring.

## Every choice, and why

**Rule:** we do what notebook 50 or the kickoff does, unless our data give a reason. The script prints that data.

| Choice | Value | Normal way | Same? | Why |
|---|---|---|---|---|
| Axes | x = future score (prediction-based, top 3), y = present score | notebook 8, kickoff (Gartner) | same | the x-axis is chosen in Step 4 (`future_score.future`) |
| Cut (`split`) | median of the 18 firms | notebook 8 | same | with relative scores, 100 is the average firm and the average is pulled by extremes (Midea 34, Panasonic 154 on the present axis): the median puts half the firms on each side. With 18 firms, each line lies halfway between the 9th and the 10th firm: Kyocera and Siemens on present, NIO and Toshiba on future. `average` is in the config |
| Firms | the 18 of Steps 3 and 4 | notebook: the same firms on both axes | same | Step 5 stops if the two steps do not score the same firms |
| First advice | target = Visionary not large; partner = Challenger or large Visionary | notebook 8.1 | same | Leaders and Niche players get none: notebook 8.1 gives none, and Step 6 argues each case |
| Large groups (`large_groups`) | Step 3's 10 incumbents; CATL, Delta, Midea, Huawei (worth more than half of Enel) | notebook: `LARGE`, the groups too large for the client to buy | same rule, our firms | see below |
| Bubble size | families 2010–2025, inventions, companies | kickoff: "bubble size = number of families"; notebook: no bubbles | added | 2010 is the start of Step 3's window, 2025 the last newest year of Step 4: the period both axes read. Step 3's window alone would make the Visionaries tiny (CATL 3 families in 2010–18, 172 in 2010–25) |
| Few patents (hatched) | 1–4 newest families, or fewer than 10 families in Step 3's window | lecture: about 5 new families; Step 3 `min_families` 10 | same thresholds | General Electric's future score rests on 1 family, Gotion's present score on 1. A firm with 0 newest families is not hatched: it stopped filing, which is known |
| Stability | 9 × 6 settings | – | added | the quadrant inherits the uncertainty of both scores: a firm that changes quadrant in half the settings is not a firm to build a recommendation on. A median cut needs only the order, so Step 3's robustness ranks are enough |
| Client | Enel not drawn | notebook: the client is on the quadrant | differs | Enel has 5 families in V6 (Enel X North America 4, Enel Produzione 1, Enel Ingegneria e Ricerca 1; co-owned families counted once): too few to score |
| Recommended firm (`recommendation.firm`) | orange ring and star | kickoff: "orange = recommended firm" | same | set in Step 6; orange fill stays the notebook's colour for acquisition targets |

**Large groups.** Notebook 50 calls a firm large when the client could not buy it. Our rule: a firm worth more than half of Enel (about USD 110 bn in mid-2026). Buying a firm close to your own size is a merger, not a takeover. A firm a third of Enel's size is a large deal but a possible one: Enel bought Endesa for about EUR 40 bn in 2007.
- **The 10 incumbents of Step 3** are conglomerates with a storage business. Sanyo belongs to Panasonic, and LSIS to LS Group.
- **CATL** is worth about USD 250 bn, more than Enel.
- **Delta Electronics** is worth about USD 130 bn.
- **Midea** is worth about USD 90–97 bn, close to Enel.
- **Huawei** is not listed and is owned by its employees; its revenue alone is about USD 120 bn a year.
- **Sungrow is not large:** about USD 32 bn, a third of Enel.
- **Goldwind is not large:** about USD 10–15 bn (the group; Beijing Goldwind is its subsidiary in V6).
- **NIO is not large:** about USD 7 bn.
- **Gotion is not large:** about CNY 70 bn (roughly USD 10 bn). Volkswagen is its largest shareholder, with about a fifth after selling 5.3 % in 2026.
- **Size is not the only hurdle.** Sungrow, Gotion and the Goldwind group are listed in Shenzhen, NIO in New York, Hong Kong and Singapore: a foreign takeover of a Chinese firm needs Chinese approval, and Volkswagen's stake in Gotion shows that a large minority stake is the realistic form. Step 6 weighs this.

**Update 2026-12-15:** the values above are from mid-2026 and have fallen since. In December 2026: Enel 106, CATL 142, Midea 106, Delta 72, Sungrow 21, NIO 6.6 and Gotion 6.0 billion USD. The limit is now about 53 billion and no firm changes side, so the results are the same. The appendix (`docs/appendix/08_magic_quadrant.md`) quotes the December values.

Sources (market values change daily; the order of magnitude is what matters):
- [Enel](https://companiesmarketcap.com/enel/marketcap/)
- [CATL](https://carnewschina.com/2026/04/16/catls-market-cap-exceeds-2-trillion-yuan-290-billion-usd-hits-record-high/) and [CATL later in 2026](https://companiesmarketcap.com/catl/marketcap/)
- [Delta Electronics](https://companiesmarketcap.com/delta-electronics/marketcap/)
- [Midea](https://companiesmarketcap.com/midea/marketcap/)
- [Sungrow](https://companiesmarketcap.com/sungrow-power-supply/marketcap/)
- [Goldwind](https://stockanalysis.com/quote/she/002202/) and [its shareholders](https://filingreader.com/news-wire/shenzhen/2025-05-19/goldwind-tech-reveals-top-shareholders-amid-buyback-plan)
- [NIO](https://stockanalysis.com/stocks/nio/market-cap/)
- [Gotion](https://stockanalysis.com/quote/she/002074/market-cap/) and [Volkswagen's stake](https://live.euronext.com/en/financial-news/volkswagen-gotion-deepen-battery-ties-europe-vw-sells-53-stake)

## Results

Final run of Steps 3, 4 and 5 (2026-12-15), cut at the medians (present 105.9, future 115.0). Families = 2010–2025. † = rests on few patents (hatched).

| Quadrant | Firm | Present | Future | Families | First advice | Stability | Otherwise |
|---|---|---:|---:|---:|---|---:|---|
| Leader | General Electric † | 124 | 157 | 74 |  | 83 % | Challenger |
| Leader | Delta Electronics † | 112 | 137 | 45 |  | 67 % | Visionary |
| Challenger | Toshiba | 123 | 99 | 87 | partner? | 100 % |  |
| Challenger | Samsung SDI | 139 | 73 | 60 | partner? | 83 % | Leader |
| Challenger | Hitachi | 118 | 70 | 115 | partner? | 56 % | Niche player |
| Challenger | Panasonic | 154 | 68 | 139 | partner? | 83 % | Leader |
| Challenger | Kyocera † | 109 | 60 | 58 | partner? | 67 % | Niche player |
| Challenger | NEC | 123 | 0 | 77 | partner? | 78 % | Niche player |
| Challenger | LSIS | 121 | 0 | 77 | partner? | 67 % | Niche player |
| Visionary | CATL † | 85 | 171 | 172 | partner? (large) | 89 % | Leader |
| Visionary | Sungrow | 102 | 168 | 197 | **acquisition target?** | 37 % | Leader |
| Visionary | Gotion (Hefei Guoxuan) † | 34 | 152 | 30 | **acquisition target?** | 100 % |  |
| Visionary | Huawei † | 98 | 146 | 65 | partner? (large) | 46 % | Leader |
| Visionary | Midea † | 34 | 143 | 33 | partner? (large) | 100 % |  |
| Visionary | Goldwind (Beijing Goldwind) † | 61 | 134 | 13 | **acquisition target?** | 83 % | Niche player |
| Visionary | NIO † | 64 | 131 | 9 | **acquisition target?** | 83 % | Niche player |
| Niche player | Siemens | 103 | 90 | 115 |  | 44 % | Visionary |
| Niche player | Sanyo Electric | 97 | 0 | 59 |  | 89 % | Challenger |

- **Present and future point in opposite directions** (Spearman −0.42).
  - The incumbents of 2010–18 are on the left: Panasonic, Samsung SDI, Toshiba, NEC, LSIS, Hitachi, Kyocera, Siemens, Sanyo.
  - The private Chinese firms are on the right. They were small then and lead the newest filings now.
  - Part of this is selection: the 8 private firms joined the list because of their future score, so they had to land on the right.
- **Four acquisition targets: Sungrow, Gotion, Goldwind and NIO.**
  - **Sungrow** has by far the most evidence: 197 families and 90 newest ones, neither axis hatched. Its future is solid: it is on the right side in 45 of the 54 settings, and the 9 exceptions are all the rule-based future score. Its present is average (102, the line is at 106), so the settings split between Visionary (37 %) and Leader (46 %): the settings that count volume less (without volume, log volume, RRF, "impact first") and the one without globalization make it a Leader. With our settings it is a Visionary. Step 6 can rest on "strong future", not on "weak present".
  - **Gotion** is a Visionary in all 54 settings. But its present score rests on 1 family in 2010–18, and its future score on 27 newest families. The stability says that its place does not depend on the settings, not that there is much evidence for it.
  - **Goldwind and NIO** are the weakest: 13 and 9 families in all, 6 newest each, 1 and 3 in 2010–18. NIO is also the first firm right of the future line.
- **The large Visionaries** (CATL, Huawei, Midea) are possible partners. Huawei, like Sungrow, is close to the present line (46 %).
- **Fragile positions:**
  - **Siemens** (44 %) and **Hitachi** (56 %) change quadrant in about half the settings.
  - **General Electric** leads on a single newest family, **Delta** on 4 families in 2010–18 (both hatched): neither Leader is solid.
  - Step 6 should not build on these firms.
- **NEC and LSIS are Challengers without newest filings, Kyocera has 3.** A partner for storage needs current technology, so their "partner?" is weak (Step 6).
- **The list of firms moves the lines.**
  - Leaving out any one of the 18 firms changes at most the quadrant of Kyocera and of NIO (both to Niche player), never that of another firm.
  - Adding NIO, the last firm to join, changed only Kyocera (Niche player → Challenger).
  - Sungrow and Gotion were Visionaries with every list we ran.

![Magic Quadrant](../results/step5_magic_quadrant.png)

## Outputs

- `quadrant.csv`, one row per firm:
  - `present`, `future`
  - `families` (2010–2025), `newest_families`, `past_families`
  - `quadrant`, `large`, `advice`
  - `few_patents`, `stability`, `other_quadrant`
- `quadrant_stability.csv`: the quadrant of each firm in each of the 54 settings (`present setting | future setting`).
- `step5_magic_quadrant.png`: the full figure, with the advice under every name.
- `step5_magic_quadrant_deck.png`: the same quadrant at slide size, for the deck. `--plot` redraws it from the saved `quadrant.csv`.

## Limitations

- **A median cut always fills the quadrants.** Half the firms are above each line by construction. Positions say "better than the other firms scored", not "good".
- **The firms are a selection.** The 18 are Step 3's 10 largest and the private Step 4 candidates with families in 2010–18. The median depends on this list (last point of the results). Wanbang, Ginlong and Anhui Yousai have strong newest filings but no family before 2019, so they cannot be placed.
- **Large or not is a judgement.** It is based on market value in 2026, not on patents. With "a third of Enel is too large", Sungrow would be a partner instead.
- **Few patents.** Hatched positions rest on 1–4 families on one axis.

## How to run

From the top folder of the repo, after Steps 3 and 4 (on TIP or locally, with their outputs in `outputs/tables/`):

```
python src/05_quadrant.py
```
