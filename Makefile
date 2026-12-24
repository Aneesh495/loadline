PYTHON ?= python3
MZN ?= $(CURDIR)/.build/runtime/bin/minizinc
MZN_SOLVER ?= gecode
MZN_VERSION ?= 2.11.1
.PHONY: bootstrap test demo
bootstrap:
	./scripts/bootstrap.sh
test:
	@"$(MZN)" --version | grep -F 'version $(MZN_VERSION)'
	MZN="$(MZN)" MZN_SOLVER="$(MZN_SOLVER)" $(PYTHON) -m unittest discover -s tests -v
demo:
	"$(MZN)" --solver "$(MZN_SOLVER)" models/plan.mzn fixtures/night.json
