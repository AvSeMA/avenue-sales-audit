import json
import sqlite3
import subprocess
import sys

import pytest
from identity_resolution.radist_crm import resolve, batch_parameters, METHOD


def data():
    return {"deal_history_complete": True, "available_channels": ["81082", "87228", "76759"], "contacts": [
        {"record_id": 100, "id": "c1", "phones": ["+70000000001"], "verified_external": {"max_user_id": "m1", "telegram_user_id": "t1"}}],
        "talks": [{"record_id": 200, "message_id": "crm1", "talk_id": "talk1", "contact_id": "c1", "deal_id": "d1"}],
        "deals": [{"record_id": 300, "id": "d1", "contact_ids": ["c1"], "created_at": "2026-11-01T00:00:00+04:00", "open_interval_verified": True}],
        "messages": [{"record_id": 1, "channel_id": "81082", "crm_message_id": "crm1", "contact_key": "r1", "sent_at": "2026-11-02T00:00:00+04:00"}]}


def test_direct_and_projection():
    links, projections, metrics = resolve(data())
    assert len(links) == 3 and all(x['link_status'] == 'confirmed' for x in links)
    assert {x['section'] for x in projections} == {20, 21}
    assert metrics['81082']['coverage'] == 1
    assert resolve(data()) == resolve(data())


def test_missing_raw_and_names_only():
    s = data(); s['messages'][0] = {'record_id': 1, 'channel_id': '81082', 'raw_payload': None, 'name': 'synthetic'}
    links, projections, metrics = resolve(s)
    assert not links and not projections and metrics['81082']['coverage'] == 0


def test_phone_only_and_changed_phone():
    s = data(); m = s['messages'][0]; m.pop('crm_message_id'); m['phones'] = ['8 (000) 000-00-01']
    assert {x['link_status'] for x in resolve(s)[0]} == {'candidate'}
    m['phones'] = ['+70000000002']; m['verified_external'] = {'max_user_id': 'm1'}
    assert any(x['link_status'] == 'confirmed' and x['relation_type'] == 'radist_crm_contact' for x in resolve(s)[0])
    assert not resolve(s)[1]


def test_multichat_multichannel():
    s = data(); s['messages'] = [{'record_id': i, 'channel_id': c, 'contact_key': 'r1', 'verified_external': f} for i,c,f in [(1,'81082',{'max_user_id':'m1'}),(2,'76759',{'telegram_user_id':'t1'}),(3,'81082',{'max_user_id':'m1'})]]
    links, _, m = resolve(s)
    assert len(links) == 3 and {x['to_record_id'] for x in links} == {100}
    assert m['81082']['coverage'] == m['76759']['coverage'] == 1


def test_shared_phone():
    s = data(); s['messages'][0]['phones'] = ['+70000000001']; s['contacts'].append({'record_id':101,'id':'c2','phones':['+70000000001']})
    links, proj, m = resolve(s); contacts = [x for x in links if x['relation_type'] == 'radist_crm_contact']
    assert {x['link_status'] for x in contacts} == {'ambiguous'}
    assert all(x['evidence']['candidate_record_ids'] == [100,101] for x in contacts)
    assert not proj and m['81082']['ambiguity'] == 1


def test_parallel_deals():
    s = data(); s['deals'].append({**s['deals'][0], 'id':'d2','record_id':301})
    links, projections, _ = resolve(s)
    assert {x['link_status'] for x in links if x['relation_type'] == 'radist_crm_deal'} == {'ambiguous'}
    assert {x['section'] for x in projections} == {20}
    assert projections[0]['fields'][63] is None


def test_unavailable():
    s = data(); s['available_channels'].remove('81082')
    links, projections, m = resolve(s)
    assert not links and not projections and m['81082']['coverage'] is None and m['81082']['total'] is None


def test_replay_mock_and_collision():
    s = data(); links, _, _ = resolve(s)
    db = sqlite3.connect(':memory:')
    db.execute('create table links (a integer,b integer,r text,m text,status text,evidence text,unique(a,b,r,m))')
    sql = 'insert into links values (:from_record_id,:to_record_id,:relation_type,:link_method,:link_status,:evidence) on conflict(a,b,r,m) do update set status=excluded.status,evidence=excluded.evidence'
    for _ in range(2): db.executemany(sql, batch_parameters(links))
    assert db.execute('select count(*) from links').fetchone()[0] == 3
    assert all(x['link_method'] == METHOD for x in links)
    s['messages'][0]['record_id'] = 200
    with pytest.raises(ValueError): resolve(s)


def test_external_collision():
    s = data(); s['messages'] = [{'record_id':i,'channel_id':'81082','contact_key':str(i),'verified_external':{'max_user_id':'m1'}} for i in [1,2]]
    assert {x['link_status'] for x in resolve(s)[0]} == {'ambiguous'}


def test_cli(tmp_path):
    p = tmp_path / 'fixture.json'; p.write_text(json.dumps(data()))
    result = subprocess.run([sys.executable,'-m','identity_resolution.radist_crm','--dry-run','--snapshot',str(p)],capture_output=True,text=True)
    assert result.returncode == 0 and json.loads(result.stdout)['81082']['coverage'] == 1
    assert 'crm1' not in result.stdout and 'c1' not in result.stdout


