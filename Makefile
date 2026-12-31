# Shared GitHub Actions workflows - local test runner.
#
# Runs the pytest suite over the workflows in .github/workflows. CI runs the same target.

UV ?= uv

.DEFAULT_GOAL := test
.PHONY: test

test: ## Run the workflow test suite
	$(UV) run --locked pytest
