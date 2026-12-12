"use client";
import { useEffect, useState } from "react";
import { displayCount, publicationMessage, projectSummary, projectQuarantine } from "./policy.mjs";

type Summary = ReturnType<typeof projectSummary>;
type Quarantine = ReturnType<typeof projectQuarantine>;
const names: Record<string,string> = {amocrm:"amoCRM",radist:"Radist",onlinepbx:"OnlinePBX",summari:"Summari",other:"Прочие / совместные"};
const statusLabels: Record<string,string> = {fresh:"Актуален",stale:"Устарел",manual_only:"Ручной запуск",unknown:"Неизвестно",success:"Успешно",failed:"Ошибка",in_progress:"В работе",cancelled:"Отменён",not_started:"Не запускался"};
const label = (v: string) => statusLabels[v] || v;
const num = (v: unknown) => displayCount(v, "exact");
const datetime = (v: unknown) => typeof v === "string" ? new Date(v).toLocaleString("ru-RU",{timeZone:"Europe/Samara"}) : "—";
const errorText = (status: number) => status === 401 ? "Войдите в систему для просмотра качества данных." : status === 403 ? "У вас нет разрешения на центр качества данных." : "Данные качества сейчас недоступны. Повторите запрос.";
const pageSize = 25;

export default function DataQualityScreen({demo}: {demo:boolean}) {
  const [summary,setSummary] = useState<Summary|null>(null);
  const [quarantine,setQuarantine] = useState<Quarantine|null>(null);
  const [summaryError,setSummaryError] = useState("");
  const [quarantineError,setQuarantineError] = useState("");
  const [offset,setOffset] = useState(0);
  const [revision,setRevision] = useState(0);
  useEffect(()=>{
    setSummary(null);setSummaryError("");
    if(demo) return;
    const c=new AbortController();
    (async()=>{try {
      const r=await fetch("/api/data-quality",{cache:"no-store",signal:c.signal});
      if(!r.ok) throw new Error(errorText(r.status));
      const data=await r.json();if(!c.signal.aborted)setSummary(data);
    } catch(e) {if(!c.signal.aborted)setSummaryError(e instanceof Error ? e.message : errorText(503));}})();
    return ()=>c.abort();
  },[demo,revision]);
  useEffect(()=>{
    setQuarantine(null);setQuarantineError("");
    if(demo) return;
    const c=new AbortController();
    (async()=>{try {
      const r=await fetch("/api/data-quality/quarantine?limit="+pageSize+"&offset="+offset,{cache:"no-store",signal:c.signal});
      if(!r.ok) throw new Error(errorText(r.status));
      const data=await r.json();if(!c.signal.aborted)setQuarantine(data);
    } catch(e) {if(!c.signal.aborted)setQuarantineError(e instanceof Error ? e.message : errorText(503));}})();
    return ()=>c.abort();
  },[demo,offset,revision]);
  const p=summary?.publication_state;
  const banner=summary ? publicationMessage(p) : null;
  return <div className="screen-content space-y-5">
    <header className="screen-header">
      <div><p className="eyebrow">AVENUE SALES AUDIT</p><h1>Центр качества данных</h1><p className="muted">Публикации, загрузки, сверка, связи и карантин · Europe/Samara</p></div>
      {!demo && <button className="control" onClick={()=>{setOffset(0);setRevision(v=>v+1);}}>Обновить</button>}
    </header>
    {demo ? <div className="notice notice-amber">В DEMO центр качества не подключается к источникам и не показывает production-данные.</div> : <>
      {summaryError && <p role="alert" className="notice notice-amber">{summaryError}</p>}
      {!summary && !summaryError && <p role="status">Загрузка снимка качества…</p>}
      {summary && <>
        <p className="muted text-xs">Снимок: {datetime(summary.as_of)}</p>
        <section className="card p-5 space-y-3">
          <h2 className="font-semibold">Публикация витрины</h2>
          {banner && <div role="alert" className="notice notice-amber"><strong>{p?.status === "blocked_missing_history" ? "blocked_missing_history" : "Публикация требует внимания"}</strong><p>{banner}</p></div>}
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div>Статус: <strong>{p?.status ?? "—"}</strong></div><div>Версия: <strong>{num(p?.published_version)}</strong></div>
            <div>События источника: <strong>{num(p?.source_event_count)}</strong></div>
            <div>История с: {p?.history_start ?? "—"}</div><div>История до: {p?.history_end ?? "—"}</div>
            <div>Последний успешный refresh: {datetime(p?.last_successful_refresh_at)}</div>
          </div>
        </section>
        <section className="card p-5 space-y-3 overflow-x-auto">
          <h2 className="font-semibold">Здоровье источников</h2>
          <p className="muted text-xs">Ручные workflow не имеют SLA свежести; failed и in_progress не считаются успешной загрузкой. Непрозрачные checkpoint скрываются.</p>
          <table className="w-full text-sm text-left"><thead><tr>{["Источник","Последний запуск","Статус","Свежесть","Успешный запуск","Seen","Saved","Skipped","Карантин / открытые","Checkpoint"].map(s=><th className="p-2" key={s}>{s}</th>)}</tr></thead>
          <tbody>{summary.collectors.map(r=><tr key={r.source_name} className="border-t border-slate-200 align-top">
            <td className="p-2">{names[r.source_name]}</td><td className="p-2">{datetime(r.started_at)}<br/>{datetime(r.finished_at)}</td>
            <td className={r.status==="failed"?"p-2 font-semibold text-red-700":"p-2"}>{label(r.status)} ({r.status})</td>
            <td className={r.freshness==="stale"?"p-2 font-semibold text-red-700":"p-2"}>{label(r.freshness)} ({r.freshness}){r.max_age_seconds ? <small> · {r.max_age_seconds} с</small>:null}</td>
            <td className="p-2">{datetime(r.last_success_at)}</td><td className="p-2">{num(r.records_seen)}</td><td className="p-2">{num(r.records_saved)}</td><td className="p-2">{num(r.skipped)}</td>
            <td className="p-2">{num(r.quarantined)} / {num(r.open_quarantined)}</td>
            <td className="p-2">{r.checkpoint ? <>{r.checkpoint.stream_name} · {datetime(r.checkpoint.updated_at)}<br/>{r.checkpoint.checkpoint_value ?? (r.checkpoint.value_status==="redacted"?"Скрыт (непрозрачный курсор)":"—")}</> : "—"}<br/>Всего: {num(r.checkpoint_count)}</td>
          </tr>)}</tbody></table>
        </section>
        <section className="card p-5 space-y-3 overflow-x-auto">
          <h2 className="font-semibold">Сверка raw / typed и наблюдаемое покрытие</h2>
          <p className="muted text-xs">Raw — точный COUNT всех записей секции, typed — оценка статистики PostgreSQL или неизвестно. Наблюдаемые даты не доказывают полноту истории.</p>
          <table className="w-full text-sm text-left"><thead><tr>{["Секция","Семейство","Raw (exact)","Typed","Тип счётчика","Наблюдаемый период"].map(s=><th className="p-2" key={s}>{s}</th>)}</tr></thead>
          <tbody>{summary.reconciliation.map((r,i)=><tr className="border-t border-slate-200" key={i}><td className="p-2 break-all">{r.section_id ?? "—"} · {r.storage_table ?? "—"}</td><td className="p-2">{names[r.source_name]}</td><td className="p-2">{displayCount(r.raw_count,r.raw_count_kind)}</td><td className="p-2">{displayCount(r.typed_count,r.typed_count_kind)}</td><td className="p-2">{r.typed_count_kind}</td><td className="p-2">{datetime(r.observed_start)} — {datetime(r.observed_end)}</td></tr>)}</tbody></table>
        </section>
        <section className="screen-grid two-cols">
          <article className="card p-5"><h2 className="font-semibold">Реестр полей</h2><dl className="mt-3 space-y-1">{summary.field_registry.map(r=><div key={r.implementation_status} className="flex justify-between"><dt>{r.implementation_status}</dt><dd>{num(r.count)}</dd></div>)}</dl></article>
          <article className="card p-5"><h2 className="font-semibold">Качество связей</h2><p>Всего: {num(summary.record_links.total)} · Неоднозначность: {summary.record_links.ambiguity_rate === null ? "— (неизвестно)" : (summary.record_links.ambiguity_rate*100).toLocaleString("ru-RU",{maximumFractionDigits:2})+"%"}</p><dl className="mt-3 space-y-1">{summary.record_links.counts.map(r=><div key={r.link_status} className="flex justify-between"><dt>{r.link_status}</dt><dd>{num(r.count)}</dd></div>)}</dl></article>
        </section>
        <section className="card p-5"><h2 className="font-semibold">Причины карантина</h2><dl className="mt-3 space-y-1">{summary.quarantine_reasons.map(r=><div className="flex justify-between" key={r.reason}><dt>{r.reason}</dt><dd>{num(r.count)}</dd></div>)}</dl>{summary.quarantine_reasons.length===0 && <p>Нет зарегистрированных записей карантина на момент снимка.</p>}</section>
      </>}
      <section className="card p-5 space-y-3 overflow-x-auto">
        <h2 className="font-semibold">Карантин: безопасные коды ошибок</h2>
        <p className="muted text-xs">Без исходного payload, внешних идентификаторов и свободного текста ошибок. Список обновляется независимо от снимка.</p>
        {quarantineError && <p role="alert">{quarantineError}</p>}
        {!quarantine && !quarantineError && <p role="status">Загрузка карантина…</p>}
        {quarantine && <>
          <p>Всего: {num(quarantine.total_count)}</p>
          <table className="w-full text-sm text-left"><thead><tr>{["ID","Источник","Поток","Причина / код","Обнаружено","Решено"].map(s=><th className="p-2" key={s}>{s}</th>)}</tr></thead>
          <tbody>{quarantine.rows.map(r=><tr className="border-t border-slate-200" key={r.quarantine_id}><td className="p-2">{r.quarantine_id}</td><td className="p-2">{names[r.source_name]}</td><td className="p-2">{r.stream_name}</td><td className="p-2">{r.reason} / {r.error_code}</td><td className="p-2">{datetime(r.detected_at)}</td><td className="p-2">{datetime(r.resolved_at)}</td></tr>)}</tbody></table>
          <div className="flex gap-3 items-center"><button className="control" disabled={offset===0} onClick={()=>setOffset(v=>Math.max(0,v-pageSize))}>Назад</button><span>Страница {Math.floor(offset/pageSize)+1}</span><button className="control" disabled={offset+pageSize>=quarantine.total_count || offset+pageSize>1000000} onClick={()=>setOffset(v=>v+pageSize)}>Вперёд</button></div>
        </>}
      </section>
    </>}
  </div>;
}