def test_weak_time_manager_and_incomplete_deal_history():
    s = data(); m=s['messages'][0]; m.pop('crm_message_id'); m['manager_id']='mgr'; s['contacts'][0]['manager_id']='mgr'
    s['talks'][0]['message_at']=m['sent_at']; s['time_window_seconds']=60
    assert {x['link_status'] for x in resolve(s)[0]} == {'candidate'}
    m['crm_message_id']='crm1'; s['deal_history_complete']=False
    links, projections, _=resolve(s)
    assert {x['section'] for x in projections} == {20}
    assert {x['link_status'] for x in links if x['relation_type']=='radist_crm_deal'} == {'candidate'}


def test_registry_projection_all_columns():
    from pathlib import Path
    from identity_resolution.radist_crm_registry import physical_rows
    registry=json.loads(Path(__file__).with_name('registry_60_104.json').read_text())
    s=data(); s['deals'][0].update(budget='123.45',pipeline_id='379278',status_id='stage-1')
    links, projections, _=resolve(s)
    rows=physical_rows(projections,links,registry)
    assert len(rows[0]['values'])==19 and len(rows[1]['values'])==52
    assert rows[1]['values']['f_079_tekushchiy_etap_sdelki_id']=='stage-1'
    assert str(rows[1]['values']['f_082_byudzhet_sdelki'])=='123.45'
    assert rows[1]['values']['f_080_etap_sdelki_na_moment_soobshcheniy'] is None
    with pytest.raises(ValueError): physical_rows(projections,[],registry)
    with pytest.raises(ValueError): physical_rows(projections,links,registry[:-1])


def test_normalized_reader_refuses_legacy_collision_and_generic_chat_id():
    from identity_resolution.radist_crm_reader import normalize
    contact={'record_id':100,'id':'c1','raw_payload':{'custom_fields_values':[{'field_id':1,'values':[{'value':'t1'}]}]}}
    client={'id':'r1','chats':[{'connection_id':'76759','chat_id':'chat'}],
            'mapped':{'social_profiles':[{'type':'telegram','user_id':'t1'}]}}
    msg={'record_id':1,'message_id':'m1','record_key':'m1','parent_section':17,'record_kind':'radist_message',
         'channel_id':'76759','chat_key':'chat','raw_payload':{'chat_id':'not-a-crm-chat'}}
    bad={**msg,'record_id':2,'record_key':'other-key'}
    s=normalize([contact],[],[],[client],[msg,bad],{'telegram_user_id':'1'},['76759'])
    assert s['input_diagnostics']['76759_invalid_parent']==1
    assert s['messages'][0]['crm_chat_id'] is None
    assert [x['link_status'] for x in resolve(s)[0]]==['confirmed']
    s=normalize([contact],[],[],[client],[msg],{},['76759'])
    assert not resolve(s)[0]


class FakeConnection:
    def __init__(self, identities, existing=()):
        self.identities=identities; self.existing=existing; self.writes={}; self.sql=[]
    def execute(self, sql, args):
        self.sql.append(sql); self.result=self.identities.get(args[0]) if 'source_records' in sql else self.existing
        return self
    def fetchone(self): return self.result
    def fetchall(self): return self.result
    def cursor(self): return self
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def executemany(self,sql,rows):
        self.sql.append(sql)
        for row in rows:
            self.writes[tuple(row[k] for k in ('from_record_id','to_record_id','relation_type','link_method'))]=row


def test_staging_batch_replay_and_rekey_guard():
    from identity_resolution.radist_crm_storage import batch_upsert
    links,_,_=resolve(data())
    identities={1:(17,'radist_message','m1'),100:(1,'contacts','c1'),200:(10,'talks','t1'),300:(2,'leads','d1')}
    conn=FakeConnection(identities)
    with pytest.raises(RuntimeError): batch_upsert(conn,links,identities)
    for _ in range(2): assert batch_upsert(conn,links,identities,full_snapshot_verified=True)==3
    assert len(conn.writes)==3
    assert not any('set_config' in sql or 'UPDATE public.source_records' in sql for sql in conn.sql)
    conn=FakeConnection({**identities,1:(17,'radist_message','different-key')})
    with pytest.raises(RuntimeError): batch_upsert(conn,links,identities,full_snapshot_verified=True)
    assert not conn.writes
    conn=FakeConnection(identities,[(1,100,'radist_crm_contact','confirmed',METHOD,'reviewed',None)])
    with pytest.raises(RuntimeError): batch_upsert(conn,links,identities,full_snapshot_verified=True)
    assert not conn.writes


def test_dictionary_verifies_raw_id_when_typed_id_missing():
    from identity_resolution.radist_crm_reader import field_ids
    code='RADIST_TELEGRAM_USERNAME'
    row={'code':code,'typed_id':None,'raw_id':'1','raw_code':code}
    assert field_ids([row])=={'telegram_username':'1'}
    assert field_ids([row,row])=={}
    assert field_ids([{**row,'typed_id':'2'}])=={}
