"""Identity tables with row-level security."""

from alembic import op

revision = "0001"
down_revision = None

ROLES = "('owner','admin','researcher','viewer')"

SCHEMA = f"""
do $$ begin
  if not exists (select from pg_roles where rolname = 'huntscout_app') then
    create role huntscout_app login nosuperuser nocreatedb nocreaterole nobypassrls;
  end if;
end $$;

create function app_org_id() returns uuid language sql stable as
  $f$ select nullif(current_setting('app.org_id', true), '')::uuid $f$;
create function app_user_id() returns uuid language sql stable as
  $f$ select nullif(current_setting('app.user_id', true), '')::uuid $f$;

create table users (
  id uuid primary key,
  auth_subject text not null unique,
  email text not null,
  name text not null,
  created_at timestamptz not null default now()
);
create index users_email on users (email);

create table dev_credentials (
  email text primary key,
  user_id uuid not null references users(id) on delete cascade,
  password_hash text not null
);

create table organizations (
  id uuid primary key,
  name text not null check (length(name) between 1 and 80),
  created_at timestamptz not null default now()
);

create table memberships (
  org_id uuid not null references organizations(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  role text not null check (role in {ROLES}),
  created_at timestamptz not null default now(),
  primary key (org_id, user_id)
);
create index memberships_user on memberships (user_id);

create table invitations (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  email text not null,
  role text not null check (role in {ROLES}),
  token_hash text not null unique,
  invited_by uuid not null references users(id),
  expires_at timestamptz not null,
  accepted_at timestamptz,
  revoked_at timestamptz,
  created_at timestamptz not null default now()
);
create index invitations_org on invitations (org_id);

create table audit_logs (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  actor_id uuid not null references users(id),
  action text not null,
  target text not null,
  details jsonb not null default '{{}}',
  created_at timestamptz not null default now()
);
create index audit_logs_org on audit_logs (org_id, created_at desc);

alter table organizations enable row level security;
alter table organizations force row level security;
create policy org_read on organizations for select using (
  id = app_org_id()
  or exists (select 1 from memberships m where m.org_id = organizations.id and m.user_id = app_user_id())
);
create policy org_insert on organizations for insert with check (id = app_org_id());
create policy org_update on organizations for update using (id = app_org_id()) with check (id = app_org_id());

alter table memberships enable row level security;
alter table memberships force row level security;
create policy member_read on memberships for select using (org_id = app_org_id() or user_id = app_user_id());
create policy member_insert on memberships for insert with check (org_id = app_org_id());
create policy member_update on memberships for update using (org_id = app_org_id()) with check (org_id = app_org_id());
create policy member_delete on memberships for delete using (org_id = app_org_id());

alter table invitations enable row level security;
alter table invitations force row level security;
create policy invitation_all on invitations using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table audit_logs enable row level security;
alter table audit_logs force row level security;
create policy audit_read on audit_logs for select using (org_id = app_org_id());
create policy audit_insert on audit_logs for insert with check (org_id = app_org_id());

grant usage on schema public to huntscout_app;
grant select, insert, update on users, organizations, invitations to huntscout_app;
grant select, insert on dev_credentials, audit_logs to huntscout_app;
grant select, insert, update, delete on memberships to huntscout_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute(
        "drop table audit_logs, invitations, memberships, organizations, dev_credentials, users;"
        "drop function app_org_id(); drop function app_user_id();"
    )
