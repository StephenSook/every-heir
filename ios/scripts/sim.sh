#!/usr/bin/env bash
# Prints the UDID of this lane's own simulator, creating it the first time.
# Every iOS script uses this one device and shuts down only this one, never
# every simulator on the Mac. The App Store screenshots use a second one of the
# lane's own, an iPhone 17 Pro Max (ios/app-store/make_screenshots.sh sets
# EVERYHEIR_SIM_NAME and EVERYHEIR_SIM_DEVICE).
set -euo pipefail

name="${EVERYHEIR_SIM_NAME:-EveryHeir Mobile iPhone 17 Pro}"
device_type="${EVERYHEIR_SIM_DEVICE:-com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro}"
runtime="${EVERYHEIR_SIM_RUNTIME:-com.apple.CoreSimulator.SimRuntime.iOS-27-2}"

udid="$(xcrun simctl list devices -j | python3 -I -c '
import json, sys
name = sys.argv[1]
for runtime, devices in json.load(sys.stdin)["devices"].items():
    for d in devices:
        if d["name"] == name and d.get("isAvailable", False):
            print(d["udid"]); sys.exit(0)
' "$name")"

if [[ -z "$udid" ]]; then
  udid="$(xcrun simctl create "$name" "$device_type" "$runtime")"
fi
printf '%s\n' "$udid"
