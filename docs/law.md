<!-- Written by scripts/write_law.py from rules/georgia.json. Don't edit it by hand: run `uv run python scripts/write_law.py`. -->

# The Georgia law Every Heir applies

Georgia only. This is information, not legal advice.

Every Heir settles each death under the Georgia rule in force on the day of death. This page lists each rule era the engine knows, what it does under that era, and the statute text the era rests on, quoted word for word from the source. It's written from `rules/georgia.json`, SHA-256 `71a5502524f1b10e157c6bf154673cba1ba580e21695c95a77198505054181f9`.

Under every era the engine works the same way:

- With no descendants, a surviving spouse takes the whole estate when the era's rule covers them. An era that covers widows only refuses a husband (`spouse_not_covered`).
- What's left after the spouse's share splits equally among the child lines. A child who died first but left descendants is still a line, and that line's share passes down to them the same way.
- When every child died first and no spouse survived: if a child's descendants survive, the death is refused (`all_children_predeceased`), because the statute's rule for that case isn't modeled. If no descendant survives, an era that quotes the nearest-degree rule (`ga-ocga-53-2-1`, `ga-ocga-53-2-1-2022`) settles it on the nearest relatives by degree ([one page per rule](remote-heirs/README.md)), and an earlier era that settles deaths refuses it (`no_heirs_in_scope`), because it covers only a spouse and descendants.
- The shares of each death must add up to exactly 1, or the death rolls back.

Every refusal code, with a plain reason and a fix, is on [refusals.md](refusals.md) (data: [refusals.json](refusals.json)).

| Era | From | Before | What the engine does | Status |
| --- | --- | --- | --- | --- |
| `ga-before-1863` | 1700-01-01 | 1863-01-01 | Refuses every death in these dates (`unverified_era`). | Not verified: no quote from a primary source. |
| `ga-1863-widow-elects` | 1863-01-01 | 1968-04-08 | With descendants, the spouse counts as one more child line and takes that share, but never less than 1/5. A widow takes it only when the record shows she elected a child's part. After dower, or with no election, the land goes to the descendants. An unknown election is refused (`election_unknown`). The rule covers widows only, so a husband is refused (`spouse_not_covered`). With exactly 5 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares. | Verified, with a recorded check. |
| `ga-1968-gap` | 1968-04-08 | 1969-07-01 | Refuses every death in these dates (`rule_date_disputed`). | Refused: the 1968 act ending the widow's election was approved April 8, 1968 and has no effective-date section, while Seymour v. Presley (1977) applies the old rule to every widow whose husband died before July 1, 1969. |
| `ga-1969-widow-takes` | 1969-07-01 | 1982-11-01 | With descendants, the spouse counts as one more child line and takes that share, but never less than 1/5. The rule covers widows only, so a husband is refused (`spouse_not_covered`). With exactly 5 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares. | Verified, with a recorded check. |
| `ga-1982-ocga-53-4-2` | 1982-11-01 | 1985-07-01 | With descendants, the spouse counts as one more child line and takes that share, but never less than 1/5. The rule covers widows only, so a husband is refused (`spouse_not_covered`). With exactly 5 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares. | Verified, with a recorded check. |
| `ga-1985-ocga-53-4-2` | 1985-07-01 | 1998-01-01 | With descendants, the spouse counts as one more child line and takes that share, but never less than 1/4. With exactly 4 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares. | Verified, with a recorded check. |
| `ga-ocga-53-2-1` | 1998-01-01 | 2022-07-01 | With descendants, the spouse counts as one more child line and takes that share, but never less than 1/3. With no spouse and no line of descent, the nearest relatives take by degree: the parents, then the siblings and their lines, then the grandparents, then the uncles and aunts and their children, then the fewest steps up and down. | Verified, with a recorded check. |
| `ga-ocga-53-2-1-2022` | 2022-07-01 | 2027-01-01 | With descendants, the spouse counts as one more child line and takes that share, but never less than 1/3. With no spouse and no line of descent, the nearest relatives take by degree: the parents, then the siblings and their lines, then the grandparents, then the uncles and aunts and their children, then the fewest steps up and down. | Verified, with a recorded check. |

## Georgia law before the Code of 1863 (not verified)

`ga-before-1863`, from 1700-01-01 until 1863-01-01. Not verified: no quote from a primary source.

The verified sources begin with the Code of 1863, in force January 1, 1863.

Refuses every death in these dates (`unverified_era`).

