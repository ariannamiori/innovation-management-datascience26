### **6. Present score of firms**

**Purpose of the present score**

The present score measures how strong the patent portfolio of each firm is today. It relies only on events that have already occurred, namely the patents filed, the citations received, the decisions of patent offices and the countries in which protection was sought.

The score forms the vertical axis of the Magic Quadrant, which represents the ability to execute.

Counting patents alone would not be sufficient, since a firm can file many patents of limited importance. We therefore combined four dimensions, following the approach presented in the course (Tutorial 4), which is based on the criteria of the Clarivate Top 100 Global Innovators ranking.

| Indicator | Question answered | Main reference |
| --- | --- | --- |
| Volume | How much does the firm invent in this field? | [Ernst (1998)](https://doi.org/10.1016/S0923-4748(98)00018-6) |
| Influence | Do later inventions build on its patents? | [Hall, Jaffe & Trajtenberg (2001)](https://www.nber.org/papers/w8498) |
| Success | Do patent offices grant its applications? | [Guellec & van Pottelsberghe (2000)](https://doi.org/10.1016/S0165-1765(00)00265-2) |
| Globalisation | In how many countries does it seek protection? | [Harhoff, Scherer & Vopel (2003)](https://doi.org/10.1016/S0048-7333(02)00124-5) |

**Data used**

For the 28,388 families of the final dataset, we retrieved from PATSTAT all member applications, their CPC codes, their applicants and the citations received from other families. Applicant names were assigned to firms through the harmonisation procedure described in Section 4.

We applied three restrictions to the retrieved applications:

- **Inventions only.** We removed 2,331 applications that PATSTAT does not classify as patents of invention, mainly utility models. In China, a utility model [can be granted after a preliminary examination](https://english.cnipa.gov.cn/art/2013/1/5/art_1340_81044.html), without the full examination required for an invention patent. In our dataset, 99% of these applications are granted, compared with 38% of invention patents, many of which are recent and still pending. Including them would have artificially increased the success of the firms that use them.
- **National applications only.** For the success and globalisation indicators, we excluded international (PCT) applications, which do not provide protection by themselves, and translations of European patents, which would count the same decision twice.
- **Companies only.** We considered only applicants classified by PATSTAT exclusively as `COMPANY`.

**Selection of the time window**

Recent patents have had less time to be granted and cited. Including them would make firms with young portfolios appear weaker only because of their age.

We therefore examined, for each priority year, the share of applications already granted and the share of families with five complete years of citations.

| Priority year | Families | Applications granted | Families with a complete citation window |
| --- | --- | --- | --- |
| 2015 | 430 | 67% | 100% |
| 2016 | 626 | 62% | 100% |
| 2017 | 762 | 60% | 99% |
| 2018 | 932 | 60% | 99% |
| 2019 | 1,168 | 57% | 81% |
| 2020 | 1,456 | 56% | 45% |
| 2021 | 2,021 | 52% | 0% |

Both measures decrease from 2019 onwards, so we selected 2018 as the final year. We selected 2010 as the starting year because the field was still very small before, with no more than 133 families in any earlier year.

The resulting window, 2010–2018, contains 4,142 patent families.

**Exclusion of state-owned firms and universities**

The analysis aims to identify firms that Enel could acquire or partner with. Following the guidance received during the course, we therefore excluded universities and state-owned firms.

PATSTAT does not indicate who owns a company. For example, State Grid and Panasonic are both classified as `COMPANY`. We identified state-owned firms through two rules:

- The harmonised name contains one of 14 expressions typical of state groups, such as `STATE GRID`, `POWER GRID` or `THREE GORGES`.
- The firm belongs to a list of 38 state-owned firms whose name does not reveal their owner, such as NARI, Xuji and Korea Electric Power. We recorded the owner of each firm in the list.

This excluded 51 firms with a total of 621 families in the window. The largest were State Grid (384 families), NARI (34), Korea Electric Power (31) and Xuji (28). Only State Grid would otherwise have been among the ten largest firms.

The excluded firms were not removed from the field itself. Their families still count in the total number of families and in the citation averages used below.

**Selection of the firms to score**

We first selected the ten largest remaining firms in the window, all of which have at least 42 families.

However, this selection produced an important coverage problem. None of the ten firms was Chinese, because the largest Chinese applicants of this period are state-owned and the private ones grew later. For example, CATL has 3 families in 2010–2018 and 170 from 2019 onwards, while Sungrow has 18 and 182. A selection based only on the past would have ignored the firms that are currently most active.

We therefore added the private firms found among the 15 highest-ranked recent portfolios of the future score, considering both the first and the final version of that model. This provided 11 additional candidates. Three of them (Wanbang, Ginlong and Anhui Yousai) have no family in 2010–2018 and could not be scored.

The final selection therefore contains 18 firms: the ten largest and eight recently growing ones.

**Volume**

Volume measures the weight of a firm in the field:

$$
Volume_f=\frac{n_f}{N}
$$

Where:

- $n_f$ represents the number of families of firm $f$ in the window.
- $N$ represents all families in the window, including those of excluded firms, universities and individuals.

A family owned by several firms was counted once for each of them.

**Influence**

Influence measures how often later inventions cite the families of a firm. We counted the distinct families citing each family within five years of its first publication, so that older and younger families had the same time to be cited. Citations from a family to itself were excluded.

A raw count would still be misleading, because citation habits differ between years and technologies. Following the fixed-effects approach of [Hall, Jaffe & Trajtenberg (2001)](https://www.nber.org/papers/w8498), we divided the citations of each family by the average of comparable families:

$$
Influence_f=\frac{1}{m_f}\sum_{i=1}^{m_f}\frac{c_i}{\bar{c}_{g(i)}}
$$

Where:

- $c_i$ represents the citations received by family $i$ within five years.
- $\bar{c}_{g(i)}$ represents the average citations of all families with the same priority year and the same main CPC subclass.
- $m_f$ represents the number of families of firm $f$ with a complete citation window.

A value of 1 means that the families of the firm are cited as often as comparable families, while a value of 2 means twice as often.

The main CPC subclass is the most frequent one within the family. We ignored the `Y` section, because `Y02E` is assigned to most families in our field and therefore does not distinguish between technologies.

When a comparison group contained fewer than ten families, we used the average of the priority year instead. Otherwise, a family alone in its group would always obtain a value of 1. This concerned 368 of the 4,125 families with a complete citation window (8.9%).

**Success**

Success measures the share of applications that were granted:

$$
Success_f=\frac{\text{National applications of firm } f \text{ granted}}{\text{National applications of firm } f \text{ filed}}
$$

We considered the applications of all national offices. Restricting the indicator to the European Patent Office would have provided a single standard for all firms, but only 8% of the families in our dataset include a European application, while 77% were filed only in China.

**Globalisation**

Globalisation measures the geographical breadth of protection:

$$
Globalisation_f=\frac{1}{n_f}\sum_{i=1}^{n_f}o_i
$$

Where $o_i$ represents the number of national offices in which family $i$ was filed.

Filing in additional countries is costly. A larger number of offices therefore suggests that the firm expects the invention to be valuable in several markets. [Harhoff, Scherer & Vopel (2003)](https://doi.org/10.1016/S0048-7333(02)00124-5) use the same measure as an indicator of patent value.

**Combination into one score**

The four indicators are expressed in different units. We therefore divided each indicator by its average across the 18 firms and combined the results:

$$
Present\ score_f=100\cdot\sum_{k=1}^{4}w_k\cdot\frac{x_{f,k}}{\bar{x}_k}
$$

Where:

- $x_{f,k}$ represents the value of indicator $k$ for firm $f$.
- $\bar{x}_k$ represents the average of indicator $k$ across the scored firms.
- $w_k$ represents the weight of indicator $k$, equal to 0.25 for each of them.

A score of 100 therefore corresponds to a firm that is average on all four indicators.

For example, Panasonic obtains 65.4 points from volume, 28.4 from influence, 31.3 from success and 29.0 from globalisation, for a total score of 154.2 after rounding.

**Justification of the main parameters**

| Parameter | Value | Justification |
| --- | --- | --- |
| Time window | 2010–2018 | Last years before the share of granted applications and complete citation windows decreases. |
| Citation window | 5 years | Standard value used in the course, giving every family the same time to be cited. |
| Minimum comparison group | 10 families | Smaller groups produce unstable averages. |
| Weights | 0.25 each | Our field combines battery cells, power electronics and large plants, which use patents differently. We had no evidence supporting a higher weight for one dimension. |
| Combination method | Ratio to the average | Preserves the size of the differences between firms, which is relevant when comparing potential targets. |
| Scale of volume | Share, without logarithm | The largest firm has 2.6 times the average volume. The course recommends a logarithm only when one firm is far above two to three times the average. |

**Results**

| Rank | Firm | Families | Influence | Success | Globalisation | Present score |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Panasonic | 98 | 1.11 | 76% | 2.48 | 154 |
| 2 | Samsung SDI | 47 | 1.84 | 60% | 3.04 | 139 |
| 3 | General Electric | 56 | 1.00 | 71% | 2.66 | 124 |
| 4 | Toshiba | 54 | 0.98 | 67% | 2.94 | 123 |
| 5 | NEC | 73 | 1.05 | 58% | 2.00 | 123 |
| 6 | LSIS | 76 | 0.48 | 76% | 2.22 | 121 |
| 7 | Hitachi | 68 | 0.82 | 66% | 2.07 | 118 |
| 8 | Delta Electronics | 4 | 1.66 | 90% | 2.50 | 112 |
| 9 | Kyocera | 42 | 0.74 | 73% | 2.74 | 109 |
| 10 | Siemens | 61 | 0.53 | 39% | 2.77 | 103 |
| 11 | Sungrow | 18 | 1.38 | 71% | 2.17 | 102 |
| 12 | Huawei | 9 | 1.19 | 79% | 2.44 | 98 |
| 13 | Sanyo Electric | 59 | 0.71 | 44% | 1.83 | 97 |
| 14 | CATL | 3 | 1.39 | 67% | 1.67 | 85 |
| 15 | NIO | 3 | 0.68 | 50% | 2.00 | 64 |
| 16 | Goldwind | 1 | 0.28 | 100% | 1.00 | 61 |
| 17 | Gotion | 1 | 0.84 | 0% | 1.00 | 34 |
| 18 | Midea | 1 | 0.84 | 0% | 1.00 | 34 |

Panasonic and Samsung SDI lead for different reasons. Panasonic owns the largest portfolio and is above the average of the scored firms on all four indicators. Samsung SDI has half as many families, but they are cited 1.8 times as often as comparable ones.

Volume produces the largest differences, with 64.8 points between the first and the last firm, followed by success (41.4), influence (40.2) and globalisation (23.8).

The eight recently growing firms have between 1 and 18 families in the window. Their position should therefore be interpreted as evidence of a small past portfolio and not as a precise measure of quality.

**Robustness analysis**

There is no external benchmark against which the present score can be validated. We therefore examined whether the ranking depends on our own methodological choices by recalculating it under eight alternative configurations.

We compared each alternative ranking with the original one through the Spearman rank correlation, where 1 indicates an identical order.

| Configuration | Spearman correlation | Firm ranked first |
| --- | --- | --- |
| Without volume | 0.64 | Delta Electronics |
| Without influence | 0.92 | Panasonic |
| Without success | 0.95 | Panasonic |
| Without globalisation | 0.95 | Panasonic |
| Higher weight on influence (0.40) | 0.89 | Samsung SDI |
| Higher weight on volume (0.40) | 0.92 | Panasonic |
| Combination of ranks instead of values | 0.82 | Panasonic |
| Logarithm of volume | 0.86 | Samsung SDI |

The combination of ranks follows the Reciprocal Rank Fusion method of [Cormack, Clarke & Büttcher (2009)](https://doi.org/10.1145/1571941.1572114), which considers only the position of each firm on each indicator.

The ranking remains similar when influence, success or globalisation is removed. Volume is the only indicator with a considerable effect. Without it, firms with very few families move upwards, and Delta Electronics would rank first based on only four families. This supports the decision to retain volume in the score.

We also examined how far individual firms move across the eight configurations.

| Firms | Original rank | Range across configurations |
| --- | --- | --- |
| Panasonic | 1 | 1–5 |
| Samsung SDI | 2 | 1–7 |
| General Electric, Toshiba | 3–4 | 3–7 |
| NEC, LSIS, Hitachi | 5–7 | 2–12 |
| Delta Electronics, Sungrow, Huawei | 8, 11, 12 | 1–13 |
| Kyocera, Siemens, Sanyo Electric | 9, 10, 13 | 7–16 |
| CATL | 14 | 8–15 |
| NIO, Goldwind, Gotion, Midea | 15–18 | 14–18 |

The firms at the top and at the bottom are comparatively stable, while those in the middle depend more on the chosen configuration. Delta Electronics, Sungrow and Huawei vary the most because they combine high rates with small portfolios.

Finally, we removed one firm at a time and recalculated the score of the others. The correlation with the original ranking never fell below 0.99, which indicates that the order does not depend on the presence of any single firm.

**Remaining limitations and possible improvements**

**Small portfolios**

The indicators of the eight recently growing firms are based on very few decisions. For example, Goldwind ranks above Gotion and Midea mainly because its only application was granted. Sungrow is the only one of the eight firms with more than ten families.

A possible improvement would be to repeat the analysis in a few years, once the patents filed after 2018 have been examined and cited.

**Relative scores**

A score of 100 represents the average of the selected firms and not of the entire field. Adding or removing a firm changes the scores of all the others, although the previous test shows that their order remains almost identical.

**Differences between patent offices**

The success indicator combines offices with different examination standards. It also treats pending applications as not granted. Comparing each application with the average grant rate of its office would reduce this problem.

**Relevance of the underlying families**

The manual inspection described in Section 3 estimated that between 50% and 74% of the families in the final dataset are relevant to utility-scale storage. Some families counted for a firm may therefore concern related technologies. This could favour large groups active in several sectors.

**Ownership of firms**

Firm names were harmonised, but not consolidated by ownership. Sanyo Electric is scored separately from its owner Panasonic, and families filed under the new name of LSIS (LS ELECTRIC) are not added to it. We also verified manually only the state-owned firms that were large enough to influence the analysis, so smaller ones may remain among the families of private firms.
