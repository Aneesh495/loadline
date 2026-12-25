PYTHON ?= python3
MZN ?= $(CURDIR)/.build/runtime/bin/minizinc
MZN_SOLVER ?= gecode
MZN_VERSION ?= 2.11.1
.PHONY: bootstrap test demo demo-pools demo-campaign package
bootstrap:
	./scripts/bootstrap.sh
test:
	@"$(MZN)" --version | grep -F 'version $(MZN_VERSION)'
	MZN="$(MZN)" MZN_SOLVER="$(MZN_SOLVER)" $(PYTHON) -m unittest discover -s tests -v
demo:
	MZN="$(MZN)" MZN_SOLVER="$(MZN_SOLVER)" $(PYTHON) scripts/plan.py solve fixtures/night.json
demo-pools:
	MZN="$(MZN)" MZN_SOLVER="$(MZN_SOLVER)" $(PYTHON) scripts/plan.py solve fixtures/pools.json
demo-campaign:
	MZN="$(MZN)" MZN_SOLVER="$(MZN_SOLVER)" $(PYTHON) scripts/plan.py campaign fixtures/resolved-campaign.json
package:
	$(PYTHON) scripts/package_source.py dist/loadline-source.tar.gz
	cd dist && sha256sum loadline-source.tar.gz > SHA256SUMS
