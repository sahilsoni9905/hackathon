PY ?= python
N ?= 6

.PHONY: test scene gen validate eval report all
test:      ; $(PY) -m pytest -q
scene:     ; $(PY) -m panelproof.cli scene --tier hard --index 0
gen:       ; @echo "gen N=$(N): implemented in Phase 2/3"
validate:  ; @echo "validate: implemented in Phase 4"
eval:      ; @echo "eval: implemented in Phase 6"
report:    ; @echo "report: implemented in Phase 6"
all: gen validate
