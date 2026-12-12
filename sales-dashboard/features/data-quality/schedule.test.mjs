import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,readdirSync} from 'node:fs';
test('collector workflow schedule drift requires freshness review',()=>{
  const dir=new URL('../../../.github/workflows/',import.meta.url);
  // From sales-dashboard/features/data-quality/ this is repository root.
  const expected=['backfill-amocrm.yml','collect-amocrm.yml','collect-onlinepbx.yml','collect-radist.yml','collect-summari.yml','resume-amocrm.yml'];
  const actual=readdirSync(dir).filter(n=>/^(collect|backfill|resume)-(amocrm|radist|onlinepbx|summari)\.ya?ml$/.test(n)).sort();
  assert.deepEqual(actual,expected);
  for(const name of actual){
    const text=readFileSync(new URL(name,dir),'utf8');
    assert.match(text,/^\s{2}workflow_dispatch\s*:/m,name);
    assert.doesNotMatch(text,/^\s*(?:-\s*)?(?:schedule|cron)\s*:/m,name+' requires updated freshness contract');
  }
});
