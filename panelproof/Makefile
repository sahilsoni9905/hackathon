PY ?= python
N ?= 6

TASKS ?= tasks/full

.PHONY: test scene gen validate scale eval report all
test:      ; $(PY) -m pytest -q
scene:     ; $(PY) -m panelproof.cli scene --tier hard --index 0
gen:       ; $(PY) -m panelproof.cli gen --n $(N) --out tasks/gen
validate:  ; $(PY) -m panelproof.cli validate --tasks $(TASKS) --evidence evidence
scale:     ; $(PY) -m panelproof.cli scale --out tasks/full --sample tasks/sample_pack --evidence evidence
eval:      ; @echo "eval: implemented in Phase 6"
report:    ; @echo "report: implemented in Phase 6"
all: scale
