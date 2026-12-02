# Sourced by the iOS build scripts. Defines xcodebuild_clean, which runs xcodebuild with an
# allowlisted environment instead of the caller's.
#
# Xcode writes the whole build environment into ios/build/**/XCBuildData. A shell that exports
# credentials (an MCP server's API key, a GitHub token) would otherwise have them copied to
# disk in plain text by every build. With env -i, only the variables named below reach
# xcodebuild, so a new secret variable in the caller's shell can never leak through.
#
# Variables named TEST_RUNNER_* also pass: xcodebuild hands them to the test process with the
# prefix removed, which is how a test is given its input (TEST_RUNNER_EVERYHEIR_FIXTURE_DIR).
# The caller names each one on purpose, so none arrives by accident.
xcodebuild_clean() {
  local keep=(PATH HOME USER LOGNAME SHELL TMPDIR LANG LC_ALL DEVELOPER_DIR)
  local pass=()
  local name
  while IFS= read -r name; do
    case "$name" in TEST_RUNNER_?*) keep+=("$name") ;; esac
  done < <(compgen -e)
  for name in "${keep[@]}"; do
    if [ -n "${!name+x}" ]; then
      pass+=("$name=${!name}")
    fi
  done
  env -i "${pass[@]}" xcodebuild "$@"
}
