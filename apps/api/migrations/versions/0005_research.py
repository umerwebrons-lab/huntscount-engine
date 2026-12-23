"""Research missions: durable runs, their steps, events, approvals and the work queue."""

from alembic import op

revision = "0005"
down_revision = "0004"

SCHEMA = """
create table research_missions (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  name text not null check (length(name) between 1 and 120),
  depth text not null check (depth in ('quick', 'standard', 'deep')),
  constraints jsonb not null,
  constraints_version integer not null default 1,
  limits jsonb not null default '{}',
  spend_cap_usd numeric(12,2) not null default 0 check (spend_cap_usd >= 0),
  -- Sent by the client when it starts a mission, so that a repeated request starts one.
  idempotency_key text check (length(idempotency_key) between 8 and 80),
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  unique (org_id, id),
  unique (org_id, idempotency_key)
);
create index research_missions_recent on research_missions (org_id, created_at desc);

create table research_runs (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  mission_id uuid not null,
  attempt integer not null check (attempt >= 1),
  resumed_from uuid,
  status text not null check (status in (
    'queued', 'planning', 'running', 'waiting_approval', 'waiting_provider', 'paused',
    'validating', 'completed', 'completed_partial', 'failed', 'cancelling', 'cancelled')),
  status_reason text not null default '' check (length(status_reason) <= 500),
  -- The constraints in force: the mission's, plus any change a person approved.
  constraints jsonb not null,
  budget jsonb not null,
  spent jsonb not null,
  result jsonb,
  -- Raised by every change of status, so that a stale writer can be told apart.
  version integer not null default 1,
  event_seq integer not null default 0,
  retry_at timestamptz,
  started_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  started_at timestamptz,
  finished_at timestamptz,
  unique (org_id, id),
  unique (org_id, mission_id, attempt),
  foreign key (org_id, mission_id) references research_missions (org_id, id) on delete cascade,
  foreign key (org_id, resumed_from) references research_runs (org_id, id)
    on delete set null (resumed_from)
);
create index research_runs_recent on research_runs (org_id, created_at desc);
-- A mission has at most one run that is not finished.
create unique index research_runs_one_active on research_runs (org_id, mission_id)
  where status not in ('completed', 'completed_partial', 'failed', 'cancelled');

create table run_steps (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  run_id uuid not null,
  position integer not null check (position >= 1),
  stage text not null check (length(stage) between 1 and 40),
  kind text not null check (length(kind) between 1 and 40),
  title text not null check (length(title) between 1 and 200),
  -- A run cannot finish without a critical step; without another it finishes with a gap.
  critical boolean not null,
  status text not null check (status in (
    'pending', 'running', 'succeeded', 'failed_final', 'skipped', 'cancelled')),
  input jsonb not null,
  input_hash text not null,
  -- hash(run, kind, input): the same work is never planned twice in one run.
  idempotency_key text not null,
  output jsonb,
  error jsonb,
  attempts integer not null default 0,
  -- Set when the result was taken from the same step of an earlier attempt.
  reused_from uuid,
  available_at timestamptz,
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz not null default now(),
  foreign key (org_id, run_id) references research_runs (org_id, id) on delete cascade,
  unique (org_id, idempotency_key),
  unique (run_id, position)
);
create index run_steps_reuse on run_steps (org_id, kind, input_hash) where status = 'succeeded';

create table run_events (
  org_id uuid not null references organizations(id) on delete cascade,
  run_id uuid not null,
  seq integer not null,
  type text not null check (length(type) between 1 and 40),
  payload jsonb not null,
  at timestamptz not null,
  primary key (run_id, seq),
  foreign key (org_id, run_id) references research_runs (org_id, id) on delete cascade
);

create table run_approvals (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  run_id uuid not null,
  kind text not null check (length(kind) between 1 and 40),
  title text not null check (length(title) between 1 and 200),
  reason text not null check (length(reason) <= 1000),
  -- The change asked for, and the figures behind the request.
  proposal jsonb not null,
  evidence jsonb not null,
  status text not null check (status in ('pending', 'approved', 'rejected', 'expired')),
  decided_by uuid references users(id),
  decided_at timestamptz,
  note text not null default '' check (length(note) <= 500),
  expires_at timestamptz not null,
  created_at timestamptz not null default now(),
  unique (org_id, id),
  foreign key (org_id, run_id) references research_runs (org_id, id) on delete cascade
);
create index run_approvals_run on run_approvals (org_id, run_id, created_at);

create table strategy_revisions (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  run_id uuid not null,
  before jsonb not null,
  after jsonb not null,
  reason text not null check (length(reason) <= 1000),
  approval_id uuid,
  -- Empty when the director made a change it is allowed to make alone.
  approved_by uuid references users(id),
  created_at timestamptz not null default now(),
  foreign key (org_id, run_id) references research_runs (org_id, id) on delete cascade,
  foreign key (org_id, approval_id) references run_approvals (org_id, id)
);
create index strategy_revisions_run on strategy_revisions (org_id, run_id, created_at);

-- The work queue carries identifiers only. Workers read it across workspaces, so it has
-- no row-level security; everything it points at does.
create table run_queue (
  run_id uuid primary key references research_runs(id) on delete cascade,
  org_id uuid not null references organizations(id) on delete cascade,
  available_at timestamptz not null,
  lease_owner text,
  lease_until timestamptz
);
create index run_queue_next on run_queue (available_at);

alter table research_missions enable row level security;
alter table research_missions force row level security;
create policy research_missions_all on research_missions using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table research_runs enable row level security;
alter table research_runs force row level security;
create policy research_runs_all on research_runs using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table run_steps enable row level security;
alter table run_steps force row level security;
create policy run_steps_all on run_steps using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table run_events enable row level security;
alter table run_events force row level security;
create policy run_events_all on run_events using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table run_approvals enable row level security;
alter table run_approvals force row level security;
create policy run_approvals_all on run_approvals using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table strategy_revisions enable row level security;
alter table strategy_revisions force row level security;
create policy strategy_revisions_all on strategy_revisions using (org_id = app_org_id()) with check (org_id = app_org_id());

grant select, insert, update, delete on research_missions, research_runs, run_steps, run_approvals, run_queue to huntscout_app;
-- Events and revisions are a record: written once, never changed.
grant select, insert on run_events, strategy_revisions to huntscout_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute(
        "drop table run_queue, strategy_revisions, run_approvals, run_events, run_steps, "
        "research_runs, research_missions;"
    )
