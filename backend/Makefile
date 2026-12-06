PY ?= python3
export PYTHONPATH := src

.PHONY: run test fuzz mutate evidence
run:    ## full evaluation in ~30 s: base + 2 adversarial 2-year runs, determinism, audit-chain, 30k-attack fuzz
	$(PY) -m pms.cli demo
test:   ## 29 unit / edge-case / invariant / stress tests (~25 s)
	$(PY) -m unittest discover -s tests -v
fuzz:
	$(PY) -m pms.cli fuzz -n 30000
mutate: ## break the safety code on purpose (29 mutants) and confirm the tests catch each one (~2 min)
	$(PY) tools/mutation_check.py
evidence: ## regenerate every number in SUBMISSION.md and save raw outputs to evidence/ (~5 min)
	$(PY) tools/make_evidence.py