## Code of 1863 through the Code of 1933: the widow elects a child's part or dower

`ga-1863-widow-elects`, from 1863-01-01 until 1968-04-08. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-02.

The same rule is quoted from the first and last Codes of the era, 1863 and 1933. The Revised Code of 1868, the Codes of 1873 and 1882, and the Civil Codes of 1895 and 1910 carry it too; their page images are for the person check. A widow takes a child's part only where the record shows she elected it (Reed v. Norman, 1924; Jones v. Federal Land Bank, 1939); after dower, or no election, the fee is the children's.

With descendants, the spouse counts as one more child line and takes that share, but never less than 1/5. A widow takes it only when the record shows she elected a child's part. After dower, or with no election, the land goes to the descendants. An unknown election is refused (`election_unknown`). The rule covers widows only, so a husband is refused (`spouse_not_covered`). With exactly 5 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares.

> If there are children, or those representing deceased children, the wife shall have a child's part, unless the shares exceed five in number, in which case the wife shall have one-fifth part of the estate. If the wife elects to take Her dower, she has no farther interest in the realty.

[Code of 1863 § 2452(3)](https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt), source file `sources/ia/code-1861/2452-3.txt`, SHA-256 `457e473d5cca48d7ff42101019b08a966db597bd0016cbef9385a929b99f8c84`.

> If the intestate dies without children, or the descendants of children, leaving a wife, the wife is his sole heir.

[Code of 1863 § 2452(2)](https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt), source file `sources/ia/code-1861/2452-2.txt`, SHA-256 `c2e401e8e5f8862bd16e7630523c359ff36b61e7db8e20d8f08674bfa5528708`.

> Children stand in the first degree from the intestate, and inherit equally all property of every description, accounting for advancements as hereinafter explained. Posthumous children stand upon the same footing with children in being upon all questions of inheritance. The lineal descendants of children stand in the place of their deceased parents ; and in all cases of inheritance from a lineal ancestor, the distribution is per stirpe and not per capita.

[Code of 1863 § 2452(4)](https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt), source file `sources/ia/code-1861/2452-4.txt`, SHA-256 `8be9d249ad233c26ed14413c0e7c3a91eed72dee584432f93eb91867b6f2787c`.

> If, upon death of the husband, there are children, or representatives of deceased children, the wife shall have a child's part, unless the shares exceed five in number, in which case the wife shall have one-fifth part of the estate. If the wife shall elect to take her dower she shall have no further interest in the realty.

[Code of 1933 § 113-903(3)](https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt), source file `sources/ia/code-1933/113-903-3.txt`, SHA-256 `d321a2f5ebb4b7c9c8718a1d02f1d774ca984b9ec31496f2eec06448ed161d0e`.

> Upon the death of the husband without lineal descendants, the wife is his sole heir, and upon the payment of his debts, if any, may take possession of his estate without administration.

[Code of 1933 § 113-903(1)](https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt), source file `sources/ia/code-1933/113-903-1.txt`, SHA-256 `fb9938054d76e9fd6d984d342d86f24d271d78e72f1fa2144629109d66952811`.

> Children shall stand in the. first degree from the intestate and inherit equally all property of every description, accounting for advancements as hereinafter provided. Posthumous children shall stand upon the same footing with children in being upon all questions of inheritance. The lineal descendants of children shall stand in the place of their deceased parents, but in all cases of inheritance from a lineal ancestor the distribution is per stirpes and not per capita.

[Code of 1933 § 113-903(4)](https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt), source file `sources/ia/code-1933/113-903-4.txt`, SHA-256 `2045a925ae944b2d810bffa3b6e2b1e51965d8421316da4df7195d00a688e3f3`.

> This Code shall take effect on the first day of January,

