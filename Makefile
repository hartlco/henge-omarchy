PYTHON ?= python3
.PHONY: build fetch test upstream verify
build:
	$(PYTHON) build.py
fetch:
	$(PYTHON) build.py --fetch-only
upstream:
	$(PYTHON) -m builder.upstream
test:
	$(PYTHON) -m unittest discover -s tests -v
	@for file in builder/*.sh tests/*.sh guest/profile guest/henge-session guest/henge-desktop guest/henge-display guest/henge-check; do bash -n "$$file" || exit 1; done
	@set -e; dir=$$(mktemp -d); trap 'rm -rf "$$dir"' EXIT; \
		$(CXX) -std=c++17 -Wall -Wextra -Werror tests/display.cpp -o "$$dir/display"; \
		"$$dir/display"
verify:
	docker run --rm --pull=never --platform=linux/arm64 --network=none --read-only \
		--volume /work -v "$(CURDIR)/build/out:/out:ro" -v "$(CURDIR)/build/cache:/inputs:ro" \
		-v "$(CURDIR)/builder:/src/builder:ro" -v "$(CURDIR)/sources.json:/src/sources.json:ro" \
		-v "$(CURDIR)/tests/verify.py:/src/verify.py:ro" henge-omarchy:builder python3 -Bu /src/verify.py
