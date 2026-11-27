---
name: docker-test-runner
description: Run tests, browsers, builds and application servers exclusively inside isolated, hardened Docker containers instead of on the host
license: MIT
compatibility: opencode
metadata:
  audience: backend-developer, database-expert, security-expert, web-developer, qa-automation, qa-manual, devops-engineer
  workflow: testing
  opencode/slash: "true"
  opencode/autoinvoke: "true"
---

# Skill: docker-test-runner

## What I Do

I make every test execution happen inside a **Docker container**, never on the host. The
container gives you:

- **Security**: generated code and test dependencies run in an isolated environment.
- **Reproducibility**: the container image provides the exact runtime and browsers the tests need,
  whatever is (or is not) installed on the host.

## Hard Rules

1. **Never run on the host**: `npm test`, `npx playwright|cypress|jest|vitest`, `pytest`,
   `python -m http.server`, `chromium`, `google-chrome`, `firefox`, or any application server.
   Run them with `docker run` / `docker compose run` instead.
2. **Never assume a host browser.** Use a browser that ships with the image
   (see *Images*).
3. **Never weaken the container**: no `--privileged`, no `--network host`, no mounting
   `/var/run/docker.sock`, no mounting `/`, `$HOME`, or `~/.ssh`.
4. **Mount only the project directory** and only what the run needs (read-only whenever possible).
5. **Always run as the host user**: every `docker run` / `docker compose run` that mounts the project
   read-write must pass `--user "$(id -u):$(id -g)"`. A container running as root leaves root-owned
   files (`dist/`, `node_modules/`, `coverage/`) in the project that the host user, Git and the
   orchestrator can no longer modify or delete (`Permission denied`, `could not detach HEAD`).
6. **Never commit build output**: `dist/`, `build/`, `coverage/`, `node_modules/` and `qa-artifacts/`
   are git-ignored. Build into a `tmpfs` or a named volume when the result is not needed on the host.
7. **Always clean up** containers and networks you create (`--rm`, `docker network rm`).
8. If Docker itself is unavailable, do not fall back to the host. Follow the *Blocked Protocol*
   of the `docker-image-manager` skill and the `ticket-workflow` skill.

## Images

Pin versions; never use `latest`.

| Need | Image |
|---|---|
| Browser tests with Node (Playwright, Cypress-like flows) | `mcr.microsoft.com/playwright:v1.49.1-noble` |
| Browser tests / visual checks with Python | `mcr.microsoft.com/playwright/python:v1.49.1-noble` |
| Node unit tests | `node:20-alpine` |
| Python unit tests | `python:3.12-slim` |
| PostgreSQL for integration tests (and `psql`) | `postgres:16-alpine` |
| Static web server for the app under test | `nginxinc/nginx-unprivileged:1.27-alpine` (listens on port 8080) |
| Browser checks with the Python helper of `visual-qa` | `asg-visual-qa:1.49.1` (built from the `visual-qa` skill `Dockerfile`) |

The Playwright images include Chromium, Firefox and WebKit, so the browser is always the
expected one. Browser not available for the platform (for example Safari on Linux): mark that
criterion `skipped-unsupported-platform` in `resultEvidence`.

## Hardened Run Template

```bash
docker run --rm \
  --init \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --pids-limit 512 \
  --memory 2g \
  --shm-size 1g \
  --user "$(id -u):$(id -g)" \
  --tmpfs /tmp -e HOME=/tmp -e npm_config_cache=/tmp/.npm \
  -v "$PROJECT_DIR":/work:ro \
  -v "$PROJECT_DIR/qa-artifacts":/artifacts \
  -w /work \
  node:20-alpine \
  sh -c "npm ci --ignore-scripts && npm test"
```

Notes:

- Use `-v "$PROJECT_DIR":/work` (read-write) only when the tool must write inside the project
  (for example `node_modules`); prefer a `tmpfs` or copying into the container otherwise.
- With a read-only `/work`, **every tool output must be redirected to `/artifacts` or `/tmp`**:
  Playwright writes `test-results/` (`outputDir`) and the HTML report (`reporter` `outputFolder`)
  next to the config unless told otherwise, and a missing or read-only directory crashes the run
  (`ENOENT: mkdir '/work/test-results'`). Read the target directory from an environment variable
  (for example `outputDir: process.env.ARTIFACTS_DIR ?? 'test-results'`) and set it in the container.
  The same applies to coverage, caches and build output.
