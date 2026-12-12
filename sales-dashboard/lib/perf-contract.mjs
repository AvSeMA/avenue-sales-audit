export function canonicalFilters(input){
 const names=['date_from','date_to','event_type','manager_id','primary_service_id','additional_service_id','service_direction_id','premises_type_id','source_id','sales_direction'];
 const out={};for(const k of names){const v=input.get(k);if(v!==null&&v!=='')out[k]=v;}
 const alias=input.get('addon_service_id');if(alias){if(out.additional_service_id&&out.additional_service_id!==alias)throw Error('conflicting addon filter');out.additional_service_id=alias;}
 out.event_type??='won';return Object.fromEntries(Object.entries(out).sort(([a],[b])=>a<b?-1:a>b?1:0));
}
export function cacheIdentity({userId,accessScope,version,filters}){
 if(!userId||!accessScope||!/^[1-9]\d*$/.test(String(version))||!filters.date_from||!filters.date_to)throw Error('incomplete authorized cache identity');
 return JSON.stringify([userId,accessScope,String(version),Object.entries(filters).sort(([a],[b])=>a<b?-1:a>b?1:0)]);
}
export function createLatestRequest(){let active=null;return {
 run(key,work){if(active?.key===key)return active.promise;active?.controller.abort();const controller=new AbortController();const entry={key,controller,promise:null};active=entry;
 entry.promise=Promise.resolve().then(()=>work(controller.signal)).then(value=>{if(active!==entry||controller.signal.aborted)throw new DOMException('superseded','AbortError');return value;}).finally(()=>{if(active===entry)active=null;});return entry.promise;},
 cancel(){active?.controller.abort();active=null;}
};}
export function viewState({loading,error,data}){if(loading)return 'loading';if(error)return 'error';if(!data?.metrics_available||!data.metrics||!['ready','published_with_gaps'].includes(data.status))return 'unavailable';return data.metrics.deals_count===0?'empty':'ready';}