[Revised Code of 1867 § 2](https://archive.org/download/codeofstateofgeo1867clar/codeofstateofgeo1867clar_djvu.txt), source file `sources/ia/code-1867-copy2/section-2.txt`, SHA-256 `059f69947be4a425ef281ac51256cd003d4222e32d8c2e6d8bc6ee01ed5bbd73`.

> day of January, 1863.

[Code of 1873 § 2](https://archive.org/download/codeofstateofgeo00prep/codeofstateofgeo00prep_djvu.txt), source file `sources/ia/code-1873/section-2.txt`, SHA-256 `c83b52283d156500ae35df6e4e5dd5fc06e47fadf07d24751e2a8fb7c98b995f`.

## April 8, 1968 to June 30, 1969: the start of the 1968 change is disputed

`ga-1968-gap`, from 1968-04-08 until 1969-07-01. Refused: the 1968 act ending the widow's election was approved April 8, 1968 and has no effective-date section, while Seymour v. Presley (1977) applies the old rule to every widow whose husband died before July 1, 1969.

Refuses every death in these dates (`rule_date_disputed`).

> Approved April 8, 1968.

[Ga. L. 1968, p. 1094](https://dlg.usg.edu/record/dlg_zlgl_294876715/fulltext.text), source file `sources/dlg/ga-laws-1968/act-1048-approved.txt`, SHA-256 `9b1af6d9dbfc045a8633011a2e3b527a9a4242b31e932a6bb7875ac038f9c412`.

> The above quoted section relates to all elections of widows whose husbands died intestate prior to July 1, 1969.

[Seymour v. Presley, 239 Ga. 572 (1977)](https://static.case.law/ga/239/cases/0572-01.json), source file `sources/cap/ga-239-572-seymour-v-presley.json`, SHA-256 `0b2d3616dacc011e5c344d8e5793b8107a62544f3ef2e68d6313552493d38059`.

## 1969 to 1982: the widow takes a child's part with no election

`ga-1969-widow-takes`, from 1969-07-01 until 1982-11-01. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-02.

Rules 1 and 4 of Code of 1933 § 113-903 stayed in force; the 1968 act replaced rule 3. Dower was abolished by Ga. L. 1969, p. 123, approved March 26, 1969, so no widow in this era could elect it. Amendment search completed 2026-12-02: no act 1969-07-01 to 1982-10-31 changes the spouse share.

With descendants, the spouse counts as one more child line and takes that share, but never less than 1/5. The rule covers widows only, so a husband is refused (`spouse_not_covered`). With exactly 5 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares.

> (3) If, upon the death of the husband, there are children, or representatives of deceased children, the wife shall have a child's part, unless the shares exceed five in number, in which case the wife shall have one-fifth part of the estate. No election by the wife shall be necessary to entitle her to such portion of the husband's estate, but she shall be entitled thereto as a matter of law, unless she shall, within twelve months from the death of the husband, notify the administrator that she elects to take her dower, or, if there be no administrator, file such notice in the office of the ordinary of the county. If such notice is given, the wife shall have no interest in the realty beyond her dower rights, but such election shall not affect her rights under this section with respect to the personal property of the decedent.

[Code of 1933 § 113-903(3), as enacted by Ga. L. 1968, p. 1093](https://dlg.usg.edu/record/dlg_zlgl_294876715/fulltext.text), source file `sources/dlg/ga-laws-1968/act-1048.txt`, SHA-256 `1aa2cdd9f1a9b47738ab6dc5e2028c896d7551bf7036de8c69eaaa76072c0835`.

> Upon the death of the husband without lineal descendants, the wife is his sole heir, and upon the payment of his debts, if any, may take possession of his estate without administration.

[Code of 1933 § 113-903(1)](https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt), source file `sources/ia/code-1933/113-903-1.txt`, SHA-256 `fb9938054d76e9fd6d984d342d86f24d271d78e72f1fa2144629109d66952811`.

> Children shall stand in the. first degree from the intestate and inherit equally all property of every description, accounting for advancements as hereinafter provided. Posthumous children shall stand upon the same footing with children in being upon all questions of inheritance. The lineal descendants of children shall stand in the place of their deceased parents, but in all cases of inheritance from a lineal ancestor the distribution is per stirpes and not per capita.

[Code of 1933 § 113-903(4)](https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt), source file `sources/ia/code-1933/113-903-4.txt`, SHA-256 `2045a925ae944b2d810bffa3b6e2b1e51965d8421316da4df7195d00a688e3f3`.

> Section 1. The right of dower is hereby abolished.

[Ga. L. 1969, p. 123, § 1](https://dlg.usg.edu/record/dlg_zlgl_303814975/fulltext.text), source file `sources/dlg/ga-laws-1969/act-139.txt`, SHA-256 `90bf96cc3f3e8139a7d7fa4d4d63490c9a2b716434f2f51ce4e177a02837d660`.

> The above quoted section relates to all elections of widows whose husbands died intestate prior to July 1, 1969.

[Seymour v. Presley, 239 Ga. 572 (1977)](https://static.case.law/ga/239/cases/0572-01.json), source file `sources/cap/ga-239-572-seymour-v-presley.json`, SHA-256 `0b2d3616dacc011e5c344d8e5793b8107a62544f3ef2e68d6313552493d38059`.

> Section 1. Unless a different effective date is specified in an Act, any Act approved by the Governor or becoming law without his approval on or after the first day of January and prior to the first day of July of a calendar year, shall become effective on said first day of July, and any Act approved by the Governor or becoming law without his approval on or after the first day of July and prior to the first day of January of the immediately succeeding calendar year, shall become effective on said first day of January.

[Ga. L. 1968, pp. 1364-1365, Section 1](https://dlg.usg.edu/record/dlg_zlgl_294876715/fulltext.text), source file `sources/dlg/ga-laws-1968/act-1170.txt`, SHA-256 `f54dfa162f2603975d391b50b873ba6f0a5ccc9b42bcb93ee558eb2b8ae5278c`.

> Section 1. Unless a different effective date is specified in an Act, any Act approved by the Governor or becoming law without his approval on or after the first day of January and prior to the first day of July of a calendar year, shall become effective on said first day of July, and any Act approved by the Governor or becoming law without out his approval on or after the first day of July and prior to the first day of January of the immediately succeeding calendar year, shall become effective on said first day of January. The provisions of this section shall not apply to local legislation nor to resolutions intended to have the effect of law.

[Ga. L. 1969, pp. 7-8, Section 1 as restated](https://dlg.usg.edu/record/dlg_zlgl_303814975/fulltext.text), source file `sources/dlg/ga-laws-1969/act-1.txt`, SHA-256 `475720cdd85611e6f58f44fd2c343f5a5e1857311948109eec4debdf4750b35c`.

> Section 3. All laws and parts of laws in conflict with this Act are hereby repealed.

[Ga. L. 1969, p. 124, § 3](https://dlg.usg.edu/record/dlg_zlgl_303814975/fulltext.text), source file `sources/dlg/ga-laws-1969/act-139.txt`, SHA-256 `90bf96cc3f3e8139a7d7fa4d4d63490c9a2b716434f2f51ce4e177a02837d660`.

> Approved March 26, 1969.

[Ga. L. 1969, p. 124](https://dlg.usg.edu/record/dlg_zlgl_303814975/fulltext.text), source file `sources/dlg/ga-laws-1969/act-139-approved.txt`, SHA-256 `93c6b99b19ec662c2d4f1c41281314cdf6d1f64694870062d9a07e64350fdcdb`.

## 1982 Official Code. A widow takes a child's part.

`ga-1982-ocga-53-4-2`, from 1982-11-01 until 1985-07-01. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-03.

The 1982 Code text comes from search snippets of two printings, Google Books volumes OBhKAQAAIAAJ and mM9JAQAAIAAJ. No page image was available. Ga. L. 1975, p. 797 and Ga. L. 1977, p. 201 changed adoption only. The engine doesn't model adoption: a child link counts as a birth child, and the settlement says so as an assumption. O.C.G.A. 53-4-3 continues past the quoted clause with an exception for a wife's separate estate when children survive; the engine refuses every husband in this era (spouse_not_covered).

With descendants, the spouse counts as one more child line and takes that share, but never less than 1/5. The rule covers widows only, so a husband is refused (`spouse_not_covered`). With exactly 5 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares.

> deceased children, the wife shall have a child's part, unless the shares

[O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> the wife shall have a child's part, unless the shares exceed five in number

[O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> in which case the wife shall have one-fifth part of the estate; (3)

[O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> If, upon the death of the husband, there are children or

[O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> (1) Upon the death of the husband without lineal descendants, the wife is his sole heir and upon the

[O.C.G.A. § 53-4-2(1) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> Children shall stand in the first degree from the intestate and inherit

[O.C.G.A. § 53-4-2(4) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> lineal descendants of children shall stand in the place of their deceased parents

[O.C.G.A. § 53-4-2(4) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> the distribution is per stirpes and not per capita; (5)

[O.C.G.A. § 53-4-2(4) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> Upon the death of the wife, the husband is her sole heir and, upon payment of her individual debts, if any, may take possession of her estate without

[O.C.G.A. § 53-4-3 (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> shall take effect on November 1, 1982

[Ga. L. 1981, Ex. Sess., p. 9, Section 5](https://dlg.usg.edu/record/dlg_zlgl_427010381/fulltext.text), source file `sources/dlg/ga-laws-1981-ex/act-1-section-5.txt`, SHA-256 `7cdbf75b64a806f12104aeea8b6e1fe31f0ca31cb2f15bdab6dcdbe342593681`.

## 1985 amendment. Either surviving spouse takes a child's part.

`ga-1985-ocga-53-4-2`, from 1985-07-01 until 1998-01-01. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-03.

The 1985 act replaced paragraphs (1) and (2) and repealed the separate rule for a surviving husband. Paragraph (4) still governs descendants. Act 685 lets the surviving spouse renounce the share within nine months. The engine doesn't model renunciation and assumes none.

With descendants, the spouse counts as one more child line and takes that share, but never less than 1/4. With exactly 4 child lines and a spouse who takes, the death is refused (`shares_count_unsettled`): whether the statute's count of shares includes the spouse isn't settled, and the two readings give different shares.

> (2) If, upon the death of the husband or wife, there are children or representatives of deceased children, the surviving spouse shall have a child's part, unless the shares exceed four in number, in which case the surviving spouse shall have one-fourth part of the estate

[Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(2))](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-section-1.txt`, SHA-256 `160e4fc37a8d9c000449ec39ddd1387b6c6c361c9fff3a4a4bedee76c707a881`.

> (1) Upon the death of the husband or wife without lineal descendants, the surviving spouse is the sole heir and upon payment of that deceased spouse's debts, if any, may take possession of the estate without administration;

[Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(1))](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-section-1.txt`, SHA-256 `160e4fc37a8d9c000449ec39ddd1387b6c6c361c9fff3a4a4bedee76c707a881`.

> No election by the surviving spouse shall be necessary to entitle that spouse to the portion of the estate allowed by this paragraph

[Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(2))](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-section-1.txt`, SHA-256 `160e4fc37a8d9c000449ec39ddd1387b6c6c361c9fff3a4a4bedee76c707a881`.

> is amended by striking paragraphs (1) and (2) of Code Section 53-4-2, relating to heirs upon the death of the husband or wife, and inserting in their place new paragraphs (1) and (2)

[Ga. L. 1985, p. 1258, Section 1](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-section-1.txt`, SHA-256 `160e4fc37a8d9c000449ec39ddd1387b6c6c361c9fff3a4a4bedee76c707a881`.

> Children shall stand in the first degree from the intestate and inherit

[O.C.G.A. § 53-4-2(4) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> lineal descendants of children shall stand in the place of their deceased parents

[O.C.G.A. § 53-4-2(4) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> the distribution is per stirpes and not per capita; (5)

[O.C.G.A. § 53-4-2(4) (1982). 1982 Official Code, read from search snippets of two printings. No page image.](https://books.google.com/books?id=OBhKAQAAIAAJ), source file `sources/ga-1982-ocga/OBhKAQAAIAAJ.json`, SHA-256 `86f9e68f86f3987e12412ae196b2b2968804b743873fe4e75cc3b2d0d603228d`.

> repealing Code Section 53-4-3

[Ga. L. 1985, p. 1258, Section 2](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-section-2.txt`, SHA-256 `da12c8a40bd940cdd1804bdf0e742b35e61f450265087db88b1e4ab5d63e01a6`.

> This Act shall become effective upon July 1, 1985, and shall apply in all cases in which a person dies intestate on or after July 1, 1985.

[Ga. L. 1985, p. 1259, Section 3](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-section-3.txt`, SHA-256 `b1ff47f66765e16682c5e1ad712e5d3ae4bfa4a411f8b61a1657326aa55d56cb`.

> Approved April 10, 1985.

[Ga. L. 1985, p. 1259, approval line](https://dlg.usg.edu/record/dlg_ggpd_y-ga-bl407-b1985-bv-p1/fulltext.text), source file `sources/dlg/ga-laws-1985/act-685-approved.txt`, SHA-256 `78de95573e3856f8f6c5a8a7669bf59e4aed63caa55887e02f16e98e9882463e`.

## O.C.G.A. § 53-2-1 (Revised Probate Code of 1998), text as of Code release 85 (2022.07)

`ga-ocga-53-2-1`, from 1998-01-01 until 2022-07-01. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-04. Stephen Sookra also read the O.C.G.A. 53-2-1(b)(2), O.C.G.A. 53-2-1(c)(2), O.C.G.A. 53-2-1(c)(4), O.C.G.A. 53-2-1(c)(5), O.C.G.A. 53-2-1(c)(6), O.C.G.A. 53-2-1(c)(7), O.C.G.A. 53-2-1(c)(8) quotes, on 2026-12-04. Before the era's quotes changed on 2026-12-04, the O.C.G.A. 53-2-1(c)(1), O.C.G.A. 53-2-1(c)(3), O.C.G.A. 53-2-1(b)(1), O.C.G.A. 53-1-1(b) quotes were cross-checked by a Claude session Stephen delegated the check to, on 2026-12-02, and Stephen Sookra read the O.C.G.A. 53-2-1(c)(1), O.C.G.A. 53-2-1(c)(3), O.C.G.A. 53-2-1(b)(1) quotes, on 2026-12-02.

The Code text checked here is release 85, dated 2022.07. Deaths from 2022-07-01 settle under ga-ocga-53-2-1-2022, which carries the same text on release 86.

With descendants, the spouse counts as one more child line and takes that share, but never less than 1/3. With no spouse and no line of descent, the nearest relatives take by degree: the parents, then the siblings and their lines, then the grandparents, then the uncles and aunts and their children, then the fewest steps up and down.

> If the decedent is also survived by any child or other descendant, the spouse shall share equally with the children, with the descendants of any deceased child taking that child’s share, per stirpes; provided, however, that the spouse’s portion shall not be less than a one-third share;

[O.C.G.A. 53-2-1(c)(1)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Upon the death of an individual who is survived by a spouse but not by any child or other descendant, the spouse is the sole heir.

[O.C.G.A. 53-2-1(c)(1)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Children of the decedent are in the first degree, and those who survive the decedent shall share the estate equally, with the descendants of any deceased child taking, per stirpes, the share that child would have taken if in life;

[O.C.G.A. 53-2-1(c)(3)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Children of the decedent who are born after the decedent’s death are considered children in being at the decedent’s death, provided they were conceived prior to the decedent’s death, were born within ten months of the decedent’s death, and survived 120 hours or more after birth;

[O.C.G.A. 53-2-1(b)(1)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> The half-blood, whether on the maternal or paternal side, are considered equally with the whole-blood, so that the children of any common parent are treated as brothers and sisters to each other.

[O.C.G.A. 53-2-1(b)(2)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> If the decedent is not survived by a spouse, the heirs shall be those relatives, as provided in this Code section, who are in the nearest degree to the decedent in which there is any survivor;

[O.C.G.A. 53-2-1(c)(2)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Parents of the decedent are in the second degree, and those who survive the decedent shall share the estate equally;

[O.C.G.A. 53-2-1(c)(4)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Siblings of the decedent are in the third degree, and those who survive the decedent shall share the estate equally, with the descendants of any deceased sibling taking, per stirpes, the share that sibling would have taken if in life;

[O.C.G.A. 53-2-1(c)(5)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> provided, however, that, subject to the provisions of paragraph (1) of subsection (f) of Code Section 53-1-20, if no sibling survives the decedent, the nieces and nephews who survive the decedent shall take the estate in equal shares, with the descendants of any deceased niece or nephew taking, per stirpes, the share that niece or nephew would have taken if in life;

[O.C.G.A. 53-2-1(c)(5)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Grandparents of the decedent are in the fourth degree, and those who survive the decedent shall share the estate equally;

[O.C.G.A. 53-2-1(c)(6)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Uncles and aunts of the decedent are in the fifth degree, and those who survive the decedent shall share the estate equally, with the children of any deceased uncle or aunt taking, per stirpes, the share that uncle or aunt would have taken if in life;

[O.C.G.A. 53-2-1(c)(7)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> provided, however, that, subject to the provisions of paragraph (1) of subsection (f) of Code Section 53-1-20, if no uncle or aunt of the decedent survives the decedent, the first cousins who survive the decedent shall share the estate equally;

[O.C.G.A. 53-2-1(c)(7)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> The more remote degrees of kinship shall be determined by counting the number of steps in the chain from the relative to the closest common ancestor of the relative and decedent and the number of steps in the chain from the common ancestor to the decedent. The sum of the steps in the two chains shall be the degree of kinship, and the surviving relatives with the lowest sum shall be in the nearest degree and shall share the estate equally.

[O.C.G.A. 53-2-1(c)(8)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Except as otherwise provided by law, the provisions contained in this chapter and Chapters 2 through 11 of this title shall be effective on January 1, 1998; provided, however, that no vested rights of title, year’s support, succession, or inheritance shall be impaired.

[O.C.G.A. 53-1-1(b)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-1-1.txt`, SHA-256 `8fb93d551cea36289587bed86ea6119eee373bfa95621cffaf49ad07c9eb9bc4`.

## O.C.G.A. § 53-2-1 (Revised Probate Code of 1998), text as of Code release 86 (2022.11), checked against the acts of 2023 to 2026

`ga-ocga-53-2-1-2022`, from 2022-07-01 until 2027-01-01. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-04. Stephen Sookra also read the O.C.G.A. 53-2-1(b)(2), O.C.G.A. 53-2-1(c)(2), O.C.G.A. 53-2-1(c)(4), O.C.G.A. 53-2-1(c)(5), O.C.G.A. 53-2-1(c)(6), O.C.G.A. 53-2-1(c)(7), O.C.G.A. 53-2-1(c)(8) quotes, on 2026-12-04. Before the era's quotes changed on 2026-12-04, the O.C.G.A. 53-2-1(c)(1), O.C.G.A. 53-2-1(c)(3), O.C.G.A. 53-2-1(b)(1), O.C.G.A. 53-1-1(b), Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-27(b), Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-3(1), Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-3(2)(A)(vi), Ga. L. 2025, HB 327, Section 34, Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-3(2)(A) quotes were cross-checked by a Claude session Stephen delegated the check to, on 2026-12-03.

HB 327 (2025), effective July 1, 2025, rewrote 53-2-2 to 53-2-5 and added 53-2-9: when a child born out of wedlock inherits, how a father is proved, and children from assisted reproduction. It doesn't change 53-2-1, and it says 53-2-1(b)(1) still applies. The engine doesn't model those sections. It states each child's eligibility as an assumption. SB 135 (2023) changed paternity testing standards, which bear on proof, not on shares.

With descendants, the spouse counts as one more child line and takes that share, but never less than 1/3. With no spouse and no line of descent, the nearest relatives take by degree: the parents, then the siblings and their lines, then the grandparents, then the uncles and aunts and their children, then the fewest steps up and down.

> If the decedent is also survived by any child or other descendant, the spouse shall share equally with the children, with the descendants of any deceased child taking that child’s share, per stirpes; provided, however, that the spouse’s portion shall not be less than a one-third share;

[O.C.G.A. 53-2-1(c)(1)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Upon the death of an individual who is survived by a spouse but not by any child or other descendant, the spouse is the sole heir.

[O.C.G.A. 53-2-1(c)(1)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Children of the decedent are in the first degree, and those who survive the decedent shall share the estate equally, with the descendants of any deceased child taking, per stirpes, the share that child would have taken if in life;

[O.C.G.A. 53-2-1(c)(3)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Children of the decedent who are born after the decedent’s death are considered children in being at the decedent’s death, provided they were conceived prior to the decedent’s death, were born within ten months of the decedent’s death, and survived 120 hours or more after birth;

[O.C.G.A. 53-2-1(b)(1)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> The half-blood, whether on the maternal or paternal side, are considered equally with the whole-blood, so that the children of any common parent are treated as brothers and sisters to each other.

[O.C.G.A. 53-2-1(b)(2)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> If the decedent is not survived by a spouse, the heirs shall be those relatives, as provided in this Code section, who are in the nearest degree to the decedent in which there is any survivor;

[O.C.G.A. 53-2-1(c)(2)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Parents of the decedent are in the second degree, and those who survive the decedent shall share the estate equally;

[O.C.G.A. 53-2-1(c)(4)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Siblings of the decedent are in the third degree, and those who survive the decedent shall share the estate equally, with the descendants of any deceased sibling taking, per stirpes, the share that sibling would have taken if in life;

[O.C.G.A. 53-2-1(c)(5)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> provided, however, that, subject to the provisions of paragraph (1) of subsection (f) of Code Section 53-1-20, if no sibling survives the decedent, the nieces and nephews who survive the decedent shall take the estate in equal shares, with the descendants of any deceased niece or nephew taking, per stirpes, the share that niece or nephew would have taken if in life;

[O.C.G.A. 53-2-1(c)(5)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Grandparents of the decedent are in the fourth degree, and those who survive the decedent shall share the estate equally;

[O.C.G.A. 53-2-1(c)(6)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Uncles and aunts of the decedent are in the fifth degree, and those who survive the decedent shall share the estate equally, with the children of any deceased uncle or aunt taking, per stirpes, the share that uncle or aunt would have taken if in life;

[O.C.G.A. 53-2-1(c)(7)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> provided, however, that, subject to the provisions of paragraph (1) of subsection (f) of Code Section 53-1-20, if no uncle or aunt of the decedent survives the decedent, the first cousins who survive the decedent shall share the estate equally;

[O.C.G.A. 53-2-1(c)(7)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> The more remote degrees of kinship shall be determined by counting the number of steps in the chain from the relative to the closest common ancestor of the relative and decedent and the number of steps in the chain from the common ancestor to the decedent. The sum of the steps in the two chains shall be the degree of kinship, and the surviving relatives with the lowest sum shall be in the nearest degree and shall share the estate equally.

[O.C.G.A. 53-2-1(c)(8)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-2-1.txt`, SHA-256 `218326a2469a0b52f50acfc3ada067cb68d67af840e7046b9ca617367563fc6d`.

> Except as otherwise provided by law, the provisions contained in this chapter and Chapters 2 through 11 of this title shall be effective on January 1, 1998; provided, however, that no vested rights of title, year’s support, succession, or inheritance shall be impaired.

[O.C.G.A. 53-1-1(b)](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r86/gov.ga.ocga.title.53.html), source file `sources/ocga/r86/53-1-1.txt`, SHA-256 `8fb93d551cea36289587bed86ea6119eee373bfa95621cffaf49ad07c9eb9bc4`.

> the requirements of paragraph (1) of subsection (b) of Code Section 53-2-1 shall remain

[Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-27(b)](https://gov.georgia.gov/document/2025-signed-legislation/hb-327/download), source file `sources/ga-laws/2025-hb327.txt`, SHA-256 `e7d64d18669017b3d1cb645002d42d446eabddf2869cb38488b22384e87f1e3b`.

> A child born out of wedlock may inherit in the same manner as though legitimate

[Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-3(1)](https://gov.georgia.gov/document/2025-signed-legislation/hb-327/download), source file `sources/ga-laws/2025-hb327.txt`, SHA-256 `e7d64d18669017b3d1cb645002d42d446eabddf2869cb38488b22384e87f1e3b`.

> There is other clear and convincing evidence that the child is the child of the

[Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-3(2)(A)(vi)](https://gov.georgia.gov/document/2025-signed-legislation/hb-327/download), source file `sources/ga-laws/2025-hb327.txt`, SHA-256 `e7d64d18669017b3d1cb645002d42d446eabddf2869cb38488b22384e87f1e3b`.

> Said title is further amended by revising Code Section 53-2-2, which is reserved, as follows:

[Ga. L. 2025, HB 327, Section 34](https://gov.georgia.gov/document/2025-signed-legislation/hb-327/download), source file `sources/ga-laws/2025-hb327.txt`, SHA-256 `e7d64d18669017b3d1cb645002d42d446eabddf2869cb38488b22384e87f1e3b`.

> A child born out of wedlock may not inherit from or through the child's father,

[Ga. L. 2025, HB 327, revising O.C.G.A. 53-2-3(2)(A)](https://gov.georgia.gov/document/2025-signed-legislation/hb-327/download), source file `sources/ga-laws/2025-hb327.txt`, SHA-256 `e7d64d18669017b3d1cb645002d42d446eabddf2869cb38488b22384e87f1e3b`.

## O.C.G.A. 53-10-2 (Uniform Simultaneous Death Act in Georgia, Revised Probate Code of 1998), text as of Code release 85 (2022)

`ga-ocga-53-10-2`, from 1998-01-01, still in force. Verified, and every quote was cross-checked by a Claude session Stephen delegated the check to, on 2026-12-02.

When the record shows two people died and no evidence shows who died first, each estate is settled as if its owner outlived the other. A death in dates no single read rule covers is refused (`simultaneous_death_rule_unread`). When the record doesn't show whether an heir outlived the person who died, that death is refused (`survivorship_unclear`).

> When the title to property or the devolution of property depends upon priority of death and there is no sufficient evidence that the individuals have died other than simultaneously, the property of each individual shall be disposed of as if that individual had survived, except as provided otherwise in this chapter.

[O.C.G.A. 53-10-2](https://unicourt.github.io/cic-code-ga/transforms/ga/ocga/r85/gov.ga.ocga.title.53.html), source file `sources/ocga/r85/53-10-2.txt`, SHA-256 `a720b3ff94b2c53e7a41e6c1314746038817f04cfc6495276f6eb922eee25757`.
