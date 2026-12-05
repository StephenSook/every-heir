# Every Heir and Georgia's practice-of-law rules

Draft for review, 2026-12-04. Not legal advice. This note is not a legal opinion, and it does not say Every Heir is lawful. It says what Every Heir does, what it does not do, and which words of Georgia law each choice lines up with. The Supreme Court of Georgia decides what the practice of law is. A Georgia lawyer should review this note before anyone relies on it.

## What Georgia law says

Each quote is under 15 words, from an official or authoritative page, read on 2026-12-04.

**Who decides.** Source: In re UPL Advisory Opinion 2003-2, 277 Ga. 472 (2003), copy hosted by the State Bar of Georgia: https://www.gabar.org/docs/default-source/programs-pdf/in-re-upl-advisory-opinion-2003-2-277-ga-472-%282003%29.pdf?sfvrsn=65963c93_1

- The Supreme Court of Georgia holds "the inherent and exclusive authority to govern the practice of law in Georgia."
- It says "the language of this statute does not control the practice of law in Georgia."
- So the statute below is a guide. Court rulings can reach further.

**O.C.G.A. 15-19-50, the practice of law defined.** It lists six things:

1. Representing people in court, and preparing court papers.
2. Conveyancing.
3. Preparing legal instruments that secure a legal right.
4. Opinions on whether a title to property is valid.
5. Giving any legal advice.
6. Any action taken for others in a matter connected with the law.

The 2003 opinion summarizes items 2 to 5: "practice of law includes conveyancing, preparation of legal instruments of all kinds", "rendering of opinions as to the validity or invalidity of titles", and "giving of any legal advice". The full wording of items 1 and 6 was read only on Justia, an unofficial copy: https://law.justia.com/codes/georgia/title-15/chapter-19/article-3/section-15-19-50/

**O.C.G.A. 15-19-51, the prohibition.** Source: Georgia Attorney General, Official Opinion 2023-1, https://law.georgia.gov/opinions/2023-1. Full text (unofficial): https://law.justia.com/codes/georgia/title-15/chapter-19/article-3/section-15-19-51/

- It bars a non-lawyer from "representing anyone other than him/herself before a judicial body".
- It bars "holding him/herself out to the public as entitled to practice law".
- It bars "furnishing or rendering legal advice, services, attorneys or counsel".
- "Violation of the Code section is a misdemeanor."

**O.C.G.A. 15-19-52, acting in your own matter.**

- The State Bar lists it as "Lawful acts by parties involved": https://www.gabar.org/programs/unlicensed-practice-of-law/upl-rules-and-statutes
- The 2003 opinion says "non-lawyers may conduct pro se those transactions" in 15-19-50 "to which they are a party."
- On Justia (unofficial), the section also lets a person draw an instrument for someone else only without a fee, at that person's request and under their direction: https://law.justia.com/codes/georgia/title-15/chapter-19/article-3/section-15-19-52/
- The same State Bar page lists 15-19-60, "Consumer action for damages for violations".

**Information or advice, as the courts tell their own staff.** Both sources below are written for court staff, not for software.

- A Judicial Council of Georgia counter card, "Reviewed by" the State Bar's "Unlicensed Practice of Law Counsel": https://jcaoc.georgiacourts.gov/wp-content/uploads/2024/04/UPL-Counter-Card.pdf
  - "Legal information explains the law and the legal system in general terms." "It is not case-specific."
  - "Legal advice applies the law to a particular situation." "It recommends the best course of action for that situation".
- The clerk guidelines printed with the Uniform Magistrate Court Rules: https://georgiacourts.gov/wp-content/uploads/2024/02/UNIFORM-MAGISTRATE-COURT-RULES-2022_05_06.pdf
  - "Court staff should not apply the law to the facts of a given case".
  - Staff shall not "Predict the outcome of a particular case, strategy, or action."

**Self-help software.** CANNOT VERIFY. This search found no Georgia statute, court rule, UPL advisory opinion or Supreme Court decision about self-help software, form tools or legal information sites. The State Bar's list of UPL advisory opinions covers other topics, such as "Preparing and executing a deed of conveyance" and "Preparing documents to establish a corporation": https://www.gabar.org/programs/unlicensed-practice-of-law/upl-advisory-opinions

## What Every Heir does and does not do

