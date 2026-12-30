.PHONY: install api test lint eval
install:
	python -m pip install -e ".[dev]"

api:
	uvicorn apps.api.main:app --reload --port 8000

test:
	pytest -q

lint:
	ruff check .

eval:
	python evals/runners/injection_eval.py
	python evals/runners/decision_eval.py
	python evals/runners/rag_eval.py
	python evals/runners/cv_eval.py test
