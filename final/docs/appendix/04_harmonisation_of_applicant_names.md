### **4. Harmonisation of applicant names**

**Why applicant names must be harmonised**

The final dataset counts inventions correctly, because each DOCDB family represents one invention. However, it does not yet tell us which firm owns them. PATSTAT records the applicant names written on each application, and the same company can appear under many different names.

For example, State Grid appears in our dataset under 563 different names, most of them belonging to its provincial and city branches. If we counted each name as a separate firm, one large group would be divided into hundreds of small applicants. Measures of concentration, rankings and firm-level scores would then compare fragments of companies instead of companies.

We therefore introduced a harmonisation procedure that assigns every applicant name to one firm. The resulting mapping is used wherever this appendix refers to firms.

[Raffo & Lhuillery (2009), p. 1618](https://doi.org/10.1016/j.respol.2009.08.001) describe this type of problem as a sequence of three stages: cleaning the names, matching them and filtering out incorrect matches. Our procedure follows the same order.

**Starting point: the PATSTAT standardised name**

PATSTAT provides several versions of each applicant name.

| PATSTAT attribute | Description | Use in our procedure |
| --- | --- | --- |
| `person_name` | Name delivered by the patent office. | Not used, since every spelling would count as a different applicant. |
| `psn_name` | PATSTAT standardised name, based on the harmonisation developed at K.U. Leuven. | Starting point. |
| `han_name`, `han_id` | Harmonised applicant name of the OECD. | Additional evidence. |
| `doc_std_name`, `doc_std_name_id` | DOCDB standardised name of the EPO. | Additional evidence. |

We selected `psn_name` as the starting point because it was the least fragmented option in our dataset, with 5,336 distinct names compared with 6,004 for `han_name`.

However, `psn_name` is not sufficient by itself for two reasons. First, the underlying method of [Magerman, Van Looy & Song (2006), p. 2](https://ec.europa.eu/eurostat/documents/3888793/5836029/KS-AV-06-002-EN.PDF#page=5) harmonises spellings of a name and deliberately does not assign subsidiaries to their parent company. Second, the [PATSTAT Global data catalogue (2025), p. 2](https://link.epo.org/web/business/patstat/en-data-catalog-patsat-global-autumn-2025.pdf#page=2) reports that the last update for new names was based on the Autumn 2021 edition. This is particularly relevant for our field, where 2,472 of the 5,336 names (46.3%) first appear in families filed in 2021 or later.

We considered all applicants of all member applications whose PATSTAT sector includes the label `COMPANY`. This produced 5,336 names covering 17,425 patent families. The remaining families have no applicant classified as a company, for example because they belong to universities, public institutes, individuals or applicants of unknown type.

**Guiding principle: accuracy before completeness**

Harmonisation involves a trade-off. Merging too few names leaves a company divided, while merging too many combines different companies.

We gave priority to avoiding incorrect merges. This follows [Magerman, Van Looy & Song (2006), Section 4](https://ec.europa.eu/eurostat/documents/3888793/5836029/KS-AV-06-002-EN.PDF#page=8), who favour accuracy over completeness because it is easier to combine additional names later than to separate names that were combined incorrectly.

We therefore merged two names only when the names themselves, or the PATSTAT identifiers attached to them, provided evidence that they belong together. No names were merged manually. We could not verify the ownership history of 5,336 names, and correcting only the companies we happened to know would have treated firms unequally.

**Cleaning of applicant names**

Before comparing the names, we removed differences that carry no information about the company. [Thoma et al. (2010)](https://www.nber.org/papers/w15851) show that dictionary-based and rule-based approaches both have drawbacks when used in isolation and combine the two. We followed the same reasoning and applied the following operations:

- Converted all names into uppercase letters and full-width characters into standard ones, so that `ＴＤＫ` and `TDK` are recognised as the same word.
- Removed apostrophes and accents, so that `XI'AN` becomes `XIAN`.
- Removed text in brackets, which usually contains a city or the long version of an abbreviation. For example, `IHI (ISHIKAWAJIMA-HARIMA HEAVY INDUSTRIES)` becomes `IHI`.
- Removed legal forms such as `LTD`, `GMBH` or `S.P.A.` using the Python package [cleanco](https://pypi.org/project/cleanco/), followed by a dictionary of 36 legal-form words.
- Replaced `&` with `AND` and removed the remaining punctuation.

For example, `THE AES CORPORATION` becomes `AES`.

Seventy names are written only in Chinese, Japanese or Korean characters. For these names, we removed the corresponding legal forms, such as `有限公司` and `株式会社`, and compared the remaining name without translating it.

**First merging stage: identical cleaned names**

We first merged all names that became identical after cleaning. For example, `AES CORPORATION, THE` and `THE AES CORPORATION` were assigned to the same firm.

This stage reduced the 5,336 names to 5,288 firms.

**Second merging stage: spelling variants**

Some names differ only because individual words are abbreviated. For example, `DOOSAN HEAVY IND. & CONSTRUCTION` and `DOOSAN HEAVY INDUSTRIES & CONSTRUCTION COMPANY` refer to the same company.

We merged two names when they satisfied all the following conditions:

- They contain the same number of words.
- Their first word is identical, since this is usually the distinctive part of the name.
- Every other word is either identical or an abbreviation of at least three letters of the corresponding word.

This stage reduced the number of firms to 5,252.

**Third merging stage: shared PATSTAT identifiers**

The OECD and DOCDB identifiers already connect some of the names. However, we found that sharing an identifier is not always reliable evidence. For example, DOCDB identifier 52, named `HONDA MOTOR CO LTD`, also contains `TOSHIBA CORPORATION` and `DENSO CORPORATION`.

We therefore merged names sharing an identifier only when they also agreed with the name of that identifier, meaning that one of the two names begins with the other. Under this rule, `TOSHIBA ENERGY SYSTEMS & SOLUTIONS CORPORATION` joined `TOSHIBA CORPORATION` through the identifier named `TOSHIBA KK`, while the three companies in the previous example remained separate.

This stage reduced the number of firms to 5,238.

**Fourth merging stage: group names**

The first three stages had a limited effect because most fragmentation is not caused by spelling. It is caused by subsidiaries and branches, which usually carry the name of their parent group.

We therefore derived a group name from each firm by removing organisational words at the end of its name and `CHINA` at the beginning. For example, `CHINA HUANENG GROUP CORPORATION` produces the group name `HUANENG`. A subsidiary was then assigned to the group whose name it contains.

We also derived group names from `han_name`, provided that the OECD identifier was linked to only one `psn_name`. This was necessary for State Grid, whose most frequent name is `SGCC(STATE GRID CORPORATION OF CHINA)`. After removing the brackets only the abbreviation `SGCC` remains, while its `han_name` still provides the group name `STATE GRID`.

Without further conditions, common expressions such as `ELECTRIC POWER` would incorrectly act as parent companies. We therefore required each group name to contain at least one distinctive word, defined as a word of at least three letters that does not belong to any of the following lists.

| Word list | Words | Examples | Justification |
| --- | --- | --- | --- |
| Legal forms | 36 | `CORPORATION`, `LTD`, `GMBH` | Describe the legal status of a company. |
| Organisational words | 13 | `GROUP`, `HOLDING`, `BRANCH`, `INSTITUTE` | Describe the position of a unit within a group. |
| Sector words | 74 | `ELECTRIC`, `POWER`, `ENERGY`, `STORAGE` | Shared by many unrelated companies in our field. |
| Place names | 92 | `SHANGHAI`, `JIANGSU`, `JAPAN` | Identify a location, not an owner. |

The position of the group name also matters. We accepted a group name only where a parent company is normally mentioned:

| Position of the group name | Example | Assigned firm |
| --- | --- | --- |
| At the beginning of the name, or after a comma | `PANASONIC INTELLECTUAL PROPERTY` | Panasonic |
| After a place name | `SICHUAN HUANENG KANGDING HYDROPOWER COMPANY` | Huaneng |
| After `OF` | `NANJING POWER SUPPLY BRANCH OF STATE GRID JIANGSU ELECTRIC POWER COMPANY` | State Grid |

A group name appearing in any other position was not sufficient. For example, `CHINA SALT HUANENG ENERGY STORAGE TECHNOLOGY COMPANY` was not assigned to Huaneng.

When a name contained several group names, we selected the shortest one. This assigns all branches to `STATE GRID` instead of creating one firm for each provincial company.

**Exception: possible joint ventures**

The group-name rule creates a problem when a name contains two groups. For example, `TOSHIBA MITSUBISHI-ELECTRIC INDUSTRIAL SYSTEM CORPORATION` refers to both Toshiba and Mitsubishi Electric. Assigning its 41 families to either parent would be arbitrary.

We therefore kept a firm separate whenever one of its names contained a second group name. We did not apply this exception when the second name was:

- A place name, since `STATE GRID SHANGHAI MUNICIPAL ELECTRIC POWER COMPANY` is a branch of State Grid and not a joint venture.
- Another name of the same firm.
- A longer version of the first group name.

This rule also explains why Samsung SDI (68 families) remains separate from Samsung. `SDI` is also the name of an unrelated company in our dataset, so the name is treated as a possible joint venture. We kept this result because it follows from the general rule, and because Samsung SDI is the group's battery manufacturer and can be assessed as a firm of its own.

**Harmonisation summary**

| Stage | Change in number of firms | Firms remaining |
| --- | --- | --- |
| Applicant names (`psn_name`) | — | 5,336 |
| Identical cleaned names | −48 | 5,288 |
| Spelling variants | −36 | 5,252 |
| Shared PATSTAT identifiers | −14 | 5,238 |
| Group names | −935 | 4,303 |
| Joint-venture exception | +9 | 4,312 |

The following table shows the effect on some of the main firms. Each family was counted once per firm, even when it was filed under several names of that firm.

| Firm | Number of names | Families under its most frequent name | Families after harmonisation |
| --- | --- | --- | --- |
| State Grid | 563 | 1,641 | 4,054 |
| Huaneng | 77 | 241 | 524 |
| Sungrow | 4 | 195 | 219 |
| CATL | 4 | 167 | 179 |
| Panasonic | 5 | 143 | 155 |
| Hitachi | 14 | 91 | 122 |
| Siemens | 12 | 85 | 119 |
| General Electric | 3 | 77 | 83 |

The effect is largest for groups that file through many branches. State Grid's most frequent name covers only 40.5% of its families.

**Validation on a labelled benchmark**

We validated the procedure on the gold standard provided in the course (Tutorial 1), which contains 3,192 applicant names from PATSTAT manually assigned to 481 organisations.

We compared all possible pairs of names and calculated:

$$
Precision=\frac{TP}{TP+FP}
$$

$$
Recall=\frac{TP}{TP+FN}
$$

$$
F_1=\frac{2\cdot Precision\cdot Recall}{Precision+Recall}
$$

Where:

- $TP$ represents pairs of names correctly assigned to the same firm.
- $FP$ represents pairs of names incorrectly assigned to the same firm.
- $FN$ represents pairs of names belonging to the same organisation but assigned to different firms.

Our procedure merged 83,961 pairs, of which 82,651 were correct, out of 91,944 pairs that belong together.

| Method | Precision | Recall | F1 |
| --- | --- | --- | --- |
| `psn_name` without further harmonisation | 1.000 | 0.000 | 0.000 |
| Dictionary of legal forms | 0.996 | 0.006 | 0.011 |
| `cleanco` and dictionary of legal forms | 0.996 | 0.006 | 0.012 |
| Our procedure | 0.984 | 0.899 | 0.940 |

Removing legal forms alone recovers less than 1% of the pairs. Most names of an organisation belong to different companies of the same group, such as `NOKIA GRAETZ` and `NOKIA MOBILE PHONES (U.K.) LIMITED`, which cleaning alone cannot connect.

The gold standard contains no PATSTAT identifiers. The third merging stage and the group names derived from `han_name` could therefore not be validated in this way.

**Incremental ablation study of the harmonisation procedure**

To assess the contribution of each stage, we added them one at a time.

| Configuration | Firms in our dataset | Precision | Recall | F1 |
| --- | --- | --- | --- | --- |
| Identical cleaned names | 5,288 | 0.996 | 0.006 | 0.012 |
| + Spelling variants | 5,252 | 0.997 | 0.008 | 0.015 |
| + Shared PATSTAT identifiers | 5,238 | Not testable | Not testable | Not testable |
| + Group names | 4,303 | 0.968 | 0.907 | 0.937 |
| + Joint-venture exception | 4,312 | 0.984 | 0.899 | 0.940 |

The group-name stage is responsible for almost all the improvement in recall, increasing it from 0.8% to 90.7%. The joint-venture exception then recovers most of the lost precision at a small cost in recall.

We also removed individual rules from the final procedure to verify that each of them was necessary.

| Rule removed | Firms | F1 | Effect on our dataset |
| --- | --- | --- | --- |
| None (final procedure) | 4,312 | 0.940 | — |
| Removal of text in brackets | 4,337 | 0.940 | Sungrow is no longer merged with its subsidiaries. |
| Removal of `CHINA` at the beginning | 4,380 | 0.939 | Precision decreases from 0.984 to 0.979. |
| Group name after a place name | 4,392 | 0.936 | Sungrow decreases from 219 to 198 families. |
| Group name after `OF` | 4,539 | 0.940 | State Grid decreases from 4,054 to 3,438 families. |
| Group names derived from `han_name` | 4,480 | Not testable | State Grid is divided into its provincial companies. |
| Agreement with the identifier's name | 4,277 | Not testable | Samsung SDI is merged into Samsung and Toshiba increases from 97 to 133 families. |
| Joint-venture exception | 4,303 | 0.937 | Samsung SDI is merged into Samsung and Toshiba increases from 97 to 137 families. |

Removing the text in brackets and accepting group names after `OF` leave the F1 score practically unchanged but have a considerable effect on our dataset. This highlights a limitation of the gold standard, which does not capture naming patterns that are common among the Chinese groups in our field. We therefore considered both the benchmark and the effect on the largest firms in our field when deciding which rules to retain.

**Justification of the final procedure**

We considered three alternatives before selecting the final procedure.

| Alternative | Reason for rejection |
| --- | --- |
| Manual merging of known renames and translations, such as LSIS and LS ELECTRIC | Cannot be applied equally to all 5,336 names. |
| Accepting every shared OECD or DOCDB identifier | Some identifiers combine unrelated companies, as shown by the Honda example. |
| Accepting a group name only when the rest of the name is generic | Keeps almost every subsidiary separate, reducing F1 to 0.066. |

The final procedure increased F1 from 0.012 to 0.940 compared with the removal of legal forms alone, while keeping precision above 98%. It also records the rule and the evidence behind every merge, allowing each assignment to be verified.

**Remaining limitations and possible improvements**

**Ownership that is not visible in the name**

The procedure cannot identify subsidiaries whose names do not mention their parent company. For example, NARI belongs to State Grid but remains a separate firm. China Southern Power Grid is also not grouped with its subsidiaries, because its name contains only place names and sector words.

A commercial ownership database such as Orbis would solve this problem, but we did not have access to one.

**Renames, spin-offs and acquisitions**

Companies that changed their name remain separate. The main case is LSIS (77 families), which was [renamed LS ELECTRIC in 2020](https://www.asiae.co.kr/en/article/2020032410135513971) (23 families). Similarly, LG Chem and its battery spin-off LG Energy Solution are treated as two firms.

**Translated names**

Names written only in Chinese, Japanese or Korean characters are not connected to the corresponding English name. The same problem affects companies whose names were translated differently. For example, `SHANGHAI SUNLIGHT POWER SUPPLY COMPANY` (28 families) shares three families with Sungrow and may be one of its subsidiaries, but its name does not prove it.

**Incorrect merges**

Unrelated companies sharing a distinctive word can still be merged. For example, `GUANGDONG IDEAL POWER TECHNOLOGY DEVELOPMENT COMPANY` was assigned to the American company Ideal Power. Both have only one family, so the effect is negligible.

**Use of a single benchmark**

We used the same gold standard to compare alternative rules and to evaluate the final procedure. The reported F1 may therefore be slightly optimistic for our dataset.

A possible improvement would be to label a random sample of names from our own dataset and repeat the validation. Alternatively, the results could be compared with an algorithm designed for this task, such as [Terrorizer (Ascione & Sterzi, 2024)](https://arxiv.org/abs/2403.12083).
