PY ?= python
N ?= 6

TASKS ?= tasks/full

.PHONY: test scene gen validate scale eval report all
test:      ; $(PY) -m pytest -q
scene:     ; $(PY) -m panelproof.cli scene --tier hard --index 0
gen:       ; $(PY) -m panelproof.cli gen --n $(N) --out tasks/gen
validate:  ; $(PY) -m panelproof.cli validate --tasks $(TASKS) --evidence evidence
scale:     ; $(PY) -m panelproof.cli scale --out tasks/full --sample tasks/sample_pack --evidence evidence
LIMIT ?= 36
baselines:
	$(PY) -m panelproof.cli eval --provider oracle
	$(PY) -m panelproof.cli eval --provider blind
	$(PY) -m panelproof.cli eval --provider majority
	$(PY) -m panelproof.cli eval --provider random
# PROVIDER=openai:<model> or anthropic:<model>. LIMIT=0 runs all 240 tasks.
eval:      ; $(PY) -m panelproof.cli eval --provider "$(PROVIDER)" --limit $(LIMIT) $(ARGS)
report:    ; $(PY) -m panelproof.cli report
all: scale
