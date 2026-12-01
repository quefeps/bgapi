PYTHON ?= python

.PHONY: check test lint pii

test:
	$(PYTHON) -m unittest discover -s tests -v

lint:
	ruff check .

pii:
	$(PYTHON) tools/check_pii.py

check: lint test pii