- With `--user "$(id -u):$(id -g)"` the user has no home directory in the container, so give tools a
  writable one: `--tmpfs /tmp -e HOME=/tmp -e npm_config_cache=/tmp/.npm`.
- Never use `sudo`, and never run `chown`/`chmod` on project files to work around permissions:
  fix the `docker run` command instead. If files are already root-owned, remove them with a
  container that mounts the project (`docker run --rm -v "$PROJECT_DIR":/work alpine rm -rf /work/dist`)
  and report it in `resultEvidence`.
- Chromium inside the container is launched with `--no-sandbox`; the container is the sandbox.
- The permission rules deny, for `docker run` and `docker create`: `--privileged`, `--device`,
  `--security-opt ...unconfined`, host namespaces (`--network`, `--net`, `--pid`, `--ipc`, `--uts`,
  `--userns` set to `host`, also with `=`), dangerous `--cap-add` values (`ALL`, `SYS_ADMIN`,
  `SYS_PTRACE`, `SYS_MODULE`, `BPF` and similar), the Docker socket, and bind mounts from absolute
  paths, `~`, `$HOME` or `..`. Mount only through a variable or `$(pwd)` pointing inside the project,
  and use named volumes or `--tmpfs` for everything else.
- Pass `--ipc=host` is **not** needed: `--shm-size 1g` is enough and keeps isolation.
- Give containers a `--name` that includes the ticket ID so you can find and remove them.

## Serving the Application and Testing It from a Browser Container

Use a dedicated network so the app is **never published on the host** and the browser reaches it
by name:

```bash
NETWORK="qa-$TICKET_ID"
docker network create "$NETWORK"

# the official nginx image cannot start with `--cap-drop ALL`; use the unprivileged variant
docker run -d --rm --name "app-$TICKET_ID" --network "$NETWORK" \
  --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp \
  -v "$PROJECT_DIR":/usr/share/nginx/html:ro \
  nginxinc/nginx-unprivileged:1.27-alpine

# wait until the app answers
docker run --rm --network "$NETWORK" curlimages/curl:8.10.1 \
  --retry 15 --retry-connrefused --retry-delay 1 -sf "http://app-$TICKET_ID:8080/"

# run the browser tests against http://app-$TICKET_ID:8080/
docker run --rm --network "$NETWORK" --init --cap-drop ALL \
  --security-opt no-new-privileges --shm-size 1g \
  --user "$(id -u):$(id -g)" --tmpfs /tmp -e HOME=/tmp \
  -e BASE_URL="http://app-$TICKET_ID:8080/" \
  -v "$PROJECT_DIR":/work:ro \
  -v "$PROJECT_DIR/qa-artifacts":/artifacts \
  mcr.microsoft.com/playwright:v1.49.1-noble \
  sh -c "cd /work && npx --yes playwright@1.49.1 test"

docker rm -f "app-$TICKET_ID"
docker network rm "$NETWORK"
```

For visual and exploratory checks use the `visual-qa` skill, which builds on this template.

## Dockerfile / docker compose for the Project

When the project has no containerized test setup yet, create one before running tests:

- `Dockerfile` at the project root that builds and serves the production application.
- `docker-compose.test.yml` with a `tests` service (and an `app` service when browser tests need
  one) on a private network, based on pinned images from the table above.
- A **"Running the application"** and a **"Running the tests"** section in the project
  `README.md` with the exact `docker` commands.

Commit these files so every agent runs the tests the same way.

## Delivery contract

The orchestrator does not trust ticket results. When all tickets are closed it clones the trunk
into an empty directory, as a user downloading the repository would, and runs:

1. `docker build -t <image> .`
2. `docker compose -f docker-compose.test.yml run --rm tests`
3. `docker compose up --build --detach --wait` with `docker-compose.yml`: the product must start
   and become healthy so that anyone can try it, not only run its tests.
4. `docker compose run --rm smoke`: the `smoke` service of `docker-compose.yml` is the QA smoke
   test; it exercises the main features end to end against the running application.
5. a check that `README.md` mentions `docker-compose.test.yml`, `docker run` (when a
   `Dockerfile` exists), `docker compose up` and `smoke`.

After these checks the product manager runs a user acceptance test (UAT): it starts the product
with `docker compose up` and verifies every PRD requirement against it. A rejected requirement
becomes a defect ticket too.

