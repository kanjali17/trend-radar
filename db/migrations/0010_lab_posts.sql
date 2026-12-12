-- "From the labs": official posts from big tech and AI company accounts, read once a day by the
-- Signal job so their announcements show up even before a multi-source trend forms.
create table if not exists lab_posts (
  id bigserial primary key,
  external_id text unique not null,
  company text not null,
  handle text not null,
  url text not null,
  text text not null,
  links jsonb default '[]'::jsonb,
  likes int default 0,
  reposts int default 0,
  replies int default 0,
  posted_at timestamptz,
  captured_at timestamptz default now()
);
create index if not exists lab_posts_posted on lab_posts (posted_at desc);

alter table lab_posts enable row level security;
drop policy if exists "public read" on lab_posts;
create policy "public read" on lab_posts for select to anon, authenticated using (true);
grant select on lab_posts to anon, authenticated;
