from identity_resolution.summari_pbx import match, mock_upsert, report


def fixture():
    s = {'record_id': 1, 'f_001_call_id': 'internal', 'f_002_note_id': 'n1', 'f_003_entity_id': 'e1', 'f_005_call_at_at': '2026-11-02T12:00:00+04:00', 'f_006_duration_sec': 20, 'phone': '70000000000', 'direction': 'incoming', 'f_009_transcript_text': None}
    c = {'record_id': 2, 'section_id': 6, 'raw_payload': {'id': 'n1', 'entity_id': 'e1', 'params': {'uniq': 'uuid-a'}}}
    p = {'record_id': 3, 'f_001_unikalnyy_identifikator_zvonka': 'uuid-a', 'f_004_napravlenie_zvonka': 'incoming', 'f_005_nomer_zvonyashchego': '70000000000', 'f_002_data_i_vremya_nachala_zvonka_at': '2026-11-02T08:00:30Z', 'f_010_prodolzhitelnost_razgovora': 23}
    return s,c,p


def test_direct_missing_transcript_and_replay():
    s,c,p=fixture()
    r=match([s],[c],[p]); assert r[0]['status']=='confirmed'
    links,derived={},{}
    for _ in range(2): mock_upsert(r,links,derived,[c],[p])
    assert derived[(27,1)]['f_016_pbx_uuid']=='uuid-a'
    assert derived[(28,1)]['f_041_talk_time']==23
    assert len(links)==1 and set(derived)=={(27,1),(28,1)}
    assert report(r)['confirmed']==1


def test_heuristic_and_collision():
    s,c,p=fixture(); s['f_002_note_id']=None
    r=match([s],[],[p]); assert r[0]['status']=='candidate'
    r=match([s],[],[p,{**p,'record_id':4}]); assert r[0]['status']=='ambiguous'
    assert len(r[0]['evidence']['candidates'])==2
    links,derived={},{}; mock_upsert(r,links,derived); assert not derived


def test_internal_id_not_uuid():
    s,c,p=fixture(); s.update(f_002_note_id=None,f_001_call_id='uuid-a',phone=None)
    assert match([s],[],[p])[0]['status']=='unresolved'


def test_reverse_collision_and_duplicate_uuid():
    s,c,p=fixture()
    assert all(r['status']=='ambiguous' for r in match([s,{**s,'record_id':4}],[c],[p]))
    assert match([s],[c],[p,{**p,'record_id':4}])[0]['status']=='ambiguous'


def test_crm_conflict_and_double_projection():
    s,c,p=fixture()
    assert match([s],[c,{**c,'record_id':4,'section_id':7}],[p])[0]['status']=='confirmed'
    assert match([s],[c,{**c,'record_id':4}],[p])[0]['status']=='ambiguous'
    assert match([s],[{**c,'raw_payload':{**c['raw_payload'],'entity_id':'other'}}],[p])[0]['status']=='ambiguous'


def test_date_only_and_duration_boundary():
    s,c,p=fixture(); s['f_002_note_id']=None
    assert match([{**s,'f_005_call_at_at':'2026-11-02'}],[],[p])[0]['status']=='unresolved'
    assert match([{**s,'f_006_duration_sec':17}],[],[p])[0]['status']=='unresolved'
