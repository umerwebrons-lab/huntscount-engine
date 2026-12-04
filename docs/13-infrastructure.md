# Infrastructure and Deployment

## Environments

| Env | Purpose | Data |
|---|---|---|
| local | Development with Docker Compose (web, api, worker, postgres+pgvector, redis, minio) | mock and imports; real keys optional |
| ci | GitHub Actions with service containers | fixtures only |
| staging | Pre-release, live provider contract tests | test tenants |
| production | Customers | live only |

## Hosting (initial)

| Part | Recommendation | Alternative |
|---|---|---|
| Web | Vercel or a container beside the API | Netlify |
| API and workers | Container platform (Render, Railway or Fly.io) | AWS ECS when scale or SP-API controls require |
| Postgres | Managed with point-in-time recovery and pgvector | Neon, Supabase, RDS |
| Redis | Managed | |
| Object storage | S3 or R2 | |
| Edge | WAF and rate limiting | |

Choose in milestone 5; everything is containerised so the choice stays reversible. SP-API integration likely favours AWS for its security controls.

## CI/CD

Pull request: lint (ruff, eslint), types (mypy, tsc), unit and integration tests, migration check from empty and from previous release, OpenAPI client drift, secret and dependency scan, build images. Main: deploy staging, smoke and E2E. Production: manual approval, expand-contract migrations, rolling deploy, workers drain before replacement.

## Operations

- Traces across API → worker → provider and model calls.
- Alerts: error rate, queue age, stuck leases, provider circuit open, spend anomaly, backup failure.
- Dashboards: mission success rate, duration, cost per mission, provider tokens.
- Runbooks: provider outage, key leak, restore, runaway spend, provider termination deletion.
- Kill switches per provider, per model tier and for mission creation.

## Backup and recovery

Continuous WAL archiving (RPO 15 min), daily snapshots kept 30 days, versioned object storage, quarterly restore drill, RTO 4 h.

## Secrets

Platform secret manager; separate keys per environment; envelope encryption for tenant credentials; no secrets in the repo.

## Local startup (to be made real in milestone 0)

Prerequisites: Python 3.13+, Node 24 LTS or newer, Docker Desktop with WSL2, Git. As of 2026-12-05 this machine has Node 26.13.0 and Git 2.56.0; Python and Docker are not installed. Exact commands will be written into the README once they have been run successfully.
