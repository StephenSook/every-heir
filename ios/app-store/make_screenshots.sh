#!/usr/bin/env bash
# Capture the four App Store screens from the app and label them.
#
#   ios/app-store/make_screenshots.sh
#
# It runs StoreScreenshotsUITests on this lane's own iPhone 17 Pro Max simulator (1320 x 2868,
# made by ios/scripts/sim.sh the first time), with the status bar set to 9:41, full battery and
# full bars, into a new folder under ios/build/store-shots/. It fails unless all four screens
# were written, labels them into ios/app-store/screenshots/ with label_screenshots.py, checks them
# with check_listing.py, and shuts that one simulator down.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ios_dir="$(cd "$here/.." && pwd)"
repo="$(cd "$ios_dir/.." && pwd)"

export EVERYHEIR_SIM_NAME="EveryHeir Store iPhone 17 Pro Max"
export EVERYHEIR_SIM_DEVICE="com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro-Max"
udid="$(bash "$ios_dir/scripts/sim.sh")"
raw="$ios_dir/build/store-shots/$(date +%Y%m%d-%H%M%S)"
mkdir -p "$raw"

xcrun simctl boot "$udid" 2>/dev/null || true
xcrun simctl bootstatus "$udid" -b >/dev/null
xcrun simctl status_bar "$udid" override --time 9:41 --dataNetwork wifi --wifiMode active \
  --wifiBars 3 --cellularMode active --cellularBars 4 --batteryState charged --batteryLevel 100

status=0
TEST_RUNNER_EVERYHEIR_SHOTS="$raw" bash "$ios_dir/scripts/build-ios.sh" test \
  -only-testing:EveryHeirUITests/StoreScreenshotsUITests >"$raw/test.log" 2>&1 || status=$?
xcrun simctl status_bar "$udid" clear || true
xcrun simctl shutdown "$udid" || true
if [ "$status" -ne 0 ]; then
  echo "the capture test failed (exit $status): $raw/test.log"
  exit 1
fi

count="$(find "$raw" -name '*.png' | wc -l | tr -d ' ')"
if [ "$count" -ne 4 ]; then
  echo "the capture test wrote $count screens, not 4 (skipped?): $raw/test.log"
  exit 1
fi
echo "captured 4 screens in $raw"

cd "$repo"
uv run --frozen --with pillow python ios/app-store/label_screenshots.py "$raw" ios/app-store/screenshots
uv run --frozen python ios/app-store/check_listing.py
