-- Tech press items used to be stored as source 'rss' (with company blogs). They are now source
-- 'news', a source of their own. Drop the old copies so one article doesn't count as two sources;
-- the next trends run fetches them again under 'news'.
delete from items
where source = 'rss'
  and url ~ '^https?://(www\.)?(techcrunch\.com|theverge\.com|arstechnica\.com)/';
