"""Read-only staging/authorized diagnostic adapter. Never exports the corpus."""
import os
from collections import defaultdict, Counter
from datetime import datetime
from .radist_crm import CHANNELS, ident, phone

MESSAGE_SQL = '''SELECT t.record_id, t.f_001_id_soobshcheniya_radist AS message_id,
 t.f_006_id_kanala_radist AS channel_id,t.f_004_id_chata_radist AS chat_key,
 t.f_003_id_soobshcheniya_amocrm AS crm_message_id,t.f_009_data_otpravki_at AS sent_at,
 s.record_key,s.record_kind,s.section_id AS parent_section,s.analysis_run_id,s.is_deleted,
 s.raw_payload,r.mapped
 FROM public.src_17_radist_1_dannye_soobshcheniya_radist t
 LEFT JOIN public.source_records s USING(record_id)
 LEFT JOIN radist_raw.records r ON r.entity_type='messages' AND r.external_id=t.f_001_id_soobshcheniya_radist
 WHERE t.f_006_id_kanala_radist IN ('81082','87228','76759') ORDER BY t.record_id'''
CONTACT_SQL = '''SELECT t.record_id,t.f_001_id_kontakta_amocrm AS id,t.f_005_vse_nomera_telefonov AS phones,
 t.f_008_id_otvetstvennogo_menedzhera AS manager_id,s.raw_payload,s.record_key
 FROM public.src_01_amocrm_1_kontakty_vsya_klientskaya_baza t JOIN public.source_records s USING(record_id)
 WHERE s.section_id=1 AND s.record_kind='contacts' AND s.record_key=t.f_001_id_kontakta_amocrm
 AND s.analysis_run_id IS NULL AND s.is_deleted IS NOT TRUE AND t.f_020_priznak_udaleniya_kontakta IS NOT TRUE'''
RADIST_CONTACT_SQL = '''SELECT t.f_028_id_kontakta_radist AS id,t.f_036_spisok_chatov_klienta AS chats,
 t.f_030_telefon_kontakta_radist_original AS phone,t.f_031_telefon_iz_chata_radist_original AS chat_phone,
 t.f_033_telegram_username AS telegram_username,
 s.raw_payload,r.mapped FROM public.src_18_radist_2_dannye_klienta t JOIN public.source_records s USING(record_id)
 LEFT JOIN radist_raw.records r ON r.entity_type='contacts' AND r.external_id=t.f_028_id_kontakta_radist
 WHERE s.section_id=18 AND s.record_kind='radist_contact' AND s.record_key=t.f_028_id_kontakta_radist
 AND s.analysis_run_id IS NULL AND s.is_deleted IS NOT TRUE'''
TALK_SQL = '''SELECT t.record_id,s.record_key,s.record_kind,t.f_201_id_besedy_talk_id AS talk_id,
 t.f_202_id_chata_chat_id AS chat_id,t.f_203_id_svyazannogo_kontakta AS contact_id,
 t.f_204_id_svyazannoy_sdelki AS deal_id,t.f_213_id_soobshcheniya AS message_id,
 t.f_207_data_i_vremya_sozdaniya_besedy_at AS created_at,t.f_208_data_i_vremya_zakrytiya_besedy_at AS closed_at,
 t.f_209_status_besedy AS status,t.f_209_status_besedy_id AS status_id,t.f_211_id_istochnika_perepiski AS source_id,
 t.f_214_id_sobytiya_vhodyashchego_soobshch AS incoming_event_id,t.f_215_id_sobytiya_ishodyashchego_soobshc AS outgoing_event_id,
 t.f_216_data_i_vremya_soobshcheniya_at AS message_at
 FROM public.src_10_amocrm_10_besedy_i_chaty_amocrm t JOIN public.source_records s USING(record_id)
 WHERE s.section_id=10 AND ((s.record_kind='talks' AND s.record_key=t.f_201_id_besedy_talk_id)
 OR (s.record_kind='talk_messages' AND s.record_key=t.f_213_id_soobshcheniya))
 AND s.analysis_run_id IS NULL AND s.is_deleted IS NOT TRUE'''
DEAL_SQL = '''SELECT t.record_id,t.f_022_id_sdelki AS id,t.f_023_nazvanie_sdelki AS name,
 t.f_024_byudzhet_sdelki AS budget,t.f_025_id_voronki AS pipeline_id,t.f_026_id_tekushchego_etapa AS status_id,
 t.f_030_data_i_vremya_sozdaniya_sdelki_at AS created_at,t.f_032_data_i_vremya_zakrytiya_sdelki_at AS closed_at,
 t.f_034_id_osnovnogo_kontakta AS primary_contact,s.raw_payload,s.record_key
 FROM public.src_02_amocrm_2_sdelki t JOIN public.source_records s USING(record_id)
 WHERE s.section_id=2 AND s.record_kind='leads' AND s.record_key=t.f_022_id_sdelki
 AND s.analysis_run_id IS NULL AND s.is_deleted IS NOT TRUE AND t.f_040_priznak_udaleniya_sdelki IS NOT TRUE'''


