# Running RAQEEB with Docker

| Container | What it does |
|---|---|
| `caddy` | Public entry point. Gets the HTTPS certificate and forwards to the API. |
| `api` | FastAPI backend. |
| `redis` | Job queue. Not reachable from outside. |
| `worker` | Runs the LangGraph analysis. Off until `redis_worker.py` is written. |
| `migrate` | Runs Alembic, only when you ask for it. |

PostgreSQL, the audio files and the frontend are not in these containers.

## Try it on your machine

Uses a throwaway PostgreSQL, never the database in `backend/.env`. The other values are still read from `backend/.env`.

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.local.yml run --rm migrate
```

Here `migrate` creates the tables from the models. Open http://localhost:8080/docs. To stop, and delete the test database:

```bash
docker compose -f docker-compose.yml -f docker-compose.local.yml down -v
```

## Run it on the server

1. Point the domain's DNS at the server, and open ports 80 and 443 in both the Oracle security list and the server's own firewall.
2. Create `backend/.env` from `backend/.env.example`. In production the API refuses to start unless `JWT_SECRET_KEY` and `API_KEY` are at least 32 characters and not placeholders. Add the frontend's address to `CORS_ORIGINS`.
3. Create a file named `.env` next to `docker-compose.yml`:

   ```env
   SITE_ADDRESS=api.example.com
   ```

4. Start it:

   ```bash
   docker compose up -d --build
   ```

Run migrations only when a release needs them. This changes the real database, so take a backup first:

```bash
docker compose run --rm migrate
```

## Everyday commands

```bash
docker compose ps              # status
docker compose logs -f api     # logs
curl https://api.example.com/health/ready   # database, Redis and storage check
git pull && docker compose up -d --build   # update
```

## Good to know

- `alembic upgrade head` fails on an empty database: the first migration creates `shifts.start_at` and `end_at` as timestamps, while the models and the current database use plain times. The current database is not affected, but a new one cannot be built from the migrations until this is fixed.
- If the build fails with `CERTIFICATE_VERIFY_FAILED`, an antivirus (Avast, for example) is re-signing HTTPS on your PC. Export its root certificate as a PEM file, build with it, then run `up -d` without `--build`:

  ```bash
  docker build --secret id=extra_ca,src=antivirus-root.pem -t raqeeb-backend .
  ```

- A `$` inside a value in `backend/.env` must be written as `$$`, because Docker Compose expands it.
- The worker needs the knowledge base index, which is not in Git or in the image. It is kept in the `kb-index` volume and has to be built once.
- Package versions in `requirements.txt` are not pinned, so a rebuild can pull newer ones.
