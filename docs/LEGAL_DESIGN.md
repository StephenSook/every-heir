# Legal design principles

Draft for review, 2026-12-04. Not legal advice. The page, the command line and the Android app 1.6.0 cover land in the eight states in the README. The iPhone app on the App Store (version 1.5) and the MCP server cover Georgia, and the iPhone's eight-state version 1.6 is in App Store review. The full court check covers Georgia, and a smaller sealed one covers four New York opinions.

Every Heir shows how Georgia law splits family land at each recorded death. These are the rules it follows so that it informs and never advises. Each rule names the code that does it and the test that fails if it stops. Paths are in this repo. The reasoning against Georgia's practice-of-law statute is in [UPL-NOTE.md](UPL-NOTE.md).

## 1. Every share shows its statute line and source

A share is never a bare number. Each step that passes land at a death shows the statute words quoted from the source, the citation, a link to the source, and the text as scanned.

- Engine: every share carries its quote and source URL. Test: `tests/test_engine.py` (`test_every_share_names_its_statute_line`).
- CLI: `everyheir holdings` prints the statute line under each share (`src/everyheir/cli.py`). Test: `tests/test_holdings_command.py` (`test_every_settled_share_shows_its_statute_line_and_source`).
- Web: `web/src/ui/StatuteQuote.tsx`, used by `web/src/ui/Worksheet.tsx` and `web/src/ui/PathView.tsx`. Tests: `web/tests/e2e/worksheet.e2e.ts` (`worksheet_shows_the_export_quote_and_its_scanned_text`, `print_css_has_every_owner_and_statute_line`).
- The law page: `docs/law.md`, written by `scripts/write_law.py` from `rules/georgia.json`. Tests: `tests/test_law.py` (`test_every_quote_is_there_word_for_word_with_its_cite_and_source`), `tests/test_quote_reading.py` (`test_every_quote_carries_its_cite_and_reading_text`).
- iPhone: `ios/EveryHeirUITests/ThreeScreensUITests.swift` (`testTheWorksheetHoldsNotLegalAdvice` checks a cite link).

## 2. Refuse instead of guess

When the record or the law can't settle a death, Every Heir gives no figure. It names the reason and what would fix it. There are 54 codes in `docs/refusals.json`: 27 when a death settles, 14 while a family is entered, 9 from the model tools, 2 in holdings, 1 in the court check and 1 when a phone checks its data.

