# Technical appendix · Step 5 · Magic Quadrant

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
| Cut (`split`) | median of the 17 firms | notebook 8 | same | with relative scores, 100 is the average firm and the average is pulled by extremes (Midea 33, Panasonic 150 on the present axis): the median puts half the firms on each side. With 17 firms, one firm is the median of each axis and counts as not above it (Kyocera on present, Toshiba on future). `average` is in the config |
| Firms | the 17 of Steps 3 and 4 | notebook: the same firms on both axes | same | Step 5 stops if the two steps do not score the same firms |
| First advice | target = Visionary not large; partner = Challenger or large Visionary | notebook 8.1 | same | Leaders and Niche players get none: notebook 8.1 gives none, and Step 6 argues each case |
| Large groups (`large_groups`) | Step 3's 10 incumbents; CATL, Delta, Midea, Huawei (worth more than half of Enel) | notebook: `LARGE`, the groups too large for the client to buy | same rule, our firms | see below |
| Bubble size | families 2010–2025, inventions, companies | kickoff: "bubble size = number of families"; notebook: no bubbles | added | 2010 is the start of Step 3's window, 2025 the last newest year of Step 4: the period both axes read. Step 3's window alone would make the Visionaries tiny (CATL 3 families in 2010–18, 172 in 2010–25) |
| Few patents (hatched) | 1–4 newest families, or fewer than 10 families in Step 3's window | lecture: about 5 new families; Step 3 `min_families` 10 | same thresholds | General Electric's future score rests on 1 family, Gotion's present score on 1. A firm with 0 newest families is not hatched: it stopped filing, which is known |
| Stability | 9 × 6 settings | – | added | the quadrant inherits the uncertainty of both scores: a firm that changes quadrant in half the settings is not a firm to build a recommendation on. A median cut needs only the order, so Step 3's robustness ranks are enough |
| Client | Enel not drawn | notebook: the client is on the quadrant | differs | Enel has 6 families in V6 (Enel X North America 4, Enel Produzione 1, Enel Ingegneria e Ricerca 1): too few to score |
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
- **Size is not the only hurdle.** Sungrow, Gotion and the Goldwind group are all listed in Shenzhen: a foreign takeover needs Chinese approval, and Volkswagen's stake in Gotion shows that a large minority stake is the realistic form. Step 6 weighs this.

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

Steps 3 (run 9) and 4 (run 8), cut at the medians (present 106.8, future 100.4). Families = 2010–2025. † = rests on few patents (hatched).

| Quadrant | Firm | Present | Future | Families | First advice | Stability | Otherwise |
|---|---|---:|---:|---:|---|---:|---|
| Leader | General Electric † | 121 | 160 | 74 |  | 83 % | Challenger |
| Leader | Delta Electronics † | 110 | 140 | 45 |  | 67 % | Visionary |
| Challenger | Toshiba | 121 | 100 | 87 | partner? | 100 % |  |
| Challenger | Samsung SDI | 136 | 74 | 60 | partner? | 83 % | Leader |
| Challenger | Hitachi | 115 | 72 | 115 | partner? | 46 % | Niche player |
| Challenger | Panasonic | 150 | 70 | 139 | partner? | 100 % |  |
| Challenger | NEC | 120 | 0 | 77 | partner? | 67 % | Niche player |
| Challenger | LSIS | 117 | 0 | 77 | partner? | 67 % | Niche player |
| Visionary | CATL † | 84 | 174 | 172 | partner? (large) | 89 % | Leader |
| Visionary | Sungrow | 101 | 171 | 197 | **acquisition target?** | 46 % | Leader |
| Visionary | Gotion (Hefei Guoxuan) † | 34 | 155 | 30 | **acquisition target?** | 100 % |  |
| Visionary | Huawei † | 97 | 149 | 65 | partner? (large) | 46 % | Leader |
| Visionary | Midea † | 33 | 145 | 33 | partner? (large) | 100 % |  |
| Visionary | Goldwind (Beijing Goldwind) † | 60 | 137 | 13 | **acquisition target?** | 83 % | Niche player |
| Niche player | Siemens | 100 | 92 | 115 |  | 52 % | Visionary |
| Niche player | Kyocera † | 107 | 61 | 58 |  | 78 % | Challenger |
| Niche player | Sanyo Electric | 95 | 0 | 59 |  | 100 % |  |

- **Present and future point in opposite directions** (Spearman −0.39).
  - The incumbents of 2010–18 are on the left: Panasonic, Samsung SDI, Toshiba, NEC, LSIS, Hitachi, Sanyo.
  - The private Chinese firms are on the right. They were small then and lead the newest filings now.
  - Part of this is selection: the 7 private firms joined the list because of their future score, so they had to land on the right.
- **Three acquisition targets: Sungrow, Gotion and Goldwind.**
  - **Sungrow** has by far the most evidence: 197 families and 90 newest ones, neither axis hatched. It sits just under the present median (101 against 107), so it is a Visionary in 46 % of the settings and a Leader in 37 %. It is on the right side in 45 of 54; the 9 exceptions are all the rule-based future score.
  - **Gotion** is a Visionary in all 54 settings. But its present score rests on 1 family in 2010–18, and its future score on 27 newest families. The stability says that its place does not depend on the settings, not that there is much evidence for it.
  - **Goldwind** is the weakest of the three: 13 families in all, 6 newest and 1 in 2010–18.
- **The large Visionaries** (CATL, Huawei, Midea) are possible partners. Huawei is as close to the line as Sungrow (46 %).
- **Fragile positions:**
  - **Hitachi** (46 %) and **Siemens** (52 %) change quadrant in about half the settings.
  - **General Electric** leads on a single newest family, **Delta** on 4 families in 2010–18 (both hatched): neither Leader is solid.
  - Step 6 should not build on these firms.
- **NEC and LSIS are Challengers without newest filings.** A partner for storage needs current technology, so their "partner?" is weak (Step 6).
- **The list of firms moves the lines.** Going from 14 to 17 firms changed the quadrant of 3 firms (Hitachi: Niche player → Challenger; Siemens: Visionary → Niche player; Toshiba: Leader → Challenger) and lowered Sungrow's stability from 67 to 46 %. Sungrow and Gotion were Visionaries with every list.

![Magic Quadrant](../outputs/figures/step5_magic_quadrant.png)

## Outputs

- `quadrant.csv`, one row per firm:
  - `present`, `future`
  - `families` (2010–2025), `newest_families`, `past_families`
  - `quadrant`, `large`, `advice`
  - `few_patents`, `stability`, `other_quadrant`
- `quadrant_stability.csv`: the quadrant of each firm in each of the 54 settings (`present setting | future setting`).
- `step5_magic_quadrant.png`: the figure for the deck.

## Limitations

- **A median cut always fills the quadrants.** Half the firms are above each line by construction. Positions say "better than the other firms scored", not "good".
- **The firms are a selection.** The 17 are Step 3's 10 largest and the private Step 4 candidates with families in 2010–18. The median depends on this list (last point of the results). Wanbang, Ginlong and Anhui Yousai have strong newest filings but no family before 2019, so they cannot be placed.
- **Large or not is a judgement.** It is based on market value in 2026, not on patents. With "a third of Enel is too large", Sungrow would be a partner instead.
- **Few patents.** Hatched positions rest on 1–4 families on one axis.

## How to run

From `final/`, after Steps 3 and 4 (on TIP or locally, with their outputs in `outputs/tables/`):

```
python src/05_quadrant.py
```
