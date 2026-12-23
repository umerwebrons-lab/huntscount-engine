"""Opportunities: what a run found, how each one scored, and the evidence behind it."""

from alembic import op

revision = "0006"
down_revision = "0005"

SCHEMA = """
create table opportunities (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  run_id uuid not null,
  -- The listing the opportunity is judged from, as it was named when the run looked at it.
  asin text not null check (asin ~ '^[A-Z0-9]{10}$'),
  title text not null default '' check (length(title) <= 500),
  brand text not null default '' check (length(brand) <= 200),
  category text not null default '' check (length(category) <= 300),
  status text not null check (status in (
    'ranked', 'insufficient_evidence', 'excluded', 'blocked')),
  -- 1 is the best. Set only for ranked results.
  rank integer check (rank >= 1),
  score numeric(5,1) not null check (score between 0 and 100),
  score_low numeric(5,1) not null check (score_low between 0 and 100),
  score_high numeric(5,1) not null check (score_high between 0 and 100),
  known_weight numeric(4,2) not null check (known_weight between 0 and 1),
  confidence numeric(4,3) check (confidence between 0 and 1),
  band text check (band in ('high', 'medium', 'low')),
  rank_value numeric(7,3),
  -- The scoring profile the numbers were worked out with. Old results keep theirs.
  profile text not null check (length(profile) between 1 and 40),
  -- Set when the result has been challenged: does it hold, or is the evidence thin?
  verdict text check (verdict in ('holds', 'weak')),
  -- Dimensions, gates, economics, findings and the case against, as they were scored.
  detail jsonb not null,
  created_at timestamptz not null default now(),
  unique (org_id, id),
  unique (org_id, run_id, asin),
  foreign key (org_id, run_id) references research_runs (org_id, id) on delete cascade,
  check ((rank is null) = (status <> 'ranked')),
  check (score_low <= score and score <= score_high)
);
create index opportunities_ranked on opportunities (org_id, run_id, rank);

create table evidence (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  run_id uuid not null,
  opportunity_id uuid not null,
  -- The order it was gathered in.
  position integer not null check (position >= 1),
  -- The name findings cite it by; unique within its opportunity.
  key text not null check (length(key) between 1 and 80),
  label text not null check (length(label) between 1 and 200),
  value text not null check (length(value) <= 300),
  kind text not null check (kind in ('reading', 'table', 'plan', 'calculation', 'rule', 'lookup')),
  data_class text not null check (data_class in (
    'observed', 'user_supplied', 'provider_estimate', 'platform_estimate', 'assumption',
    'ai_inference', 'derived', 'plan')),
  source text not null check (length(source) between 1 and 300),
  -- The day the value was true, where it has one.
  observed_on date,
  -- For a calculation: how it was worked out, and from which other evidence.
  method text not null default '' check (length(method) <= 500),
  inputs jsonb not null default '[]',
  created_at timestamptz not null default now(),
  unique (opportunity_id, key),
  foreign key (org_id, run_id) references research_runs (org_id, id) on delete cascade,
  foreign key (org_id, opportunity_id) references opportunities (org_id, id) on delete cascade
);
create index evidence_of_run on evidence (org_id, run_id);

alter table opportunities enable row level security;
alter table opportunities force row level security;
create policy opportunities_all on opportunities using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table evidence enable row level security;
alter table evidence force row level security;
create policy evidence_all on evidence using (org_id = app_org_id()) with check (org_id = app_org_id());

grant select, insert, update, delete on opportunities to huntscout_app;
-- Evidence is written with its opportunity and never changed; a step that is done again
-- removes its own rows first.
grant select, insert, delete on evidence to huntscout_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute("drop table evidence, opportunities;")