- Built by `scripts/write_refusals.py` from the codes in `src/everyheir/engine.py` and the wording in `src/everyheir/refusals.py`. `docs/refusals.md` is built by `scripts/write_refusals_md.py`.
- Tests: `tests/test_refusals.py` (`test_the_list_holds_every_shipped_refusal_code`, `test_the_committed_list_equals_a_fresh_build`, `test_every_row_has_a_reason_a_fix_and_when_it_happens`), `tests/test_refusals_page.py`, `web/tests/e2e/refusal.e2e.ts` (`each_preset_refuses_with_the_catalog_wording`).
- Where the law itself is open, it refuses: `shares_count_unsettled` (two readings of the spouse's share) and `rule_date_disputed` (April 8, 1968 to June 30, 1969). A rule era with no checked primary-source quote refuses as `unverified_era` (`docs/law.md`, status column).
- Result: on the held-out test, 3 of 7 court figures matched, 0 mismatched and 4 were refused (README results block, from `facts/FACTS.json`). A separate Claude Code agent encoded those eight cases from their opinions.

## 3. End with questions for a lawyer, never advice

The web worksheet ends with two or three questions for a lawyer, built from what the worksheet shows: facts still missing, the assumptions it lists, sales it can't see, and who must sign.

- Code: `web/src/ui/lawyer-questions.ts`, shown last in `web/src/ui/Worksheet.tsx` under "Questions for your lawyer".
- Tests: `web/src/ui/lawyer-questions.test.ts` (each question starts "Ask your lawyer: ", and none says should, must not, you must, we recommend, file or sue), `web/tests/e2e/worksheet-questions.e2e.ts` (two or three questions, after every owner).
- Phones too. `tests/test_web_copy.py` (`test_the_phone_worksheets_ask_the_web_worksheets_questions`) fails unless both phone worksheets hold each question word for word, and checks the README says so. The phones port the web's tests case for case (`LawyerQuestionsTests`, `LawyerQuestionsTest`).

## 4. Nothing typed is sent

A family's names, dates and land are the information that lets a buyer find heirs who don't know they own a share. So nothing a person types leaves their device unless they save or print it.

- Web: `web/src/ui/PrivacyNotice.tsx` says "Nothing you type is sent anywhere." Tests: `web/tests/e2e/network.e2e.ts` (`no_request_after_ready`, `only_get_only_same_origin`, `no_request_during_or_after_edit`, `typed_family_not_in_url_or_storage`, and the private entry and worksheet test). `vercel.json` sets `connect-src 'self'`. `web/src/readme-privacy.test.ts` keeps `web/README.md` honest about the save and print exits.
- The page writes two things to browser storage: a visit flag, `every-heir-tab-verified`, in `web/src/main.tsx`, and a service worker's cache of the app's own files (`web/vite.config.ts`, `web/src/sw.ts`). No family data.
- A typed family's worksheet opens with "Private. This lists your family's owners. Share it only with your lawyer." (`data-worksheet-private` in `web/src/ui/Worksheet.tsx`, tested in `web/tests/e2e/network.e2e.ts`).
- Phones: no network call. `ios/scripts/guards.py` fails on any networking API in app code, `android/scripts/check-apk.sh` fails an APK that asks for the internet permission, and `ios/EveryHeirTests/WorksheetPrivacyTests.swift` checks the iPhone writes a worksheet PDF only when shared and removes it after.
- The named exception: the optional MCP server runs on the user's machine, but what their agent enters goes to that agent's model provider. The "What leaves this device" table in [privacy.md](privacy.md) says so, and `tests/test_privacy_docs.py` checks it.

## 5. Plain words

Reasons and fixes are short sentences a family can act on, with no field names, file names or legal shorthand.

- `tests/test_refusals.py`: `test_no_reason_or_fix_has_a_semicolon_or_em_dash`, `test_every_row_has_a_reason_a_fix_and_when_it_happens` (no em or en dashes), `test_no_screen_text_names_a_field_or_a_file`.
- App Store text: `ios/app-store/check_listing.py` blocks a list of AI-tone words and allows "legal advice" only as "Not legal advice".
- Gap: other screen text is plain by habit. No test checks its reading level.

## 6. "Not legal advice" sits beside every share

The line is placed where a share appears, not only in an About page.

- Web: the footer in `web/index.html` names the eight states. The Georgia path view (`shareLimit` in `web/src/ui/limits.ts`, shown by `web/src/ui/PathView.tsx`) and the worksheet say "Georgia law only." with "Not legal advice." (`worksheetLimit`), and each state card says "Land follows the law of its state. Not legal advice." (`web/src/ui/StateLand.tsx`). The Land screen says it once, in the footer. Tests: `web/tests/e2e/georgia-line.e2e.ts` (every route, and with scripts off), `web/tests/e2e/worksheet.e2e.ts` (`says_not_legal_advice`, and the printed page).
- CLI: the first line of the court check and of `holdings` says "Georgia only. Not legal advice.", and `holdings` ends with it (`src/everyheir/cli.py`, last line asserted in `tests/test_holdings_command.py`).
- MCP: the server's instructions start "Georgia only, not legal advice." (`src/everyheir/mcp_server.py`).
- Phones: `ios/EveryHeir/Engine/Worksheet.swift` and `android/app/src/main/kotlin/com/stephensookra/everyheir/Screens.kt`. Tests: `ios/EveryHeirUITests/ThreeScreensUITests.swift`, `android/app/src/androidTest/kotlin/com/stephensookra/everyheir/FamilyScreensTest.kt`.

## 7. Who it is for, and who it is not for

For a family with land in Georgia that passed down with no will, who wants to see each heir's share and the law behind it before they talk to a lawyer.

Not for:

- Land outside Georgia.
- Land that passed by a will. The README scopes the product to land with no will. The forms don't ask, but they show a notice to stop if there was a will (see gaps).
- Deaths before 1863 (`unverified_era`), from April 8, 1968 to June 30, 1969 (`rule_date_disputed`), or on or after January 1, 2027 (`no_era`).
- A death where no spouse, descendant or other relative in the record survived (`no_heirs_in_scope`). For a death before 1998 the rules here cover only a spouse and descendants.
- A husband under the eras that cover widows only (`spouse_not_covered`).
- Adoption, an heir who renounced, a year's support, or a sale or gift by an heir. Deeds are not read (README, Limits).
- Anyone who needs a court filing, a deed, an opinion that a title is good, someone to act for them, or a decision about what to do. That is a lawyer's job.

## Known gaps

1. No "was there a will?" question in any form. The web page and both phone apps show a notice over a family a person enters: "Stop if the person who died signed a will." (`web/src/ui/WillNotice.tsx`, `ios/EveryHeir/Engine/Worksheet.swift`, `android/app/src/main/kotlin/com/stephensookra/everyheir/Screens.kt`). A family with a will can still get shares worked out as if there were none.
2. The App Store builds up to 1.2 (11) predate the phone worksheets' lawyer questions.
3. Each owner section on the web worksheet has blank lines for address and age. They are notes for the lawyer, not a court form.
4. Plain words are tested only for refusals and the App Store text.
