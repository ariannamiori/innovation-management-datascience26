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
| Cut (`split`) | median of the 14 firms | notebook 8 | same | with relative scores, 100 is the average firm and the average is pulled by extremes (Gotion 32, CATL 192): the median puts half the firms on each side. `average` is in the config |
| Firms | the 14 of Steps 3 and 4 | notebook: the same firms on both axes | same | Step 5 stops if the two steps do not score the same firms |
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
- **Gotion is not large:** about CNY 70 bn (roughly USD 10 bn). Volkswagen is its largest shareholder, with about a fifth after selling 5.3 % in 2026.
- **Size is not the only hurdle.** Both are listed in Shenzhen: a foreign takeover needs Chinese approval, and Volkswagen's stake in Gotion shows that a large minority stake is the realistic form. Step 6 weighs this.

Sources (market values change daily; the order of magnitude is what matters):
- [Enel](https://companiesmarketcap.com/enel/marketcap/)
- [CATL](https://carnewschina.com/2026/04/16/catls-market-cap-exceeds-2-trillion-yuan-290-billion-usd-hits-record-high/) and [CATL later in 2026](https://companiesmarketcap.com/catl/marketcap/)
- [Delta Electronics](https://companiesmarketcap.com/delta-electronics/marketcap/)
- [Midea](https://companiesmarketcap.com/midea/marketcap/)
- [Sungrow](https://companiesmarketcap.com/sungrow-power-supply/marketcap/)
- [Gotion](https://stockanalysis.com/quote/she/002074/market-cap/) and [Volkswagen's stake](https://live.euronext.com/en/financial-news/volkswagen-gotion-deepen-battery-ties-europe-vw-sells-53-stake)

## Results

Steps 3 (run 7) and 4 (run 5, with text novelty), cut at the medians (present 105.7, future 91.6). Families = 2010–2025.

| Quadrant | Firm | Present | Future | Families | First advice | Stability | Otherwise |
|---|---|---:|---:|---:|---|---:|---|
| Leader | General Electric | 112 | 177 | 74 | | 83 % | Challenger |
| Leader | Delta Electronics | 106 | 154 | 45 | | 56 % | Visionary |
| Leader | Toshiba | 112 | 111 | 87 | | 50 % | Challenger |
| Challenger | Panasonic | 137 | 77 | 139 | partner? | 83 % | Leader |
| Challenger | Samsung SDI | 127 | 82 | 60 | partner? | 83 % | Leader |
| Challenger | NEC | 109 | 0 | 77 | partner? | 67 % | Niche player |
| Challenger | LSIS | 107 | 0 | 77 | partner? | 67 % | Niche player |
| Visionary | CATL | 80 | 192 | 172 | partner? (large) | 89 % | Leader |
| Visionary | Sungrow | 96 | 188 | 197 | **acquisition target?** | 67 % | Leader |
| Visionary | Gotion (Hefei Guoxuan) | 32 | 171 | 30 | **acquisition target?** | 100 % | |
| Visionary | Siemens | 91 | 101 | 115 | partner? (large) | 67 % | Niche player |
| Niche player | Hitachi | 105 | 79 | 115 | | 46 % | Challenger |
| Niche player | Kyocera | 100 | 68 | 58 | | 65 % | Challenger |
| Niche player | Sanyo Electric | 86 | 0 | 59 | | 100 % | |

- **Text novelty in Step 4 (run 5) changes no quadrant and no advice.** Only Siemens (83 → 67 %) and Kyocera (78 → 65 %) are a little less stable.
- **Present and future point in opposite directions** (Spearman −0.25).
  - The incumbents of 2010–18 are on the left: Panasonic, Samsung SDI, NEC, LSIS, Sanyo.
  - The private Chinese firms are on the right: CATL, Sungrow, Gotion. They were small then and lead the newest filings now.
- **The Visionaries are the story of the sector.**
  - CATL and Sungrow have the largest portfolios of 2010–2025 (172 and 197 families), almost all filed since 2019.
  - In 2 of 3 settings or more they stay Visionaries, otherwise they become Leaders.
  - CATL is too large for Enel to buy (partner?).
- **Two acquisition targets: Sungrow and Gotion.**
  - **Sungrow** has the stronger evidence: 197 families and 90 newest ones, neither axis hatched. It is a Visionary in 67 % of the settings, a Leader otherwise.
  - **Gotion** is the most stable firm on the quadrant, a Visionary in all 54 settings. But its present score rests on 1 family in 2010–18 (hatched), and its future score on 27 newest families.
- **Fragile positions:**
  - **Hitachi** (46 %) sits on the present median.
  - **Toshiba** (50 %) and **Delta** (56 %) change quadrant in about half the settings.
  - **General Electric** leads on a single newest family (hatched).
  - Step 6 should not build on these firms.
- **NEC and LSIS are Challengers without newest filings.** A partner for storage needs current technology, so their "partner?" is weak (Step 6).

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
- **The firms are a selection.** The 14 are Step 3's 10 largest and the private Step 4 candidates with families in 2010–18. Wanbang, Ginlong and Anhui Yousai have strong newest filings but no family before 2019, so they cannot be placed.
- **Large or not is a judgement.** It is based on market value in 2026, not on patents. With "a third of Enel is too large", Sungrow would be a partner instead.
- **Few patents.** Hatched positions rest on 1–4 families on one axis.

## How to run

From `final/`, after Steps 3 and 4 (on TIP or locally, with their outputs in `outputs/tables/`):

```
python src/05_quadrant.py
```
