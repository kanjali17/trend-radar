-- Free sources: community posts and comments (Hacker News, Bluesky) are stored as kind 'post'.
-- 'x_post' stays valid for the optional paid X integration.
alter table sources drop constraint if exists sources_kind_check;
alter table sources add constraint sources_kind_check
  check (kind in ('origin', 'primary', 'discussion', 'post', 'x_post'));
