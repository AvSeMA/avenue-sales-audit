-- Draft: apply only after dependency gates, staging verification and owner approval.
-- Existing unique key: (from_record_id,to_record_id,relation_type,link_method).
BEGIN;
ALTER TABLE public.record_links DROP CONSTRAINT record_links_link_status_check;
ALTER TABLE public.record_links ADD CONSTRAINT record_links_link_status_check
CHECK (link_status IN ('candidate','confirmed','rejected','ambiguous','unresolved'));
-- Protect 1:1 confirmations for this new relation, even across link methods.
CREATE UNIQUE INDEX p1_03_confirmed_from ON public.record_links(from_record_id)
WHERE relation_type='amocrm_onlinepbx_call' AND link_status='confirmed';
CREATE UNIQUE INDEX p1_03_confirmed_to ON public.record_links(to_record_id)
WHERE relation_type='amocrm_onlinepbx_call' AND link_status='confirmed';
COMMIT;
