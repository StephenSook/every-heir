# App Privacy and App Review answers for Every Heir

For the App Store Connect forms the orchestrator fills in by hand. Each answer names what it
rests on. `check_listing.py` fails if the privacy manifest stops matching the first answer.

## App Privacy

- **Data collection: "No, we do not collect data from this app" (Data Not Collected).** The
  privacy manifest `ios/EveryHeir/PrivacyInfo.xcprivacy` lists no collected data types, no
  tracking domains, and `NSPrivacyTracking` false. The app has no network code:
  `ios/scripts/guards.py` fails on any network API in `ios/EveryHeir`, and
  `ios/scripts/scan-binary.sh` fails on any network import in the shipped executable. It links
  no analytics, crash-reporting or ad SDK. Its one package besides its own core is Relate 1.5.0.
- **Tracking: No.** Same manifest.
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
- **Pricing and availability:** free, in every country. The app's text is US English and its
  law is Georgia's, which the description states.
- **Accessibility labels (optional):** not claimed. Fractions are spoken in words to VoiceOver,
  but no full VoiceOver, larger-text or contrast audit has been run.
- **Support URL and privacy policy URL:** the orchestrator's public page. `listing.json` holds
  them as null until it exists, and `check_listing.py --final` fails until both are https URLs.
