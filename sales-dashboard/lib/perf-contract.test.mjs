import test from 'node:test';
import assert from 'node:assert/strict';
import {canonicalFilters,cacheIdentity,createLatestRequest,viewState} from './perf-contract.mjs';
test('all dimensions, alias, cache isolation',()=>{
 const filters=canonicalFilters(new URLSearchParams('date_from=2026-01-01&date_to=2026-01-31&manager_id=m&primary_service_id=p&addon_service_id=a&service_direction_id=d&premises_type_id=t&source_id=s&sales_direction=inbound'));
 assert.equal(Object.keys(filters).length,10);assert.equal(filters.additional_service_id,'a');
 assert.throws(()=>canonicalFilters(new URLSearchParams('additional_service_id=a&addon_service_id=b')));
 const context={userId:'synthetic-a',accessScope:'sales',version:'1',filters};
 for(const change of [{userId:'synthetic-b'},{accessScope:'limited'},{version:'2'}])assert.notEqual(cacheIdentity(context),cacheIdentity({...context,...change}));
 assert.throws(()=>cacheIdentity({...context,userId:''}));
});
test('deduplicate and reject stale responses even if fetch ignores abort',async()=>{
 const q=createLatestRequest();let release;const a=q.run('a',()=>new Promise(r=>release=r));await Promise.resolve();
 assert.equal(q.run('a',()=>{throw Error('duplicate')}),a);
 const rejected=assert.rejects(a,{name:'AbortError'});assert.equal(await q.run('b',async()=>42),42);release(1);await rejected;
});
test('unavailable is not empty',()=>{
 const data={status:'ready',metrics_available:true,metrics:{deals_count:0}};
 assert.equal(viewState({loading:true,data}),'loading');assert.equal(viewState({error:'network',data}),'error');
 assert.equal(viewState({data:{...data,status:'blocked_missing_history'}}),'unavailable');assert.equal(viewState({data}),'empty');
 assert.equal(viewState({data:{...data,metrics:{deals_count:1}}}),'ready');
});
