"""Data-source connections, the call log and the response cache."""

from alembic import op

revision = "0003"
down_revision = "0002"

SCHEMA = """
create table provider_connections (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  provider_key text not null check (length(provider_key) between 1 and 40),
  credential bytea,
  credential_set_by uuid references users(id),
  credential_set_at timestamptz,
  last_check_at timestamptz,
  last_check_ok boolean,
  last_check_detail text,
  unique (org_id, provider_key)
);

create table provider_calls (
  id bigint generated always as identity primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  provider_key text not null,
  operation text not null,
  ok boolean not null,
  status_code integer,
  duration_ms integer not null,
  created_at timestamptz not null default now()
);
create index provider_calls_recent on provider_calls (org_id, created_at desc);

create table provider_cache (
  org_id uuid not null references organizations(id) on delete cascade,
  provider_key text not null,
  cache_key text not null,
  payload jsonb not null,
  fetched_at timestamptz not null,
  expires_at timestamptz not null,
  primary key (org_id, provider_key, cache_key)
);

alter table provider_connections enable row level security;
alter table provider_connections force row level security;
create policy provider_connections_all on provider_connections using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table provider_calls enable row level security;
alter table provider_calls force row level security;
create policy provider_calls_all on provider_calls using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table provider_cache enable row level security;
alter table provider_cache force row level security;
create policy provider_cache_all on provider_cache using (org_id = app_org_id()) with check (org_id = app_org_id());

grant select, insert, update, delete on provider_connections, provider_cache to huntscout_app;
-- The call log is append-only for the application.
grant select, insert on provider_calls to huntscout_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("drop table provider_cache, provider_calls, provider_connections;")
