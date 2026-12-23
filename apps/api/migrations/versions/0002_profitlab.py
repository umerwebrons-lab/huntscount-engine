"""Reference tables (fees, tariffs) and saved financial scenarios."""

from alembic import op

revision = "0002"
down_revision = "0001"

SCHEMA = """
create table reference_tables (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  kind text not null check (kind in ('fba_fulfilment','referral','storage','tariff_set')),
  marketplace text not null default 'US',
  name text not null check (length(name) between 1 and 120),
  version text not null check (length(version) between 1 and 40),
  effective_from date not null,
  effective_to date check (effective_to is null or effective_to >= effective_from),
  source_url text not null,
  note text not null default '',
  status text not null default 'draft' check (status in ('draft','verified','retired')),
  data jsonb not null,
  created_by uuid not null references users(id),
  verified_by uuid references users(id),
  verified_at timestamptz,
  created_at timestamptz not null default now(),
  unique (org_id, kind, marketplace, version),
  check ((status = 'draft') = (verified_at is null))
);
create index reference_tables_lookup on reference_tables (org_id, kind, marketplace, effective_from desc);

create table financial_scenarios (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  name text not null check (length(name) between 1 and 120),
  inputs jsonb not null,
  outputs jsonb not null,
  engine_version text not null,
  fee_table_version text,
  tariff_set_version text,
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index financial_scenarios_org on financial_scenarios (org_id, updated_at desc);

alter table reference_tables enable row level security;
alter table reference_tables force row level security;
create policy reference_tables_all on reference_tables using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table financial_scenarios enable row level security;
alter table financial_scenarios force row level security;
create policy financial_scenarios_all on financial_scenarios using (org_id = app_org_id()) with check (org_id = app_org_id());

grant select, insert, update, delete on reference_tables, financial_scenarios to huntscout_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("drop table financial_scenarios, reference_tables;")
