COMPOSE ?= docker compose
RUN = $(COMPOSE) run --rm web

.PHONY: up down build logs shell migrate migrations superuser test lint format check

up:          ## Sobe o ambiente de desenvolvimento
	$(COMPOSE) up --build

down:        ## Derruba os contêineres
	$(COMPOSE) down

build:
	$(COMPOSE) build

logs:
	$(COMPOSE) logs -f web

shell:       ## Shell do Django
	$(RUN) python manage.py shell

migrate:
	$(RUN) python manage.py migrate

migrations:
	$(RUN) python manage.py makemigrations

superuser:   ## Cria o primeiro administrador
	$(RUN) python manage.py createsuperuser

test:        ## Roda a suíte de testes
	$(RUN) pytest

lint:
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format:
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

check: lint test