EXTERNAL_CODES = {'telegram_user_id':'RADIST_TELEGRAM_USER_ID',
                  'telegram_username':'RADIST_TELEGRAM_USERNAME',
                  'max_user_id':'RADIST_MAX_USER_ID'}
FIELD_SQL = """SELECT t.f_243_kod_polya AS code,t.f_241_id_polya AS typed_id,
 s.raw_payload->>'id' AS raw_id,s.raw_payload->>'code' AS raw_code
 FROM public.src_13_amocrm_13_spravochnik_polzovatelskih_poley t
 JOIN public.source_records s USING(record_id)
 WHERE s.section_id=13 AND s.analysis_run_id IS NULL AND s.is_deleted IS NOT TRUE
 AND lower(t.f_245_tip_sushchnosti_polya) IN ('contact','contacts')
 AND t.f_243_kod_polya=ANY(%s)"""


def field_ids(rows):
    found = defaultdict(list)
    for r in rows:
        code = r.get('code'); raw_id = ident(r.get('raw_id')); typed_id = ident(r.get('typed_id'))
        if r.get('raw_code') == code and raw_id.isdecimal() and typed_id in ('',raw_id):
            found[code].append(raw_id)
    approved = {kind:found[code][0] for kind,code in EXTERNAL_CODES.items() if len(found[code])==1}
    if len(set(approved.values())) != len(approved):
        raise ValueError('external field dictionary collision')
    return approved


def obj(value):
    return value if isinstance(value, dict) else {}


def items(value):
    return value if isinstance(value, list) else []


def phones(value):
    if isinstance(value, list):
        return [p for v in value for p in phones(v)]
    if isinstance(value, dict):
        return phones(value.get('values', value.get('value')))
    return [value] if phone(value) else []


def crm_external(raw, approved):
    found = defaultdict(set)
    for field in items(obj(raw).get('custom_fields_values')):
        field = obj(field)
        for kind, field_id in approved.items():
            if ident(field.get('field_id')) == field_id and ident(field.get('field_code')) in ('',EXTERNAL_CODES[kind]):
                for value in items(field.get('values')):
                    v = ident(obj(value).get('value'))
                    if v:
                        found[kind].add(v)
    return {k:next(iter(v)) for k,v in found.items() if len(v)==1}


