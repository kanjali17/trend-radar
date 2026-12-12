-- Two-source rule: a paper's arXiv and Hugging Face Papers listings are one source, not two
-- (jobs/score.py source_families). Recount every topic once; the trends job keeps it that way.
update topics t set source_count = sub.n
from (
  select ti.topic_id,
         count(distinct case when i.source = 'arxiv' or (i.source = 'hf' and i.external_id like 'paper:%') then 'papers'
                             else i.source end) as n
  from topic_items ti join items i on i.id = ti.item_id
  group by ti.topic_id
) sub
where sub.topic_id = t.id and t.source_count <> sub.n;
