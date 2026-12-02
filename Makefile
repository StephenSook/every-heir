.PHONY: ci

# Every check the CI workflow runs, in the same order, each on its own exit code.
ci:
	scripts/ci_local.sh