def normalize(contacts, talks, deals, clients, messages, approved, available):
    diagnostics = Counter()
    chat_contacts = defaultdict(set)
    client_index = defaultdict(list)
    for row in clients:
        cid = ident(row.get('id'))
        if not cid:
            continue
        client_index[cid].append(row)
        for chat in items(row.get('chats')):
            chat = obj(chat); channel,key = ident(chat.get('connection_id')),ident(chat.get('chat_id'))
            if channel in CHANNELS and key:
                chat_contacts[channel,key].add(cid)
    normalized_contacts = []
    for row in contacts:
        raw = obj(row.get('raw_payload'))
        normalized_contacts.append({k:row.get(k) for k in ('record_id','id','manager_id')} | {'phones':phones(row.get('phones')),
                                    'verified_external':crm_external(raw,approved)})
        diagnostics['crm_contacts_empty_raw'] += not raw
    normalized_messages = []
    for row in messages:
        channel = ident(row.get('channel_id')); key = ident(row.get('message_id'))
        diagnostics[f'{channel}_observed'] += 1
        if not key or row.get('parent_section') != 17 or row.get('record_kind') != 'radist_message' or ident(row.get('record_key')) != key or row.get('analysis_run_id') is not None or row.get('is_deleted') is True:
            diagnostics[f'{channel}_invalid_parent'] += 1
            continue
        raw = obj(row.get('raw_payload')); mapped = obj(row.get('mapped'))
        m = {k:row.get(k) for k in ('record_id','channel_id','crm_message_id','sent_at')}
        m['phones'] = []
        m['verified_external'] = {}
        if ident(raw.get('amocrm_message_id')) and ident(m['crm_message_id']) not in ('',ident(raw['amocrm_message_id'])):
            diagnostics[f'{channel}_crm_id_conflict'] += 1
            m['crm_message_id'] = None
            m['identity_conflict'] = True
        elif not ident(m['crm_message_id']):
            m['crm_message_id'] = raw.get('amocrm_message_id')
        # Never use generic Radist chat_id/source_chat_id as CRM chat_id.
        for field in ('talk_id','chat_id'):
            m['crm_'+field] = raw.get('amocrm_'+field)
        if ident(mapped.get('radist_message_id')) != key or ident(mapped.get('radist_connection_id')) != channel or ident(mapped.get('radist_chat_id')) != ident(row.get('chat_key')):
            mapped = {}
        chat_key = ident(row.get('chat_key'))
        owners = chat_contacts[channel,chat_key] if chat_key else set()
        if len(owners)==1:
            cid = next(iter(owners))
            if len(client_index[cid])==1 and ident(mapped.get('radist_contact_id')) in ('',cid):
                client = client_index[cid][0]; m['contact_key'] = cid
                m['phones'] = phones([client.get('phone'),client.get('chat_phone'),mapped.get('radist_contact_phone'),mapped.get('chat_phone')])
                cm = obj(client.get('mapped'))
                # Explicit API social-profile fields from normalized contact data only.
                profiles = items(cm.get('social_profiles'))
                values = defaultdict(set)
                for profile in profiles:
                    profile = obj(profile); platform = ident(profile.get('social_profile_type',profile.get('type'))).lower()
                    if platform == CHANNELS[channel]:
                        prefix = 'telegram' if platform=='telegram' else 'max'
                        for source,target in [('user_id',prefix+'_user_id'),('username','telegram_username')]:
                            if source=='username' and platform!='telegram':
                                continue
                            value = ident(profile.get(source))
                            if value:
                                values[target].add(value)
                # A Telegram username may also be verified by the exact channel/chat
                # in the saved API contact payload and the typed contact value.
                if channel == '76759' and client.get('telegram_username'):
                    typed = ident(client['telegram_username']).removeprefix('@').casefold()
                    for chat in items(obj(client.get('raw_payload')).get('chats')):
                        chat = obj(chat)
                        value = ident(chat.get('username')).removeprefix('@').casefold()
                        if ident(chat.get('connection_id')) == channel and ident(chat.get('chat_id')) == chat_key and value and value == typed:
                            values['telegram_username'].add(value)
                m['verified_external'] = {k:next(iter(v)) for k,v in values.items() if len(v)==1 and k in approved}
        elif len(owners)>1:
            diagnostics[f'{channel}_chat_owner_conflict'] += 1
            m['identity_conflict'] = True
        normalized_messages.append(m)
    normalized_deals = []
    for row in deals:
        raw = obj(row.get('raw_payload'))
        embedded = items(obj(raw.get('_embedded')).get('contacts'))
        ids = {ident(row.get('primary_contact'))} | {ident(obj(x).get('id')) for x in embedded}
        normalized_deals.append({k:v for k,v in row.items() if k != 'raw_payload'} | {'contact_ids':sorted(ids-{''})})
    def iso(row):
        return {k:v.isoformat() if isinstance(v,datetime) else v for k,v in row.items()}
    return {'available_channels':available,'contacts':normalized_contacts,'talks':[iso(x) for x in talks],
            'deals':[iso(x) for x in normalized_deals],'messages':[iso(x) for x in normalized_messages],
            'deal_history_complete':False,'input_diagnostics':dict(diagnostics)}


def read_database():
    import psycopg
    from psycopg.rows import dict_row
    dsn = os.environ['P1_04_READONLY_DATABASE_URL']
    available = os.environ.get('P1_04_AVAILABLE_CHANNELS','').split(',') if os.environ.get('P1_04_AVAILABLE_CHANNELS') else []
    if not set(available)<=CHANNELS.keys():
        raise ValueError('invalid channel configuration')
    with psycopg.connect(dsn,row_factory=dict_row,autocommit=False) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        conn.execute("SET LOCAL statement_timeout = '120s'")
        approved = field_ids(conn.execute(FIELD_SQL,(list(EXTERNAL_CODES.values()),)).fetchall())
        corpus = [conn.execute(q).fetchall() for q in (CONTACT_SQL,TALK_SQL,DEAL_SQL,RADIST_CONTACT_SQL,MESSAGE_SQL)]
        registry = conn.execute('''SELECT section_id,source_field_number,storage_table,physical_columns FROM public.field_registry
                                    WHERE section_id IN (20,21)''').fetchall()
        conn.rollback()
    snapshot = normalize(*corpus,approved,available)
    snapshot['registry'] = registry
    snapshot['input_diagnostics']['verified_external_field_count'] = len(approved)
    return snapshot
