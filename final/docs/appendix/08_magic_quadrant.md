### **8. Magic Quadrant**

**Purpose of the quadrant**

The present and future scores answer two different questions. A firm can have a strong portfolio today without filing promising inventions, and the opposite is also possible. Considering only one score would therefore give Enel an incomplete picture.

We combined the two scores in a Magic Quadrant, a representation introduced by [Gartner](https://www.gartner.com/en/research/magic-quadrant/evaluate-markets-vendors-mq) to compare the companies of a market along two dimensions. Gartner relies on the assessment of its analysts, while we measured both dimensions through patent data. The use of patent indicators to compare the technological position of companies is well established ([Brockhoff, 1992](https://doi.org/10.1016/0166-4972(92)90031-C); [Ernst, 1998](https://doi.org/10.1016/S0923-4748(98)00018-6)).

| Axis | Gartner dimension | Our measure |
| --- | --- | --- |
| Vertical | Ability to execute | Present score (Section 6) |
| Horizontal | Completeness of vision | Future score (Section 7) |

The quadrant contains the 18 firms for which both scores were calculated. Enel is not represented, because only six families in the final dataset belong to the group, which is not enough to calculate reliable scores.

**Division into four groups**

We divided each axis at the median of the 18 firms:

| Group | Present score | Future score | Interpretation |
| --- | --- | --- | --- |
| Leader | Above the median | Above the median | Strong portfolio and promising recent inventions |
| Challenger | Above the median | Below the median | Strong portfolio but less promising recent inventions |
| Visionary | Below the median | Above the median | Small past portfolio but promising recent inventions |
| Niche player | Below the median | Below the median | Weaker than the other selected firms on both dimensions |

The median is 105.9 for the present score and 115.0 for the future score.

We preferred the median to the average because the average is influenced by extreme values. For example, three firms have a future score of 0, which lowers the average and would move the dividing line to the left.

**First indication for Enel**

The position of a firm provides a first indication of its possible role for Enel. Following the approach presented in the course (Tutorial 5), we applied the following rules:

- A Visionary that Enel could afford is a possible **acquisition target**, since its technology is promising and its portfolio is still developing.
- A Visionary that is too large to be acquired is a possible **partner**.
- A Challenger is a possible **partner**, since it already has a strong portfolio.
- Leaders and Niche players receive no automatic indication and must be assessed individually.

We considered a firm too large when its market value exceeds half of that of Enel, which was [105.7 billion USD in December 2026](https://companiesmarketcap.com/enel/marketcap/). Above this level, the operation would resemble a merger between comparable companies more than an acquisition.

| Visionary | Market value (billion USD) | Classification |
| --- | --- | --- |
| CATL | [142.1](https://companiesmarketcap.com/catl/marketcap/) | Too large |
| Midea | [106.0](https://companiesmarketcap.com/midea/marketcap/) | Too large |
| Huawei | Not listed, with [revenue of about 126](https://www.huawei.com/en/news/2026/3/annual-report-2025) in 2025 | Too large |
| Sungrow | [20.9](https://companiesmarketcap.com/sungrow-power-supply/marketcap/) | Affordable |
| Goldwind | [About 14](https://stockanalysis.com/quote/she/002202/market-cap/) (April 2026) | Affordable |
| NIO | [6.6](https://companiesmarketcap.com/nio/marketcap/) | Affordable |
| Gotion | [6.0](https://companiesmarketcap.com/gotion-high-tech/marketcap/) | Affordable |

Unless otherwise indicated, the values refer to December 2026. They change daily, but all the firms remain far from the limit of approximately 53 billion USD.

**Results**

![Magic Quadrant of utility-scale energy storage](https://raw.githubusercontent.com/ariannamiori/innovation-management-datascience26/main/final/results/step5_magic_quadrant.png)

The area of each bubble is proportional to the number of families filed by the firm in 2010–2025. Hatched bubbles identify firms whose position is based on few patents, meaning fewer than 10 families in 2010–2018 or between one and four in 2023–2025.

| Group | Firm | Present score | Future score | Families 2010–2025 | Few patents | First indication |
| --- | --- | --- | --- | --- | --- | --- |
| Leader | General Electric | 124 | 157 | 74 | Yes | — |
| Leader | Delta Electronics | 112 | 137 | 45 | Yes | — |
| Challenger | Toshiba | 123 | 99 | 87 | No | Partner |
| Challenger | Samsung SDI | 139 | 73 | 60 | No | Partner |
| Challenger | Hitachi | 118 | 70 | 115 | No | Partner |
| Challenger | Panasonic | 154 | 68 | 139 | No | Partner |
| Challenger | Kyocera | 109 | 60 | 58 | Yes | Partner |
| Challenger | NEC | 123 | 0 | 77 | No | Partner |
| Challenger | LSIS | 121 | 0 | 77 | No | Partner |
| Visionary | CATL | 85 | 171 | 172 | Yes | Partner |
| Visionary | Sungrow | 102 | 168 | 197 | No | Acquisition target |
| Visionary | Gotion | 34 | 152 | 30 | Yes | Acquisition target |
| Visionary | Huawei | 98 | 146 | 65 | Yes | Partner |
| Visionary | Midea | 34 | 143 | 33 | Yes | Partner |
| Visionary | Goldwind | 61 | 134 | 13 | Yes | Acquisition target |
| Visionary | NIO | 64 | 131 | 9 | Yes | Acquisition target |
| Niche player | Siemens | 103 | 90 | 115 | No | — |
| Niche player | Sanyo Electric | 97 | 0 | 59 | No | — |

The quadrant shows a clear separation between two types of firms. The established Japanese, Korean and European groups are mostly located on the left, with strong past portfolios but less promising recent filings. The private Chinese firms are all located on the right.

Only two firms are Leaders, and neither position is well supported. The future score of General Electric is based on one recent family, while the present score of Delta Electronics is based on four past families.

Among the four possible acquisition targets, Sungrow is the only one whose position is not based on few patents. It has 197 families in 2010–2025, of which 90 were filed in 2023–2025. It is also close to the line separating Visionaries from Leaders, with a present score of 102 compared with a median of 106.

NEC and LSIS are classified as Challengers but have no recent families in our dataset. The indication of possible partner is therefore weak, since Enel would require access to current technology.

**Robustness analysis**

The position of each firm depends on the methods used to calculate the two scores. We therefore recalculated the quadrant by combining the nine configurations of the present score with six versions of the future score: the five methods for combining the families of a firm and the rule-based score.

This produced 54 alternative quadrants. The table reports how often each firm remained in the same group and on the same side of each axis.

| Firm | Group | Same group | Present score above the median | Future score above the median |
| --- | --- | --- | --- | --- |
| General Electric | Leader | 83% | 100% | 83% |
| Delta Electronics | Leader | 67% | 67% | 100% |
| Toshiba | Challenger | 100% | 100% | 0% |
| Samsung SDI | Challenger | 83% | 100% | 17% |
| Panasonic | Challenger | 83% | 100% | 17% |
| NEC | Challenger | 78% | 78% | 0% |
| LSIS | Challenger | 67% | 67% | 0% |
| Kyocera | Challenger | 67% | 67% | 0% |
| Hitachi | Challenger | 56% | 67% | 17% |
| Gotion | Visionary | 100% | 0% | 100% |
| Midea | Visionary | 100% | 0% | 100% |
| CATL | Visionary | 89% | 11% | 100% |
| Goldwind | Visionary | 83% | 0% | 83% |
| NIO | Visionary | 83% | 0% | 83% |
| Huawei | Visionary | 46% | 44% | 83% |
| Sungrow | Visionary | 37% | 56% | 83% |
| Sanyo Electric | Niche player | 89% | 11% | 0% |
| Siemens | Niche player | 44% | 33% | 33% |

The result of Sungrow requires an explanation. It remains a Visionary in only 37% of the configurations, but it becomes a Leader in a further 46%. Its future score is above the median in 83% of the cases, and the exceptions all concern the rule-based score. The uncertainty therefore mainly concerns its present score, which is close to the median. We can conclude that Sungrow has a strong future position, while its present position is average and not weak.

The opposite applies to Gotion and Midea. They never change group, but their present scores are based on a single family. A stable position indicates that the result does not depend on our methodological choices, not that it is supported by a large number of patents.

We performed two further tests.

| Test | Result |
| --- | --- |
| Removing one firm at a time | Only Kyocera and NIO can change group, both becoming Niche players. |
| Dividing the axes at the average (100) instead of the median | Sungrow becomes a Leader and Siemens a Challenger. All other firms remain in the same group. |

The main result, with most established groups on the left and the private Chinese firms on the right, is confirmed in both tests. The only exception is NIO, whose future score is close to the median and which moves to the left side in 9 of the 18 cases when one firm is removed.

**Interpretation of the results for the recommendation**

Based on the previous analysis, we adopted three principles for the final recommendation:

- The quadrant provides a list of candidates and not a final decision.
- Firms whose position is based on few patents require additional evidence.
- Firms that frequently change group, such as Siemens and Hitachi, should not be selected on the basis of their position alone.

**Remaining limitations and possible improvements**

**Relative positions**

Dividing the axes at the median always places half of the firms on each side. The quadrant therefore shows which firms are stronger than the others in the selection, not whether they are strong in absolute terms.

**Selection of the firms**

The eight recently growing firms were selected because of their future score. Their position on the right side is therefore partly a consequence of the selection and should not be considered an independent result.

In addition, firms without families in 2010–2018 cannot be represented. This excludes Wanbang, Ginlong and Anhui Yousai, despite their promising recent filings.

**Factors not measured by patents**

Patents do not describe the financial situation of a firm, its production capacity or its willingness to be acquired. Furthermore, the possible acquisition targets are Chinese companies, so an acquisition by Enel would also depend on regulatory approval and on the position of their current shareholders. These aspects must be assessed separately in the recommendation.

**Ownership of Huawei**

We treated Huawei as a private firm, since it [describes itself as owned by its employees](https://www.huawei.com/en/media-center/company-facts). However, its ownership structure [has been questioned](https://techcrunch.com/2019/04/22/why-its-so-hard-to-know-who-owns-huawei/). Classifying it as state-owned would remove it from the quadrant. As shown by the previous test, the only other change would be Kyocera becoming a Niche player.
