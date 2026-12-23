"""The product catalog: products, their dated snapshots, imports and watchlists."""

from alembic import op

revision = "0004"
down_revision = "0003"

SCHEMA = """
create table products (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  marketplace text not null default 'US',
  asin text not null check (asin ~ '^[A-Z0-9]{10}$'),
  title text not null default '' check (length(title) <= 500),
  brand text not null default '' check (length(brand) <= 120),
  category text not null default '' check (length(category) <= 200),
  note text not null default '' check (length(note) <= 2000),
  weight_lb numeric(10,4) check (weight_lb >= 0),
  length_in numeric(10,4) check (length_in >= 0),
  width_in numeric(10,4) check (width_in >= 0),
  height_in numeric(10,4) check (height_in >= 0),
  -- The newest known value of each figure, copied from the snapshots when one is added.
  price numeric(12,2),
  rating numeric(3,2),
  review_count integer,
  bsr integer,
  monthly_sales integer,
  monthly_revenue numeric(14,2),
  seller_count integer,
  -- For each figure above: the date it was true and where it came from.
  current jsonb not null default '{}',
  observed_on date,
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (org_id, marketplace, asin),
  unique (org_id, id)
);
create index products_recent on products (org_id, updated_at desc);

create table product_imports (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  filename text not null check (length(filename) between 1 and 200),
  source_label text not null check (length(source_label) between 1 and 80),
  observed_on date not null,
  mapping jsonb not null,
  row_count integer not null,
  created_count integer not null,
  updated_count integer not null,
  skipped_count integer not null,
  problems jsonb not null default '[]',
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  unique (org_id, id)
);
create index product_imports_recent on product_imports (org_id, created_at desc);

create table product_snapshots (
  id bigint generated always as identity primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  product_id uuid not null,
  source text not null check (source in ('csv_import', 'manual', 'amazon_sp_api')),
  source_label text not null check (length(source_label) between 1 and 80),
  import_id uuid,
  observed_on date not null,
  price numeric(12,2) check (price >= 0),
  rating numeric(3,2) check (rating between 0 and 5),
  review_count integer check (review_count >= 0),
  bsr integer check (bsr >= 1),
  monthly_sales integer check (monthly_sales >= 0),
  monthly_revenue numeric(14,2) check (monthly_revenue >= 0),
  seller_count integer check (seller_count >= 0),
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  -- A child row can only point at a parent in the same workspace.
  foreign key (org_id, product_id) references products (org_id, id) on delete cascade,
  foreign key (org_id, import_id) references product_imports (org_id, id) on delete set null (import_id),
  -- Loading the same file again replaces its figures instead of doubling them.
  unique (org_id, product_id, observed_on, source, source_label)
);
create index product_snapshots_history on product_snapshots (org_id, product_id, observed_on, id);

create table watchlists (
  id uuid primary key,
  org_id uuid not null references organizations(id) on delete cascade,
  name text not null check (length(name) between 1 and 80),
  created_by uuid not null references users(id),
  created_at timestamptz not null default now(),
  unique (org_id, name),
  unique (org_id, id)
);

create table watchlist_items (
  org_id uuid not null references organizations(id) on delete cascade,
  watchlist_id uuid not null,
  product_id uuid not null,
  added_by uuid not null references users(id),
  added_at timestamptz not null default now(),
  primary key (watchlist_id, product_id),
  foreign key (org_id, watchlist_id) references watchlists (org_id, id) on delete cascade,
  foreign key (org_id, product_id) references products (org_id, id) on delete cascade
);
create index watchlist_items_product on watchlist_items (org_id, product_id);

alter table products enable row level security;
alter table products force row level security;
create policy products_all on products using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table product_imports enable row level security;
alter table product_imports force row level security;
create policy product_imports_all on product_imports using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table product_snapshots enable row level security;
alter table product_snapshots force row level security;
create policy product_snapshots_all on product_snapshots using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table watchlists enable row level security;
alter table watchlists force row level security;
create policy watchlists_all on watchlists using (org_id = app_org_id()) with check (org_id = app_org_id());

alter table watchlist_items enable row level security;
alter table watchlist_items force row level security;
create policy watchlist_items_all on watchlist_items using (org_id = app_org_id()) with check (org_id = app_org_id());

grant select, insert, update, delete on products, product_snapshots, watchlists, watchlist_items to huntscout_app;
-- An import is a record of what was loaded: it is written once and not changed.
grant select, insert on product_imports to huntscout_app;
"""


def upgrade() -> None:
    op.execute(SCHEMA)


def downgrade() -> None:
    op.execute(
        "drop table watchlist_items, watchlists, product_snapshots, product_imports, products;"
    )
