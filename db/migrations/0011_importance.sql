-- Importance (docs/importance.md): what the Radar ranks by. Heat stays as one input.
alter table topics add column if not exists importance real default 0;
alter table topics add column if not exists must_know boolean default false;
alter table topics add column if not exists importance_parts jsonb;   -- Parts.as_json() plus "why": [..]
alter table topics add column if not exists importance_at timestamptz;
alter table snapshots add column if not exists importance real;
create index if not exists topics_importance on topics (importance desc);