| Design choice | What it does | Georgia terms it lines up with | Where in the repo |
| --- | --- | --- | --- |
| No advice | It says who holds what share under the facts entered and the statute in force on each death date. It never says what anyone should do, sign, file or sell. Lawyer questions may not say "should", "you must", "file" or "sue". | 15-19-50(5), 15-19-51 "rendering legal advice". Counter card: advice "recommends the best course of action". | `web/src/ui/lawyer-questions.test.ts`, `web/src/ui/limits.ts` |
| Statute line beside every share | Each share step shows the quoted statute words, the citation and a link to the source. The reader can check the law, not trust the tool. | Closer to "explains the law" than to an unexplained answer. | `web/src/ui/StatuteQuote.tsx`, `tests/test_engine.py`, `tests/test_holdings_command.py` |
| Refusals with reasons | When the record is unclear, it gives no figure and names why (53 codes). Where it knows the law has two readings, it refuses (`shares_count_unsettled`, `rule_date_disputed`). | Avoids predicting an outcome the law leaves open. | `docs/refusals.json`, `tests/test_refusals.py` |
| "Ask your lawyer" questions | The web worksheet and the phone worksheets end with the same questions for a lawyer. They send the reader to a lawyer, and name none. | It does not furnish attorneys or counsel (15-19-51). The App Store builds up to 1.2 (11) predate them. | `web/src/ui/lawyer-questions.ts`, `tests/test_web_copy.py` |
| Nothing sent anywhere | On the web, what you type stays in the tab. The phone apps make no network call. No one at Every Heir sees a family. | No action taken for others (15-19-50(6)): nobody acts on the family's behalf. | `web/tests/e2e/network.e2e.ts`, `ios/scripts/guards.py`, `android/scripts/check-apk.sh` |
| No fee | The web page has no account and no payment. The App Store listing price is "Free". | The 15-19-52 fee condition (unofficial text) is never reached. | `ios/app-store/listing.json` |
| No representation | It never appears for anyone, contacts a court, calls itself a lawyer or law office, or says it gives legal advice. Every share view says "Not legal advice". | 15-19-51 court appearance and holding out. | `web/tests/e2e/georgia-line.e2e.ts`, `ios/app-store/check_listing.py` |
| No papers for filing | No petition, deed, affidavit or court form. The worksheet is a list of shares to bring to a lawyer. It is never filed by the tool. | 15-19-50(1) court papers, (2) conveyancing, (3) legal instruments. | `web/src/ui/Worksheet.tsx` |

## Where the line is closest

- **Share figures and title opinions.** A share like "J. C. Reed 5/8" is a statement about who holds land, which sits near 15-19-50(4), opinions on title. Every Heir does not say any title is valid or clear. The web worksheet says "Owners under the facts entered here. A lawyer confirms who must sign." A typed family's worksheet adds "No sale or gift by an heir is recorded, and deeds are not read."
- **One family's facts.** The counter card calls applying the law to a particular situation legal advice. Every Heir does work out one family's shares from facts that family enters. It does not recommend a course of action, and it is meant for a family working out its own land. Whether that is self-help in one's own matter (15-19-52) or advice is a question for a Georgia lawyer.
- **Running it for someone else.** A person who uses Every Heir to work out another family's shares, especially for pay, may be taking action for others under 15-19-50(6). The tool cannot stop that. It is a reason the tool takes no fee and names no preparer.
- **Blank lines.** Each owner section has blanks for address and age, facts a probate petition asks for. The worksheet is not that petition and is not formatted for filing.

## Open items

1. A Georgia lawyer reviews this note. The State Bar's UPL Standing Committee can answer inquiries: Rule 14-9.1(b) "empowers the Standing Committee on the Unlicensed Practice of Law to address inquiries" (2003-2 opinion, footnote 1).
2. CANNOT VERIFY: the official wording of 15-19-50, 15-19-51 and 15-19-52. The official code publisher's site asked for a CAPTCHA, which was not attempted. The quotes above come from a Supreme Court opinion and an Attorney General opinion that summarize them.
3. CANNOT VERIFY: whether 15-19-50 was amended in 2024 to 2026. Search results show bills that propose revising it (24 LC 48 1321S, and SB 90 in 2025). Their full text could not be read.
4. CANNOT VERIFY: the topic of UPL Advisory Opinion 2012-1 (the list gives none), and the text of "Document Preparation and UPL" by the State Bar's UPL counsel (Georgia Bar Journal, Vol. 31:4, p. 48), which would not load.
