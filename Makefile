PYTHON ?= python3

.PHONY: demo test evaluate robustness
demo:
	$(PYTHON) app.py

test:
	$(PYTHON) -m unittest discover -s tests -v

evaluate:
	$(PYTHON) evaluate.py --cases 240 --seed 42 --output outputs

robustness:
	$(PYTHON) fuzz_test.py --cases 20000
	$(PYTHON) fairness_test.py --pairs 2000
