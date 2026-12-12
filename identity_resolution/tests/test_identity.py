import json
import sqlite3
import subprocess
import sys
from uuid import UUID
import pytest
from identity_resolution.normalizer import crm,pbx,instant,phone
from identity_resolution.matcher import resolve,metrics
from identity_resolution.storage import batch_upsert

# Reserved fictional NANP numbers; no production customer data.
PHONE='+12025550101'
EXCLUDED={'12025550111','12025550112','12025550113'}
T='2026-11-03T08:00:00Z'
def uid(i): return str(UUID(int=i))
def c(i,u=None,**params):
    p={'call_at':T,'phone':PHONE,**params}
    if u: p['uniq']=u
    return crm({'record_id':i,'raw_payload':{'params':p,'note_type':'call_in'}})
def p(i,u,**raw):
    return pbx({'record_id':i,'raw_payload':{'uuid':u,'start_stamp':T,'accountcode':'inbound','caller_id_number':PHONE,**raw}})
def run(cs,ps): return resolve(cs,ps,excluded=EXCLUDED)

def test_exact_raw_note_and_typed():
    a=crm({'record_id':1,'note_raw_payload':{'params':{'uniq':uid(1),'call_at':T},'note_type':'call_in'},'f_148_uuid_zvonka_telefonii':uid(1)})
    d=run([a],[p(11,uid(1))])[0]
    assert d.status=='confirmed' and d.targets==(11,)
    assert d.evidence['uuid_exact'] and d.evidence['crm_uuid_count']==1 and d.evidence['pbx_uuid_count']==1
    assert d.evidence['time_delta_seconds']==0 and d.evidence['direction_agrees']
    assert 'src_06.raw.params.uniq' in d.evidence['uuid_sources']
    assert PHONE not in json.dumps(d.evidence) and uid(1) not in json.dumps(d.evidence)

@pytest.mark.parametrize('cs,ps', [([c(1,uid(1)),c(2,uid(1))],[p(11,uid(1))]),([c(1,uid(1))],[p(11,uid(1)),p(12,uid(1))])])
def test_duplicate(cs,ps): assert {d.status for d in run(cs,ps)}=={'ambiguous'}

def test_phone_only():
    assert run([c(1)],[p(11,uid(1))])[0].status=='candidate'
    assert run([c(1)],[p(11,uid(1)),p(12,uid(2))])[0].status=='ambiguous'
    assert run([c(1,uid(3))],[p(11,uid(1))])[0].status=='unresolved'

@pytest.mark.parametrize('line',sorted(EXCLUDED))
def test_coverage(line):
    d=run([c(1,uid(1),gateway='+'+line),c(2,uid(2))],[p(12,uid(2))]); m=metrics(d)
    assert d[0].status=='coverage_gap' and m['denominator']==1 and m['match_rate']==1
    assert metrics(d[:1])['match_rate'] is None

@pytest.mark.parametrize('raw',[{'start_stamp':None},{'accountcode':'outgoing'},{'start_stamp':'2026-11-03T08:05:01Z'}])
def test_missing_or_conflicting_time_direction(raw): assert run([c(1,uid(1))],[p(11,uid(1),**raw)])[0].status!='confirmed'

def test_invalid_and_conflicting_uuid():
    assert run([c(1,'not-uuid')],[p(11,uid(1))])[0].status=='ambiguous'
    a=crm({'record_id':1,'f_148_uuid_zvonka_telefonii':uid(2),'raw_payload':{'params':{'uniq':uid(1),'call_at':T},'note_type':'call_in'}})
    assert run([a],[p(11,uid(1))])[0].status=='ambiguous'

def test_time_normalization():
    assert instant(T)==instant('2026-11-03T12:00:00+04:00')
    assert instant('2026-11-03T12:00:00') is None
    assert phone('+1 (202) 555-0101')==phone(PHONE)

class Cursor:
    def __init__(self,db): self.db=db
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def executemany(self,sql,rows):
        self.db.executemany(sql.replace('public.record_links','record_links').replace('%s','?').replace('::jsonb',''),rows)
class MockConnection:
    def __init__(self):
        self.db=sqlite3.connect(':memory:')
        self.db.execute('CREATE TABLE record_links(from_record_id INTEGER,to_record_id INTEGER,relation_type TEXT,link_method TEXT,link_status TEXT,evidence TEXT,reviewed_at TEXT,reviewed_by TEXT,UNIQUE(from_record_id,to_record_id,relation_type,link_method))')
    def execute(self,sql,args): return self.db.execute(sql.replace('public.record_links','record_links').replace('%s','?').replace(' FOR UPDATE',''),args)
    def cursor(self): return Cursor(self.db)

def test_batch_replay_and_stale_guard():
    conn=MockConnection(); ds=run([c(1,uid(1))],[p(11,uid(1))]); batch_upsert(conn,ds); batch_upsert(conn,ds)
    assert conn.db.execute('SELECT count(*) FROM record_links').fetchone()==(1,)
    with pytest.raises(RuntimeError): batch_upsert(conn,run([c(1,uid(1))],[p(11,uid(1)),p(12,uid(1))]))
    assert conn.db.execute('SELECT count(*) FROM record_links').fetchone()==(1,)

def test_cli(tmp_path):
    data={'complete_snapshot':True,'crm':[{'record_id':1,'raw_payload':{'params':{'uniq':uid(1),'call_at':T},'note_type':'call_in'}},{'record_id':2,'raw_payload':{'params':{'gateway':'+'+sorted(EXCLUDED)[0]},'note_type':'call_in'}}],'pbx':[{'record_id':11,'raw_payload':{'uuid':uid(1),'start_stamp':T,'accountcode':'inbound'}}]}
    path=tmp_path/'data.json'; path.write_text(json.dumps(data))
    cmd=[sys.executable,'-m','identity_resolution','--dry-run','--input',str(path),'--excluded-gateways',','.join(sorted(EXCLUDED))]
    r=subprocess.run(cmd,capture_output=True,text=True); assert r.returncode==0
    m=json.loads(r.stdout); assert m['denominator']==1 and m['match_rate']==1 and m['statuses']['coverage_gap']==1
    data['complete_snapshot']=False; path.write_text(json.dumps(data)); r=subprocess.run(cmd,capture_output=True,text=True); assert r.returncode==2 and not r.stdout
