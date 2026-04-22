.PHONY: install run dev test lint seed-db redis-up redis-down docker-up docker-down pull-model help

install:
	pip install -r requirements.txt -r requirements-dev.txt

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8000

dev:
	uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

test:
	pytest tests/ -v --asyncio-mode=auto

seed-db:
	python scripts/seed_db.py

redis-up:
	docker run -d --name agent-redis -p 6379:6379 redis:7-alpine

redis-down:
	docker stop agent-redis && docker rm agent-redis

docker-up:
	docker-compose up --build -d

docker-down:
	docker-compose down

pull-model:
	ollama pull llama3.2

help:
	@grep -E '^[a-zA-Z_-]+:.*?##' Makefile | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}'
