.PHONY: install seed run test docker

install:
	pip install -r requirements.txt

seed:
	python scripts/seed.py

run:
	uvicorn app.main:app --reload --port 8000

test:
	pytest -q

docker:
	docker compose up --build
