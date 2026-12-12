"""Validate the live field_registry contract and build confirmed-only row previews."""
from datetime import date
import re
from .radist_crm import timestamp

TABLES = {20: 'src_20_radist_4_dannye_besedy_amocrm', 21: 'src_21_radist_5_dannye_sdelki_amocrm'}


def physical_rows(projections, links, registry):
    confirmed = {(x['from_record_id'], x['to_record_id'], x['relation_type'])
                 for x in links if x['link_status'] == 'confirmed'}
    contract = {}
    for row in registry:
        section, n = int(row['section_id']), int(row['source_field_number'])
        if section not in TABLES:
            continue
        columns = row['physical_columns']
        if (section,n) in contract or row['storage_table'] != TABLES[section] or not isinstance(columns, dict) or not columns:
            raise ValueError('registry drift')
        if not all(re.fullmatch(r'f_' + str(n).zfill(3) + r'_[a-z0-9_]+', c) for c in columns.values()):
            raise ValueError('invalid registry column')
        contract[section,n] = columns
    expected = {(20,n) for n in range(60,73)} | {(21,n) for n in range(73,105)}
    if contract.keys() != expected:
        raise ValueError('incomplete registry contract')
    result = []
    for p in projections:
        section = p['section']; relation = 'radist_crm_talk' if section == 20 else 'radist_crm_deal'
        if (p['message_record_id'], p['target_record_id'], relation) not in confirmed:
            raise ValueError('unconfirmed projection')
        values = {}
        for n, value in p['fields'].items():
            mapping = contract[section,n]
            values.update(dict.fromkeys(mapping.values()))
            if value is None:
                continue
            if isinstance(value, dict):
                if not value.keys() <= mapping.keys():
                    raise ValueError('registry role drift')
                values.update({mapping[k]: v for k,v in value.items()})
            elif 'timestamp' in mapping:
                if timestamp(value):
                    values[mapping['timestamp']] = value
                elif isinstance(value, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
                    values[mapping['date']] = date.fromisoformat(value).isoformat()
                else:
                    raise ValueError('invalid timestamp precision')
            else:
                key = 'value' if 'value' in mapping else 'display_name'
                values[mapping[key]] = value
        result.append({'table': TABLES[section], 'message_record_id': p['message_record_id'],
                       'target_record_id': p['target_record_id'], 'values': values})
    return result