Any failure becomes a `P0` defect ticket and delays delivery. To pass it:

- **Run the production build, not only the tests.** Unit test runners such as `vitest` or `jest`
  do not type-check the code, so errors that `tsc` reports in `npm run build` stay invisible until
  the `Dockerfile` runs it. The build must also succeed with the test files present, or exclude them
  through a dedicated build `tsconfig`.
- **Nothing may depend on your working directory.** The clean clone has no `node_modules`, `dist`,
  `test-results`, `qa-artifacts` or locally built images: the test image installs its own
  dependencies (`npm ci`), creates the directories it writes to, and writes only to `/artifacts`
  or `/tmp` when the project is mounted read-only.
- **The product must be runnable.** `docker-compose.yml` starts the application with a healthcheck
  (`docker compose up --build --detach --wait`) and a `smoke` service (`profiles: [smoke]` is fine)
  that depends on the healthy `app` and fails with a non-zero exit code when a main feature breaks.
- **Wait for readiness.** The `tests` service must wait for `app` (healthcheck plus
  `depends_on: condition: service_healthy`) before the first request.
- **Document only verified commands.** Every command in `README.md` (prerequisites, how to start
  the application and its URL, how to run the tests, known limitations) must be copied from a
  command you ran successfully. Never document npm scripts or files that do not exist.
- **Prove it from a clean clone** before reporting `passed` on an infrastructure, QA or final
  ticket: `git clone . "$(mktemp -d)"` (commit first), run the two commands above inside the clone,
  and list both commands and their outcome in `resultEvidence`.

## Evidence

Always list in `resultEvidence`:

- the exact `docker run` / `docker compose` command and the image tag used,
- the test output summary (passed/failed counts),
- paths of reports and screenshots inside `qa-artifacts/`.

## Cleanup

```bash
docker ps -a --filter "name=-$TICKET_ID" -q | xargs -r docker rm -f
docker network ls --filter "name=qa-$TICKET_ID" -q | xargs -r docker network rm
```

Do not run `docker system prune` on a shared host; remove only what you created.

## Database services (PostgreSQL)

Integration tests that need a database use a **throwaway PostgreSQL container** on a private
network, never a server installed on the host and never an external or real database.

```bash
NET="$TICKET_ID-net"
PGPASSWORD="$(head -c 18 /dev/urandom | base64 | tr -dc 'A-Za-z0-9')"   # generated, never committed

docker network create "$NET"
docker run -d --rm --name "$TICKET_ID-postgres" --network "$NET" \
  --cap-drop ALL --cap-add CHOWN --cap-add SETUID --cap-add SETGID --cap-add DAC_OVERRIDE --cap-add FOWNER \
  --security-opt no-new-privileges --pids-limit 256 --memory 1g \
  --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_PASSWORD="$PGPASSWORD" -e POSTGRES_DB=app_test \
  postgres:16-alpine

# wait until it accepts connections
until docker exec "$TICKET_ID-postgres" pg_isready -U postgres -d app_test; do sleep 1; done

# run the tests in another container that joins the same network
docker run --rm --init --cap-drop ALL --security-opt no-new-privileges --network "$NET" \
  --user "$(id -u):$(id -g)" -v "$PROJECT_DIR":/work -w /work \
  -e DATABASE_URL="postgresql://postgres:$PGPASSWORD@$TICKET_ID-postgres:5432/app_test" \
  node:20-alpine sh -c "npm ci --ignore-scripts && npm test"

# clean up
docker rm -f "$TICKET_ID-postgres"; docker network rm "$NET"
```

Rules:

- The database data lives in `tmpfs`: nothing persists and nothing is mounted from the host.
- Do not publish the database port (`-p`) on the host; containers reach it by name on the private network.
- The password is generated per run and passed through environment variables; never write it to a
  file in the project, to logs, or to `resultEvidence`.
- Seed schemas for tests (tables, composite keys, self-referencing and circular foreign keys) with
  `docker exec -i "$TICKET_ID-postgres" psql -U postgres -d app_test -v ON_ERROR_STOP=1 < seed.sql`
  or from the test code; `psql` runs inside the container only.
- For `docker-compose.test.yml`, declare the `postgres` service with a `healthcheck`
  (`pg_isready`) and no `ports` section.
