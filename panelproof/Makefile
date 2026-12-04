PY ?= python
N ?= 6

.PHONY: test scene gen validate eval report all
test:      ; $(PY) -m pytest -q
scene:     ; $(PY) -m panelproof.cli scene --tier hard --index 0
gen:       ; $(PY) -m panelproof.cli gen --n $(N) --out tasks/gen
validate:  ; $(PY) -m panelproof.cli validate --tasks tasks/gen --evidence evidence
eval:      ; @echo "eval: implemented in Phase 6"
report:    ; @echo "report: implemented in Phase 6"
all: gen validate
