# The page on real phones

This is a record of the web page, not the iPhone or Android app, opened on two real phones on
2026-12-04. Both phones opened it from the protected preview's share link. A script read the
link from a file and passed it to the phone. The link was never typed, printed or logged, and
no still below shows it. The last section adds one later check of the iPhone app itself, on
2026-12-09.

| Phone | Browser | Notes |
|---|---|---|
| Stephen's iPhone 17 Pro, iOS 27.2.1 | Safari | His own phone, on a USB cable |
| Samsung Galaxy A16 (SM-A166U), Android 16 | Chrome | A test phone with no SIM, on a USB cable |

## Results

| Check | iPhone 17 Pro, Safari | Galaxy A16, Chrome |
|---|---|---|
| Opens from the share link and shows the court family | PASS: 8 owners, smallest share 1/40, "Relate 1.5.0 · Verified in this tab" | PASS: 8 owners, smallest share 1/40, "Relate 1.5.0 · Verified in this tab" |
| Installs to the home screen | PASS: "Add to Home Screen" with "Open as Web App" on. The icon is the page's own, so iOS read the manifest. Added as "Every Heir page" | NOT INSTALLABLE: Chrome's "Install" says "This app cannot be installed" and shows a generic icon. A Chrome shortcut, "Every Heir page", was added instead. It opens in Chrome |
| The court example to its result, online | PASS: from the home-screen page, "Try the 1899 court death", Child's part, "Work out shares": 2 owners, 1/2 and 1/2 | Not run online |
| A cold launch offline, from the home screen | NOT VERIFIED for the page (see below). The iPhone app passed its own cold launch offline on 2026-12-09 ([below](#iphone-app-offline-a-verified-cold-launch-2026-12-09)) | PASS (see below) |

### Galaxy A16 offline: a verified cold launch

- 13:06:48 EST: Airplane Mode on by adb (`cmd connectivity airplane-mode enable`). A ping from
  the phone failed.
- A tap on the "Every Heir page" shortcut loaded the page again. Its status line read
  "Relate 1.5.0 · Verified in this tab · 40.0 ms · Offline" (165.2 ms when it first loaded
  online), with 8 owners.
- "Start your own family", "Try the 1899 court death", Child's part, "Work out shares": 2 owners,
  J. C. Reed 1/2 and Rachel Norman Reed 1/2, still "Offline".
- 13:10:55 EST: Airplane Mode off by adb. The ping from the phone worked again.

### iPhone offline: the page kept working, but a cold launch was not verified

- Stephen turned Airplane Mode on by hand. The first frame with the airplane icon is from
  13:24:25 EST. The icon was gone, with cell bars and Wi-Fi back, by 13:28:54 EST.
- With Airplane Mode on, the home-screen page showed "Verified in this tab · 4.0 ms · Offline"
  and the family result, 2 owners, 1/2 and 1/2.
- This was the page resuming, not loading again from its offline cache. Its verify time stayed
  at the 4.0 ms of the last online run, before and after Stephen tapped the icon. Going to the
  home screen does not close a home-screen web app.
- The status bar also showed the Wi-Fi icon beside the airplane the whole time, even after
  Stephen turned Wi-Fi off.
- So this shows the open page keeps working and marks itself offline. It does not show a cold
  offline launch. That needs a redo (below).

## Stills

The page area only. The status bars, Chrome's address bar and the home screens are cropped out.

| | |
|---|---|
| ![The court family on the iPhone home-screen page, online](phone-test/iphone-online-court-family.png) | ![The court example's result on the iPhone home-screen page, online](phone-test/iphone-online-own-family.png) |
| iPhone, home-screen page, online: 8 owners, "Verified in this tab · 11.0 ms" | iPhone, online: the court example's result, 2 owners, 1/2 and 1/2 |
| ![The iPhone page with Airplane Mode on, marked Offline](phone-test/iphone-airplane-resumed.png) | ![Chrome refusing to install the page on the Galaxy A16](phone-test/a16-install-refused.png) |
| iPhone, Airplane Mode on: the resumed page, "4.0 ms · Offline" | Galaxy A16: "Install. This app cannot be installed." |
| ![The court family on the Galaxy A16, offline](phone-test/a16-offline-court-family.png) | ![The court example's result on the Galaxy A16, offline](phone-test/a16-offline-own-family.png) |
| Galaxy A16, Airplane Mode on: 8 owners, "40.0 ms · Offline" | Galaxy A16, Airplane Mode on: the court example's result, 2 owners, 1/2 and 1/2 |

## Findings

- Chrome will not install the page from the protected preview. A likely cause, not yet
  checked: the page links its manifest as `<link rel="manifest" href="./manifest.webmanifest">`
  with no `crossorigin="use-credentials"`, so Chrome fetches the manifest without the share
  cookie and the protected deployment refuses it. The generic icon fits that. Safari read the
  same manifest. This is for the web lane. `76d29bdd` since added `crossorigin="use-credentials"`
  to that link in `web/index.html`. The install wasn't tested again.
- The iPhone's Control Center shows the Airplane Mode tile on screen, but its accessibility
  element sits off screen (y -1601). XCUITest will not tap it, so Stephen switched Airplane Mode
  himself.
- Offline, iOS will not start a new XCUITest run. It cannot check the developer certificate
  without the network.

## How it was driven

- iPhone: XCUITest on Safari and on the home-screen web app (`com.apple.webapp`). Every tap found
  its control by label. The Mac recorded the phone's USB screen device, the source QuickTime uses.
- Galaxy A16: adb. Taps found their target by text in a uiautomator dump. When Chrome stopped
  exposing the page to uiautomator, taps found their target by text in a fresh screenshot,
  read by OCR.

## The iPhone cold-offline redo

1. Start the XCUITest run while the phone is online, so the runner is already running.
2. The test waits for a marker, the airplane icon in the status bar or a file pushed to it.
3. Stephen turns Airplane Mode on and Wi-Fi off by hand.
4. The running test swipes the web app away in the app switcher, taps "Every Heir page", and
   runs the court example.
5. Stephen turns Airplane Mode off and Wi-Fi on. A frame confirms the airplane icon is gone.

## iPhone app offline: a verified cold launch (2026-12-09)

This check is of the iPhone app, not the page.

- Phone: Stephen's iPhone 17 Pro, iOS 27.2.1, on a USB cable.
- Build: Every Heir 1.6 (15), a development build from the `lane/fp-ios` branch, not a build
  from the App Store.
- 22:55 EST: Airplane Mode on and Wi-Fi off, set in Settings by automation over the cable. The
  app was not running, so opening it was a cold launch.
- The app opened to Reed v. Norman with "RELATE 1.5.0 / VERIFIED ON THIS PHONE": 8 owners,
  smallest share 1/40, J. C. Reed 5/8.
- Land in another state opened, and so did the Georgia and Florida worked example: the Georgia
  land 1/2 to the child and 1/2 to the spouse, with the O.C.G.A. § 53-2-1(c)(3) and (c)(1)
  lines, and the Florida land 1/1 to the spouse, with the Fla. Stat. § 732.102(2) line.
- After the check, Airplane Mode went off, Wi-Fi joined again, and the phone went back to its
  home screen.
