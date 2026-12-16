### **7. Future score of firms**

**Purpose of the future score**

The present score describes what firms have already achieved. However, Enel also needs to know which firms are currently filing the inventions that may become important in the coming years.

The future score addresses this question and forms the horizontal axis of the Magic Quadrant, which represents the completeness of vision.

Recent patents create a particular difficulty. They have not yet been granted or cited, so the indicators used for the present score are not available. We therefore trained a model on older patents, whose later impact is already known, and applied it to the most recent ones. The model uses only information available when a patent family is first published.

This approach is consistent with [Lee et al. (2018)](https://doi.org/10.1016/j.techfore.2017.10.002), who use machine learning and patent indicators available at an early stage to predict later citations and identify emerging technologies. Our implementation follows the method presented in the course (Tutorial 5), which we adapted to our field.

The procedure consists of five steps:

- Describe each patent family through characteristics known at its first publication.
- Define which older families became highly cited.
- Train and compare several models on these older families.
- Apply the best model to the families filed in 2023–2025.
- Combine the predictions of each firm into one score.

**Data used**

We started from the 28,388 families of the final dataset. As for the present score, we considered only applications for patents of invention. This left 26,226 published families, since 2,162 families contain no such application.

We considered applications filed at all offices. Restricting the analysis to European applications would have left only 8% of the families.

**Definition of a highly cited family**

We used citations from later patents as a measure of technological impact. For each family, we counted the distinct families citing it within three years of its priority year.

Citation counts are not directly comparable between years. We therefore compared each family only with those of the same priority year:

$$
y_i=1 \iff c_i>q_{80}(t_i)\ \text{ and }\ c_i>0
$$

Where:

- $y_i$ indicates whether family $i$ is highly cited.
- $c_i$ represents the citations received by family $i$ within three years.
- $q_{80}(t_i)$ represents the 80th percentile of citations among families with the same priority year $t_i$.

A family is therefore highly cited when it belongs approximately to the top 20% of its year. In practice, the threshold was between three and five citations and the resulting share between 14% and 19%, because families with exactly the threshold number of citations were not included.

We selected three years because a longer period would have excluded the most recent families from the evaluation. We verify below that a period of five years leads to the same conclusions.

**Separation of the data by year**

A model must be tested on families it has not seen during training. A random separation would have allowed it to learn from the future, so we separated the families by priority year.

| Group | Priority years | Families | Highly cited | Use |
| --- | --- | --- | --- | --- |
| History | Until 2010 | 569 | 18.8% | Only to establish which technologies already existed |
| Training | 2011–2018 | 3,950 | 17.0% | Training of the models |
| Test | 2019–2022 | 7,343 | 18.4% | Comparison of the models |
| Newest | 2023–2025 | 13,381 | Not yet known | Families to be scored |

The last test year is 2022, because our data contain citations until 2025. We excluded 983 families with priority year 2026, since most applications of that year have not been published yet.

**Characteristics of each family**

We described each family through twelve characteristics used in the course.

| Group | Characteristics | Reason for inclusion | Main reference |
| --- | --- | --- | --- |
| Team | Number of inventors, number of applicants, presence of a university or public institute | Larger and more diverse teams combine more knowledge. | Tutorial 5 |
| Filing strategy | Number of offices at publication, presence of an international (PCT) application | Firms pay for broader protection when they expect value. | [Harhoff, Scherer & Vopel (2003)](https://doi.org/10.1016/S0048-7333(02)00124-5) |
| Prior knowledge | Number of cited patents, number of cited non-patent documents | Shows how much existing technology and science the invention builds on. | Tutorial 5 |
| Originality | Diversity of technologies among the cited patents | Combining distant knowledge may produce more important inventions. | [Trajtenberg, Henderson & Jaffe (1997)](https://doi.org/10.1080/10438599700000006) |
| Recombination | New combination of technologies in our field, new combination across distant technologies | New combinations have a greater chance of both failure and breakthrough. | [Fleming (2001)](https://doi.org/10.1287/mnsc.47.1.117.10671), [Verhoeven, Bakker & Veugelers (2016)](https://doi.org/10.1016/j.respol.2015.11.010) |
| Breadth | Number of CPC main groups, number of CPC subclasses | Broader patents may be relevant to more applications. | [Lerner (1994)](https://doi.org/10.2307/2555833) |

Originality was calculated as:

$$
Originality_i=1-\sum_{k}s_{i,k}^2
$$

Where $s_{i,k}$ represents the share of patents cited by family $i$ that belong to CPC subclass $k$. The value is 0 when all cited patents belong to the same subclass and increases when they are distributed across several ones. When a family cites fewer than two patents, originality cannot be measured and we assigned a value of 0.

We adopted two precautions to avoid using information that was not yet available at publication:

- Offices and international applications were counted only if the filing occurred before the first publication of the family.
- Citations added during examination or opposition were excluded, because they are often added years later.

We also ignored the `Y` section of the CPC when measuring recombination, originality and breadth. `Y02E` is a label assigned to 42% of the families and would have created artificial combinations with many other technologies.

**Additional characteristics tested**

We tested two further characteristics, based on indicators suggested in the assignment.

**Text novelty** measures whether the abstract of a family differs from earlier abstracts in our field. The approach is based on [Kelly et al. (2021)](https://doi.org/10.1257/aeri.20190499), who identify important patents by comparing their text with that of earlier and later patents. Since later patents are not available for recent families, we used only the comparison with earlier ones:

$$
Novelty_i=1-\frac{1}{5}\sum_{j\in N_i}\operatorname{cos}(v_i,v_j)
$$

Where:

- $v_i$ represents the TF-IDF vector of the abstract of family $i$, which gives more weight to distinctive terms.
- $N_i$ represents the five most similar abstracts from earlier priority years.

The vectors consider single words and pairs of words, limited to the 15,000 most frequent terms. Since the number of earlier abstracts increases over time, we converted the result into a percentile within each priority year.

**Hot subfield** measures whether a family belongs to a technology that was already growing rapidly. We compared the share of each CPC main group in our field during the five years before filing with its share during the previous five years.

We decided whether to keep them without using the test years. The models were trained on 2011–2016 and evaluated on 2017–2018.

| Characteristics used | Logistic regression | Boosted trees | Average |
| --- | --- | --- | --- |
| Twelve original characteristics | 0.297 | 0.272 | 0.284 |
| + Text novelty | 0.303 | 0.286 | 0.294 |
| + Hot subfield | 0.295 | 0.263 | 0.279 |
| + Both | 0.301 | 0.277 | 0.289 |

The values represent average precision, described below. We retained text novelty, which improved both models, and rejected hot subfield, which reduced the performance of both.

Before this comparison, we had tested four versions of text novelty on the same years. Only the version described above improved the result, so part of the improvement could be due to chance. The test years therefore provide the more reliable evidence.

**Models compared**

We compared four classification models, using the settings adopted in the course.

| Model | Main settings | Reason for inclusion |
| --- | --- | --- |
| Logistic regression | Standardised variables | Simple and easy to interpret |
| Support vector machine | Radial kernel, calibrated probabilities | Captures non-linear boundaries |
| Random forest | 500 trees, at least 5 families per leaf | Captures interactions between characteristics |
| Boosted trees ([XGBoost](https://doi.org/10.1145/2939672.2939785)) | 300 trees, depth 3, learning rate 0.05 | Builds each tree to correct the errors of the previous ones |

In all models, highly cited families received a higher weight to compensate for their lower number.

We also compared the models with four simple indicators used individually and with a random ranking. A complex model is justified only if it performs better than these alternatives.

**Evaluation measures**

Accuracy would be misleading in this context. A model that always predicts “not highly cited” would be correct in 82% of the cases without identifying a single relevant family.

We therefore used average precision as the main measure:

$$
AP=\sum_{n}(R_n-R_{n-1})\,P_n
$$

Where $P_n$ and $R_n$ represent the precision and recall obtained when the $n$ highest-ranked families are selected.

A random ranking obtains an average precision equal to the share of highly cited families, which is 0.184 in the test years. We therefore also report the lift:

$$
Lift=\frac{AP}{\text{Share of highly cited families}}
$$

A lift of 1 corresponds to a random ranking. This choice is supported by [Saito & Rehmsmeier (2015)](https://doi.org/10.1371/journal.pone.0118432), who show that precision and recall are more informative than the ROC curve when one category is much less frequent than the other.

Finally, we measured the share of highly cited families among the 10% ranked highest by each model (734 families).

**Results on the test years**

| Model | Average precision | Lift | ROC AUC | Highly cited among the top 10% |
| --- | --- | --- | --- | --- |
| Boosted trees + text novelty | 0.294 | 1.60 | 0.648 | 36.4% |
| Logistic regression + text novelty | 0.286 | 1.55 | 0.647 | 34.7% |
| Boosted trees | 0.276 | 1.50 | 0.638 | 33.4% |
| Logistic regression | 0.271 | 1.47 | 0.629 | 29.4% |
| Support vector machine | 0.262 | 1.42 | 0.623 | 32.8% |
| Random forest | 0.257 | 1.40 | 0.630 | 27.4% |
| Hot subfield alone | 0.210 | 1.14 | 0.533 | 26.7% |
| Originality alone | 0.188 | 1.02 | 0.528 | 17.6% |
| Random ranking | 0.184 | 1.00 | 0.500 | 18.4% |
| Number of offices alone | 0.175 | 0.95 | 0.492 | 13.9% |
| Text novelty alone | 0.144 | 0.79 | 0.390 | 10.8% |

We selected the boosted trees with text novelty, which obtained the highest average precision. Among the families it ranks highest, 36.4% became highly cited, compared with 18.4% in a random selection.

The following figure shows the same comparison for every possible cut-off and not only for the top 10%:

![Precision and recall of the models and the single indicators on the test years](https://raw.githubusercontent.com/ariannamiori/innovation-management-datascience26/main/final/results/step4_precision_recall.png)

A higher line indicates that a larger share of the selected families became highly cited. The continuous lines represent the models, the dashed lines the individual indicators and the dotted line a random selection. The lines of the models remain above the random selection. Among the individual indicators, only hot subfield is clearly above it, and only for the families ranked highest. At the far left, the values are unstable because they are based on very few families.

All models performed better than all individual indicators. The improvement provided by text novelty was also confirmed on the test years, for both models to which it was added.

The predictive ability nevertheless remains moderate. The model can identify groups of families with a higher probability of success, but it cannot reliably predict the future of an individual patent.

**Characteristics that influence the prediction**

To understand the predictions, we calculated the SHAP values of the logistic regression, which measure the contribution of each characteristic ([Lundberg & Lee, 2017](https://arxiv.org/abs/1705.07874)).

| Characteristic | Average contribution | Effect on the probability of being highly cited |
| --- | --- | --- |
| International (PCT) application | 0.293 | Lowers |
| University or public institute | 0.260 | Raises |
| Number of inventors | 0.133 | Raises |
| Originality | 0.107 | Raises |
| Number of applicants | 0.091 | Raises |
| Text novelty | 0.089 | Lowers |
| Number of cited patents | 0.077 | Raises |

The remaining characteristics have a contribution below 0.07.

Two results are contrary to what we expected. First, international applications are less likely to be highly cited. This partly reflects differences between offices, since families filed only in China are cited more often within three years (20.0% are highly cited in the test years, compared with 14.1% of the others).

Second, families with more novel abstracts are less likely to be highly cited. Within three years, inventors mostly cite improvements of established technologies, while completely new ideas may need more time to be recognised.

**Ablation study of the model**

To assess the contribution of each group of characteristics, we removed one group at a time from the twelve original characteristics and trained the models again.

| Group removed | Boosted trees | Logistic regression |
| --- | --- | --- |
| None | 0.276 | 0.271 |
| Team | 0.256 | 0.232 |
| Filing strategy | 0.255 | 0.259 |
| Prior knowledge | 0.254 | 0.262 |
| Originality | 0.270 | 0.270 |
| Recombination | 0.276 | 0.271 |
| Breadth | 0.280 | 0.273 |

Team, filing strategy and prior knowledge provide most of the predictive ability. Recombination and breadth do not contribute in our field. We nevertheless retained them, because removing characteristics on the basis of the test results would have made the evaluation less reliable.

**Validation with a longer citation period**

We repeated the evaluation by defining highly cited families through five years of citations instead of three. This was possible only for the 2,624 families of 2019 and 2020.

| Measure | Three years | Five years |
| --- | --- | --- |
| Average precision of the selected model | 0.295 | 0.295 |
| Share of highly cited families | 0.178 | 0.166 |
| Lift | 1.65 | 1.77 |
| Best individual indicator | 0.181 | 0.186 |

The model performs equally well with the longer period, and 79% of the families that are highly cited after three years remain so after five. The choice of three years therefore does not determine our results.

**From patent families to firms**

We trained the selected model again on all families from 2011 to 2022 and used it to estimate the probability of becoming highly cited for each of the 13,381 newest families.

For each firm, we calculated the average of its three highest probabilities:

$$
Top3_f=\frac{1}{3}\sum_{i=1}^{3}p_{f,(i)}
$$

$$
Future\ score_f=100\cdot\frac{Top3_f}{\overline{Top3}}
$$

Where:

- $p_{f,(i)}$ represents the $i$-th highest probability among the newest families of firm $f$.
- $\overline{Top3}$ represents the average value across the 18 selected firms.

Firms with one or two new families were evaluated on the families available, while firms without new families received a score of 0.

We selected the three best families because Enel is looking for firms with promising technologies and not simply for those filing many patents. Firm names, state-owned firms and universities were treated as in the present score.

**Results**

| Rank | Firm | Newest families | Average of the three best | Future score |
| --- | --- | --- | --- | --- |
| 1 | CATL | 132 | 0.80 | 171 |
| 2 | Sungrow | 90 | 0.79 | 168 |
| 3 | General Electric | 1 | 0.74 | 157 |
| 4 | Gotion | 27 | 0.72 | 152 |
| 5 | Huawei | 33 | 0.69 | 146 |
| 6 | Midea | 25 | 0.67 | 143 |
| 7 | Delta Electronics | 20 | 0.65 | 137 |
| 8 | Goldwind | 6 | 0.63 | 134 |
| 9 | NIO | 6 | 0.62 | 131 |
| 10 | Toshiba | 8 | 0.46 | 99 |
| 11 | Siemens | 15 | 0.43 | 90 |
| 12 | Samsung SDI | 9 | 0.34 | 73 |
| 13 | Hitachi | 19 | 0.33 | 70 |
| 14 | Panasonic | 22 | 0.32 | 68 |
| 15 | Kyocera | 3 | 0.28 | 60 |
| 16 | LSIS, NEC, Sanyo Electric | 0 | 0.00 | 0 |

The ranking differs considerably from that of the present score, with a Spearman correlation of −0.42. The established groups lead the past, while the private Chinese firms lead the most recent filings.

Part of this contrast results from our selection, since the eight recently growing firms were added because of their strong recent portfolios.

The result of General Electric requires particular caution, because it is based on a single family.

**Robustness analysis**

We first examined whether the ranking depends on the method used to combine the families of a firm.

| Method | Spearman correlation with our ranking | Changes among the nine leading firms |
| --- | --- | --- |
| Average of all families | 0.80 | None |
| Highest probability | 0.92 | None |
| Share of families in the top 10% of the field | 0.80 | None |
| Sum of all probabilities | 0.76 | Panasonic, Hitachi and Siemens replace General Electric, Goldwind and NIO |

The same nine firms lead under three of the four alternatives. Only the sum, which rewards the number of patents, changes the result.

We then examined a possible distortion caused by filing offices. Families filed only in China represent 89.4% of the newest families but 45.1% of the training families, and they are cited more often. The leading position of the Chinese firms could therefore have been caused by where they file instead of what they invent.

We tested this possibility by calculating the scores again using only families that were not filed exclusively in China. For this test and the following one, we used the model without text novelty, which by itself gives almost the same ranking as the final model (correlation of 0.98).

| Test | Spearman correlation with our ranking | Changes among the nine leading firms |
| --- | --- | --- |
| Excluding families filed only in China | 0.94 | None |
| Model without the filing-strategy characteristics | 0.88 | Siemens and Toshiba replace General Electric and Goldwind |

The same nine firms lead even when families filed only in China are ignored, although Goldwind and NIO are then evaluated on only two and one families. CATL, Sungrow, Gotion, Huawei, Midea and Delta Electronics remain among them in both tests. We therefore concluded that their position is not caused by the filing office alone.

**Comparison with a rule-based score**

As an alternative to the model, we calculated a simple score combining five characteristics of the newest families with equal weights: new combinations, distant combinations, originality, use of scientific literature and growth in filings.

The two scores have a Spearman correlation of 0.72. The largest differences concern General Electric (399 with the rules and 157 with the model) and Sungrow (49 and 168).

We selected the model-based score because its predictions could be tested against what actually happened, while the rules depend on our assumptions about which characteristics matter.

**Remaining limitations and possible improvements**

**Citations as a measure of future value**

Citations measure the influence of an invention on later patents and not its commercial success. A patent can be commercially valuable without being cited, and citation practices differ between offices.

**Lower performance for Chinese families**

The model performs less well for families filed only in China than for the others. The following results refer to the boosted trees without text novelty.

| Test families | Families | Highly cited | Average precision | Lift |
| --- | --- | --- | --- | --- |
| Filed only in China | 5,337 | 20.0% | 0.256 | 1.28 |
| All other families | 2,006 | 14.1% | 0.340 | 2.42 |

This is relevant because most of the newest families were filed only in China. A possible improvement would be to train separate models for the two groups.

**Differences between past and recent families**

The newest families contain fewer cited patents than the training families (2.4 compared with 12.4 on average), partly because their search reports have not been published yet. For the same reason, originality cannot be measured for 63% of them. The estimated probabilities should therefore be used to compare firms and not interpreted as exact values.

**Firms with few recent families**

The scores of General Electric (1 family) and Kyocera (3) are based on very limited evidence. Goldwind and NIO have six families each.

**Selection of the best model**

We selected the model using the same test years on which its performance is reported, which may therefore be slightly overestimated. However, the conclusion that the models perform better than the individual indicators does not depend on this choice, since it applies to all of them.

**Relevance of the underlying families**

As discussed for the present score, some families in the final dataset concern related technologies and not utility-scale storage. Since the future score is based on only three families per firm, we recommend reading these patents before making a decision about a specific firm.
