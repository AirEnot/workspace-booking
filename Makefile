.DEFAULT_GOAL := up
COMPOSE := docker compose
LOCAL_DB := postgresql+psycopg://booking:booking@127.0.0.1:55432/booking

.PHONY: up env doctor status logs db-up db-stop db-shell db-info tables schema migrate seed down clean-db dev-setup dev-api check test revision

# Create the local signing key once. Preserve existing settings and user sessions.
env:
	@umask 077; touch .env; if ! grep -q '^JWT_SECRET=' .env; then \
		key=$$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n'); \
		test "$${#key}" -eq 64 && printf '\nJWT_SECRET=%s\n' "$$key" >> .env; \
	fi

up: env
	$(COMPOSE) up --build --wait --wait-timeout 180
	$(COMPOSE) exec -T api python -m app.scripts.seed
	@echo "Workspace Booking: http://127.0.0.1:8000/"
	@echo "Swagger UI: http://127.0.0.1:8000/docs"

doctor:
	@docker info --format 'Docker server: {{.ServerVersion}}'
	@$(COMPOSE) version

status: env
	$(COMPOSE) ps

logs: env
	$(COMPOSE) logs --tail=80

db-up: env
	$(COMPOSE) up -d --wait db

db-stop: env
	$(COMPOSE) stop db

db-shell: env
	$(COMPOSE) exec db psql -U booking -d booking

db-info: env
	$(COMPOSE) exec -T db psql -U booking -d booking -c 'SELECT current_database(), current_user;'

tables: env
	$(COMPOSE) exec -T db psql -U booking -d booking -c '\dt'

schema: env
	$(COMPOSE) exec -T db psql -U booking -d booking -c '\d+ bookings'

migrate: db-up
	$(COMPOSE) run --build --rm --no-deps api alembic upgrade head

seed: env
	$(COMPOSE) exec -T api python -m app.scripts.seed

down: env
	$(COMPOSE) down

clean-db: env
	$(COMPOSE) down --volumes

dev-setup:
	uv sync --locked
	uv run --locked pre-commit install

dev-api: migrate
	DATABASE_URL="$(LOCAL_DB)" uv run --locked --env-file .env uvicorn app.main:app --reload

check: db-up
	TEST_DATABASE_URL="$(LOCAL_DB)" uv run --locked pre-commit run --all-files

test: db-up
	TEST_DATABASE_URL="$(LOCAL_DB)" uv run --locked pytest -v

revision: migrate
	@test -n "$(message)" || { echo 'Укажите message="описание миграции"'; exit 1; }
	DATABASE_URL="$(LOCAL_DB)" uv run --locked alembic revision --autogenerate -m "$(message)"

.PHONY: create-admin
create-admin: env
	$(COMPOSE) exec api python -m app.scripts.create_admin
