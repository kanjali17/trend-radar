-- "Not interested" (apps/web/lib/hidden.ts): let signed-in readers sync the stories they dismissed.
-- Same list as SYNCED_KEYS in apps/web/lib/merge.ts, plus tr.hidden.
alter table user_state drop constraint if exists user_state_key_check;
alter table user_state add constraint user_state_key_check check (key in ('tr.interests', 'tr.follows',
  'tr.concepts', 'tr.visit', 'tr.seen', 'tr.onboarded', 'tr.signalRead', 'tr.caughtUp', 'tr.companies',
  'tr.savedStories', 'tr.recallTopics', 'tr.stack', 'tr.hidden'));
