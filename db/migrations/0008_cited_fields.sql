-- Source ids for generated fields that used to be shown without a citation (spec hard rule:
-- every generated sentence cites a stored source). Null means the row was written before these
-- columns existed: the app treats it as uncited and the explainer job regenerates it.
--   explainers.affects_source_ids       : backs "Matters to: ..."
--   explainers.action_source_ids        : backs the Skip reason (action_reason)
--   breakouts.claim_summary_source_ids  : backs the one-line claim summary
-- Glossary entries stay in explainers.glossary (jsonb) and gain a source_ids array per term.
alter table explainers add column if not exists affects_source_ids bigint[];
alter table explainers add column if not exists action_source_ids bigint[];
alter table breakouts add column if not exists claim_summary_source_ids bigint[];
