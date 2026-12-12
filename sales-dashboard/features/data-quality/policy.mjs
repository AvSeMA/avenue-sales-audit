// Pure, dependency-free policy used by server routes and the screen.
const SOURCES = ['amocrm', 'radist', 'onlinepbx', 'summari', 'other'];
const REASONS = ['missing_required_field','invalid_payload','duplicate_record','mapping_error','invalid_timestamp','missing_identity','validation_error','unclassified'];
const STREAMS = ['contacts','leads','events','leads_notes','contacts_notes','customers_notes','talks','calls','messages','authors','customers','notes','other'];
const RUN_STATES = ['success','failed','in_progress','cancelled','not_started','unknown'];
const FIELD_STATES = ['not_started','in_progress','implemented','partial','blocked','verified','done','planned','not_applicable','unsupported','other'];
const LINK_STATES = ['confirmed','candidate','ambiguous','rejected','unresolved','other'];
const PUBLICATION_STATES = ['ready','published_with_gaps','blocked_missing_history','not_started','failed','in_progress','unknown'];
const CHECKPOINT_VALUES = ['done','completed','success','pending','in_progress','failed','started'];
const oneOf = (v, allowed, fallback = 'unknown') => allowed.includes(v) ? v : fallback;
const count = v => Number.isSafeInteger(v) && v >= 0 ? v : null;
const rate = v => typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1 ? v : null;
const date = v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(v) && Number.isFinite(Date.parse(v)) ? v : null;
const time = v => typeof v === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$/.test(v) && Number.isFinite(Date.parse(v)) ? v : null;
const id = v => typeof v === 'string' && /^[1-9]\d{0,18}$/.test(v) ? v : null;
const list = v => { if (!Array.isArray(v)) throw new Error('invalid quality contract'); return v; };
const source = v => oneOf(v, SOURCES, 'other');
const stream = v => oneOf(v, STREAMS, 'other');
const reason = v => oneOf(v, REASONS, 'unclassified');
const section = v => Number.isInteger(v) && v >= 1 && v <= 36 ? v : null;
const safeTable = (v, n) => typeof v === 'string' && n !== null && v.startsWith('src_' + String(n).padStart(2,'0') + '_') && /^src_\d{2}_[a-z0-9_]{1,56}$/.test(v) ? v : null;
export function authorization(user) {
  if (!user || typeof user.id !== 'string' || user.is_anonymous === true) return 401;
  return user.app_metadata?.data_quality_access === true ? 200 : 403;
}
export function parsePage(params) {
  const read = (key, fallback, min, max) => {
    const values = params.getAll(key);
    if (!values.length) return fallback;
    if (values.length !== 1 || !/^(0|[1-9]\d*)$/.test(values[0])) throw new Error('invalid pagination');
    const v = Number(values[0]);
    if (!Number.isSafeInteger(v) || v < min || v > max) throw new Error('invalid pagination');
    return v;
  };
  return { limit: read('limit', 25, 1, 100), offset: read('offset', 0, 0, 1000000) };
}
export function freshness(lastSuccess, thresholdSeconds, asOf) {
  if (thresholdSeconds === null) return 'manual_only';
  if (!Number.isSafeInteger(thresholdSeconds) || thresholdSeconds <= 0 || !time(asOf)) return 'unknown';
  if (!time(lastSuccess)) return 'stale';
  const elapsed = Date.parse(asOf) - Date.parse(lastSuccess);
  return elapsed < 0 ? 'unknown' : elapsed > thresholdSeconds * 1000 ? 'stale' : 'fresh';
}
export function publicationMessage(p) {
  if (p?.status === 'blocked_missing_history') return 'История переходов этапов не загружена или не подтверждена. Продажи недоступны, а не равны нулю.';
  if (!p || p.published_version === null || p.published_version === 0) return 'Нет подтверждённой публикации. Показатели недоступны.';
  if (p.status === 'published_with_gaps') return 'Публикация с ограничениями покрытия истории.';
  return p.status === 'ready' ? null : 'Публикация недоступна или требует проверки.';
}
export function displayCount(v, kind) {
  if (count(v) === null || kind === 'unknown') return '— (неизвестно)';
  return (kind === 'estimated' ? '≈ ' : '') + v.toLocaleString('ru-RU');
}
export function projectQuarantine(value, page) {
  if (value?.contract_version !== 1 || count(value.total_count) === null) throw new Error('invalid quality contract');
  const rows = list(value.rows).map(r => ({quarantine_id:id(r.quarantine_id),source_name:source(r.source_name),stream_name:stream(r.stream_name),reason:reason(r.reason),error_code:reason(r.error_code),detected_at:time(r.detected_at),resolved_at:time(r.resolved_at)}));
  if (rows.length > page.limit || rows.some(r => !r.quarantine_id || !r.detected_at)) throw new Error('invalid quarantine rows');
  return {contract_version:1, total_count:value.total_count, limit:page.limit, offset:page.offset, rows};
}
export function projectSummary(v) {
  if (v?.contract_version !== 1 || !time(v.as_of)) throw new Error('invalid quality contract');
  const p = v.publication_state;
  const publication_state = p == null ? null : {published_version:count(p.published_version),status:oneOf(p.status,PUBLICATION_STATES),history_start:date(p.history_start),history_end:date(p.history_end),source_event_count:count(p.source_event_count),last_successful_refresh_at:time(p.last_successful_refresh_at)};
  const collectors = list(v.collectors).map(r => {
    const threshold = r.max_age_seconds === null ? null : count(r.max_age_seconds);
    const last = time(r.last_success_at);
    const checkpoint = r.checkpoint == null ? null : {stream_name:stream(r.checkpoint.stream_name),checkpoint_value:oneOf(r.checkpoint.checkpoint_value,CHECKPOINT_VALUES,null),updated_at:time(r.checkpoint.updated_at),value_status:oneOf(r.checkpoint.value_status,['safe','redacted','missing'])};
    return {source_name:source(r.source_name),status:oneOf(r.status,RUN_STATES),started_at:time(r.started_at),finished_at:time(r.finished_at),last_success_at:last,max_age_seconds:threshold,freshness:r.max_age_seconds === null ? 'manual_only' : threshold === null ? 'unknown' : freshness(last,threshold,v.as_of),records_seen:count(r.records_seen),records_saved:count(r.records_saved),skipped:count(r.skipped),quarantined:count(r.quarantined),open_quarantined:count(r.open_quarantined),checkpoint_count:count(r.checkpoint_count),checkpoint};
  });
  if (collectors.length !== 4 || new Set(collectors.map(r=>r.source_name)).size !== 4 || collectors.some(r=>r.source_name === 'other')) throw new Error('invalid collectors');
  const reconciliation = list(v.reconciliation).map(r => {
    const n = section(r.section_id);
    const typed = count(r.typed_count);
    const kind = typed === null ? 'unknown' : oneOf(r.typed_count_kind,['estimated','exact','unknown']);
    return {section_id:n,source_name:source(r.source_name),storage_table:safeTable(r.storage_table,n),raw_count:count(r.raw_count),raw_count_kind:count(r.raw_count) === null ? 'unknown' : 'exact',typed_count:kind === 'unknown' ? null : typed,typed_count_kind:kind,observed_start:time(r.observed_start),observed_end:time(r.observed_end)};
  });
  const field_registry = list(v.field_registry).map(r=>({implementation_status:oneOf(r.implementation_status,FIELD_STATES,'other'),count:count(r.count)}));
  const record_links = {total:count(v.record_links?.total),ambiguity_rate:rate(v.record_links?.ambiguity_rate),counts:list(v.record_links?.counts).map(r=>({link_status:oneOf(r.link_status,LINK_STATES,'other'),count:count(r.count)}))};
  const quarantine_reasons = list(v.quarantine_reasons).map(r=>({reason:reason(r.reason),count:count(r.count)}));
  return {contract_version:1,as_of:time(v.as_of),publication_state,collectors,reconciliation,field_registry,record_links,quarantine_reasons};
}
// Caller supplies the verified session and a server-only RPC adapter, never a request actor ID.
export async function qualityResponse({getUser, load, params}) {
  try {
    const user = await getUser();
    const access = authorization(user);
    if (access !== 200) return {status:access,body:{error:access === 401 ? 'unauthorized' : 'forbidden'}};
    let page = null;
    if (params !== undefined) {
      try { page = parsePage(params); } catch { return {status:400,body:{error:'invalid_pagination'}}; }
    }
    const {data,error} = await load(user.id,page);
    if (error?.code === '42501') return {status:403,body:{error:'forbidden'}};
    if (error) return {status:503,body:{error:'quality_unavailable'}};
    return {status:200,body:page ? projectQuarantine(data,page) : projectSummary(data)};
  } catch { return {status:503,body:{error:'quality_unavailable'}}; }
}
