"""Read a consistent corpus without exporting CRM payloads to files or logs."""
CRM_SQL = '''SELECT s.record_id,s.raw_payload,
 c.f_148_uuid_zvonka_telefonii,c.f_149_napravlenie_zvonka,c.f_150_data_i_vremya_zvonka_at,
 c.f_151_nomer_telefona_klienta_normalized,c.f_151_nomer_telefona_klienta_original,
 COALESCE(n.payload,'{}'::jsonb) AS note_raw_payload,
 n.n>1 AS note_conflict,n.n AS note_count
 FROM public.source_records s
 LEFT JOIN public.src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr c USING(record_id)
 LEFT JOIN LATERAL (
 SELECT count(*) n,jsonb_agg(ns.raw_payload ORDER BY ns.record_id)->0 AS payload
 FROM public.src_06_amocrm_6_primechaniya nt JOIN public.source_records ns USING(record_id)
 WHERE ns.section_id=6 AND ns.is_deleted IS NOT TRUE AND ns.analysis_run_id IS NULL
 AND nt.f_130_id_primechaniya=COALESCE(c.f_147_id_primechaniya_zvonka,s.raw_payload->>'id')
 ) n ON true
 WHERE s.section_id=7 AND s.is_deleted IS NOT TRUE AND s.analysis_run_id IS NULL
 ORDER BY s.record_id'''
PBX_SQL = '''SELECT s.record_id,s.raw_payload,
 p.f_001_unikalnyy_identifikator_zvonka,p.f_002_data_i_vremya_nachala_zvonka_at,
 p.f_004_napravlenie_zvonka,p.f_005_nomer_zvonyashchego,p.f_007_nomer_poluchatelya,
 p.f_008_telefonnaya_liniya_original,p.f_008_telefonnaya_liniya_normalized
 FROM public.source_records s
 LEFT JOIN public.src_33_onlinepbx_1_onlinepbx_sobiraemye_dannye_po p USING(record_id)
 WHERE s.section_id=33 AND s.is_deleted IS NOT TRUE AND s.analysis_run_id IS NULL
 ORDER BY s.record_id'''
ORPHANS_SQL = '''SELECT count(*) AS n FROM public.source_records n
 WHERE n.section_id=6 AND n.is_deleted IS NOT TRUE AND n.analysis_run_id IS NULL
 AND n.raw_payload->>'note_type' IN ('call','call_in','call_out')
 AND NOT EXISTS (SELECT 1 FROM public.source_records c
 LEFT JOIN public.src_07_amocrm_7_zvonki_zaregistrirovannye_v_amocr t USING(record_id)
 WHERE c.section_id=7 AND c.is_deleted IS NOT TRUE AND c.analysis_run_id IS NULL
 AND COALESCE(t.f_147_id_primechaniya_zvonka,c.raw_payload->>'id')=n.raw_payload->>'id')'''


def read_database(database_url):
    import psycopg
    from psycopg.rows import dict_row
    with psycopg.connect(database_url,row_factory=dict_row,autocommit=False) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL statement_timeout = '60s'")
        cs=conn.execute(CRM_SQL).fetchall()
        ps=conn.execute(PBX_SQL).fetchall()
        orphan=conn.execute(ORPHANS_SQL).fetchone()['n']
        conn.rollback()
    return cs,ps,{'orphan_call_notes':orphan,'crm_missing_note':sum(r['note_count']==0 for r in cs), 'crm_duplicate_note':sum(r['note_count']>1 for r in cs)}
