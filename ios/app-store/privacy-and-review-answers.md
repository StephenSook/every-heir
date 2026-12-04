# App Privacy and App Review answers for Every Heir

For the App Store Connect forms the orchestrator fills in by hand. Each answer names what it
rests on. `check_listing.py` fails if the privacy manifest stops matching the first answer.

## App Privacy

- **Data collection: "No, we do not collect data from this app" (Data Not Collected).** The
  privacy manifest `ios/EveryHeir/PrivacyInfo.xcprivacy` lists no collected data types, no
  tracking domains, and `NSPrivacyTracking` false. The app has no network code:
  `ios/scripts/guards.py` fails on any network API in `ios/EveryHeir`, and
  `ios/scripts/scan-binary.sh` fails on any network import in the shipped executable. It links
  no analytics, crash-reporting or ad SDK. It links Relate 1.5.0 for the on-device store.
  EveryHeirCore links BigInt 6.0.1 for exact fractions. BigInt does local arithmetic only.
  It collects no data and makes no network calls.
- **Tracking: No.** Same manifest.
- **What a person adds:** What you add stays only on this phone. It's cleared the next time the app starts after being closed.
  `FamilySession.open()` clears the app's `Library/Caches/working` folder, its fallback
  `tmp/every-heir-working` folder, and PDFs left in `tmp/worksheets`. The app writes a worksheet
  PDF when you tap Share or Print and removes it when the share sheet or print dialog ends.
  A third-party keyboard with Full Access on iPhone can see what you type, and the app cannot prevent that.
  The Android app differs in two ways. On Android, a worksheet PDF you share stays in the app's
  private storage until the app next starts. On Android 12L and earlier, the recent-apps card can
  show the last screen.
- **The one required-reason API:** file timestamps, reason `C617.1` (files inside the app's own
  container). Already declared in the manifest.

## App Review information

- **Sign-in required: No.** There is no account and no sign-in.
- **Notes:** paste `review-notes.txt`. `STORE-TEXT.md` gives its length, and the check holds it
  under the 4,000 limit. No attachment is needed.
- **Contact:** the orchestrator's (Stephen's) details.

## Other forms

- **Age rating:** every question "None", which gives 4+ (already set in App Store Connect).
- **Export compliance:** `ITSAppUsesNonExemptEncryption` is false in the app's Info.plist, so
  App Store Connect asks no question. The reasons are in `docs/adr/0001-ios-export-compliance.md`.
- **Content rights:** the app shows third-party content: the words of Georgia statutes and of a
  published Georgia court opinion, and two fonts. Statute text and court opinions are government
  edicts with no copyright, and the fonts (Phudu, Geist Mono) are under the SIL Open Font
  License, whose texts ship in the app beside them. So: "Yes, it contains third-party content,
  and I have the rights to use it."
- **Pricing and availability:** free, in every country App Store Connect offers except China mainland, which is off because its Security Assessment and AIGC answers are missing. The app's text is US English and its
  law is Georgia's, which the description states.
- **Accessibility labels (optional):** not claimed. Fractions are spoken in words to VoiceOver,
  but no full VoiceOver, larger-text or contrast audit has been run.
- **Support URL:** https://every-heir-privacy.vercel.app/support
- **Privacy policy URL:** https://every-heir-privacy.vercel.app/privacy, also linked inside the
  app from the About sheet (guideline 5.1.1(i)). `check_listing.py --final` requires both URLs
  and fails if the About sheet links a different privacy page. Both answered HTTP 200 signed out
  on 2026-12-02. The marketing URL stays empty until the public launch.
