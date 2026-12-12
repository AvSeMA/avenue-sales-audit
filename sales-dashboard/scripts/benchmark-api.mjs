import {performance} from 'node:perf_hooks';
const base=new URL(process.env.BENCH_BASE_URL||'http://127.0.0.1:3000');
if(!['http:','https:'].includes(base.protocol)||base.username||base.password||base.pathname!=='/'||base.search||base.hash)throw Error('origin only');
if(!['localhost','127.0.0.1','[::1]'].includes(base.hostname)&&process.env.BENCH_APPROVED_STAGING_ORIGIN!==base.origin)throw Error('Only local or explicitly approved staging origin');
const query=process.env.BENCH_QUERY;
if(!query||!process.env.BENCH_COOKIE)throw Error('Set BENCH_QUERY and BENCH_COOKIE for isolated test user');
const n=Number(process.env.BENCH_SAMPLES||30), workers=Number(process.env.BENCH_CONCURRENCY||1);
if(!Number.isInteger(n)||n<1||n>500||!Number.isInteger(workers)||workers<1||workers>10)throw Error('Invalid load');
const quantile=(a,p)=>[...a].sort((x,y)=>x-y)[Math.ceil(a.length*p)-1]??null;
for(const route of ['/api/dashboard','/api/details']){
 const samples=[];let next=0;
 const run=async()=>{while(next<n){next++;const start=performance.now();try{
 const url=new URL(route,base);url.search=new URLSearchParams(query).toString();
 const response=await fetch(url,{headers:{cookie:process.env.BENCH_COOKIE,accept:'application/json'},redirect:'manual',signal:AbortSignal.timeout(15000),cache:'no-store'});
 const body=await response.arrayBuffer();const elapsed=performance.now()-start;
 let state='unknown';try{const p=JSON.parse(new TextDecoder().decode(body));state=p.metrics_available===false||p.status==='unavailable'||p.status==='blocked_missing_history'?'unavailable':p.status==='version_conflict'?'version_conflict':response.ok?'ok':'http_error';}catch{state='invalid_json';}
 const raw=response.headers.get('x-analytics-db-calls');const calls=raw!==null&&/^\d+$/.test(raw)?Number(raw):null;
 samples.push({ms:elapsed,bytes:body.byteLength,calls,http:response.status,state});
 }catch{samples.push({ms:performance.now()-start,bytes:null,calls:null,http:0,state:'network_error'});}}};
 await Promise.all(Array.from({length:workers},run));
 const valid=samples.filter(s=>s.http===200&&s.state==='ok');
 const states=Object.fromEntries([...new Set(samples.map(s=>s.http+':'+s.state))].map(k=>[k,samples.filter(s=>s.http+':'+s.state===k).length]));
 console.log(JSON.stringify({route,n,workers,states,p50_ms:quantile(valid.map(s=>s.ms),.5),p95_ms:quantile(valid.map(s=>s.ms),.95),p95_decoded_bytes:quantile(valid.map(s=>s.bytes),.95),db_calls:valid.length&&valid.every(s=>s.calls!==null)?{min:Math.min(...valid.map(s=>s.calls)),max:Math.max(...valid.map(s=>s.calls))}:null}));
 if(valid.length!==n)process.exitCode=2;
}
