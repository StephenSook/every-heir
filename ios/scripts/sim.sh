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

# A simulator with this name is reused only if it is the device type asked for: an existing
# one of another type exits 1 rather than quietly capturing at the wrong size.
udid="$(xcrun simctl list devices -j | python3 -I -c '
import json, sys
name, want = sys.argv[1], sys.argv[2]
for runtime, devices in json.load(sys.stdin)["devices"].items():
    for d in devices:
        if d["name"] == name and d.get("isAvailable", False):
            got = d.get("deviceTypeIdentifier")
            if got != want:
                print(f"sim.sh: {name} is {got}, not {want}", file=sys.stderr)
                sys.exit(1)
            print(d["udid"]); sys.exit(0)
' "$name" "$device_type")"

if [[ -z "$udid" ]]; then
  udid="$(xcrun simctl create "$name" "$device_type" "$runtime")"
fi
printf '%s\n' "$udid"
