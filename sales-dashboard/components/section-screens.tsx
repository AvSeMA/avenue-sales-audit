"use client";

import { useState } from "react";

export type SectionId =
  | "sales" | "inbound" | "outbound" | "deal-movement" | "call-audit" | "dialog-audit"
  | "clients" | "repeat-clients" | "tasks" | "crm-quality" | "managers"
  | "services" | "missed-calls" | "data-health";

type Section = { id: SectionId; title: string; subtitle: string; sources: string[]; draft?: boolean };
type Group = { title: string; items: Section[] };

export const SECTION_GROUPS: Group[] = [
  { title: "Аналитика", items: [
    { id: "sales", title: "Продажи", subtitle: "Финансовые результаты и услуги", sources: ["amoCRM" ] },
    { id: "inbound", title: "Входящая воронка", subtitle: "Обращения от первого контакта до успеха", sources: ["amoCRM", "Radist", "OnlinePBX"] },
    { id: "outbound", title: "Исходящая работа", subtitle: "Звонки и возвращение клиентов", sources: ["amoCRM", "OnlinePBX", "Summari"], draft: true },
    { id: "managers", title: "Менеджеры", subtitle: "Результаты и рабочая нагрузка", sources: ["amoCRM", "Radist", "OnlinePBX"], draft: true },
    { id: "clients", title: "Клиентская база", subtitle: "Новые и активные клиенты", sources: ["amoCRM"], draft: true },
    { id: "repeat-clients", title: "Повторные клиенты", subtitle: "Повторные заказы и возврат клиентов", sources: ["amoCRM"], draft: true },
    { id: "services", title: "Услуги", subtitle: "Структура услуг и дополнительные продажи", sources: ["amoCRM"], draft: true },
  ]},
  { title: "Контроль коммуникаций", items: [
    { id: "missed-calls", title: "Пропущенные обращения", subtitle: "Перезвон и соблюдение SLA", sources: ["OnlinePBX", "Radist", "amoCRM"], draft: true },
    { id: "call-audit", title: "Аудит звонков", subtitle: "Классификация и качество разговоров", sources: ["Summari", "OnlinePBX"], draft: true },
    { id: "dialog-audit", title: "Аудит переписок", subtitle: "Диалоги, цели и результаты", sources: ["Radist", "amoCRM"], draft: true },
  ]},
  { title: "Рабочий процесс", items: [
    { id: "deal-movement", title: "Движение сделок", subtitle: "Этапы, сроки и следующие действия", sources: ["amoCRM"], draft: true },
    { id: "tasks", title: "Задачи", subtitle: "Выполнение, переносы и просрочки", sources: ["amoCRM"], draft: true },
    { id: "crm-quality", title: "Качество CRM", subtitle: "Полнота карточек и связей", sources: ["amoCRM", "Radist", "Summari"], draft: true },
  ]},
  { title: "Данные", items: [
    { id: "data-health", title: "Источники данных", subtitle: "Покрытие и актуальность загрузок", sources: ["amoCRM", "Radist", "Summari", "OnlinePBX"], draft: true },
  ]},
];

export function sectionById(id: SectionId): Section {
  return SECTION_GROUPS.flatMap((group) => group.items).find((section) => section.id === id)
    ?? SECTION_GROUPS[0].items[0];
}

export function DashboardNavigation({ active, onSelect }: { active: SectionId; onSelect: (id: SectionId) => void }) {
  return <aside className="dashboard-nav">
    <div className="nav-brand"><span className="brand-mark">A</span><div><strong>AVENUE</strong><small>SALES AUDIT</small></div></div>
    <div className="nav-groups">{SECTION_GROUPS.map((group) => <section key={group.title}>
      <h2>{group.title}</h2>
      {group.items.map((item, index) => <button key={`${item.id}-${index}`} className={`nav-link ${active === item.id ? "active" : ""}`} onClick={() => onSelect(item.id)}>
        <span className="nav-dot" />{item.title}{item.draft && <span className="nav-draft" aria-label="Черновой раздел">Макет</span>}
      </button>)}
    </section>)}</div>
    <div className="nav-footer"><span className="online-dot" />Europe/Samara</div>
  </aside>;
}

export function SectionScreen({ id, demo = false }: { id: Exclude<SectionId, "sales">; demo?: boolean }) {
  const section = sectionById(id);
  const [mode, setMode] = useState<"cohort" | "activity">("cohort");
  const approvedInbound = id === "inbound";
  const stages = ["Обращение", "Целевая сделка", "КП", "Запись", "Уборка состоялась", "Успешно реализовано"];

  return <div className="screen-content">
    <header className="screen-header">
      <div><p className="eyebrow">AVENUE SALES AUDIT</p><h1>{section.title}</h1><p className="muted">{section.subtitle}</p></div>
      <div className="source-pills">{section.sources.map((source) => <span key={source}>{source}</span>)}</div>
    </header>

    <div className={`notice ${approvedInbound ? "notice-blue" : "notice-amber"}`}>
      <span className="notice-icon">i</span>
      <div><strong>{demo ? "Демонстрационные данные" : approvedInbound ? "Матрица раздела согласована" : "Предварительный макет раздела"}</strong>
        <p>{demo
          ? "Синтетический пример для презентации. Цифры не получены из amoCRM и не используются в аналитике."
          : approvedInbound
            ? "Сейчас подготовлена только визуальная структура. Источники и расчёты подключаются отдельным этапом."
            : "Состав показателей и правила будут уточнены в отдельной матрице. Числовые данные не подставляются."}</p>
      </div>
    </div>

    <div className="filter-bar card">
      <label>Период<input type="text" value={demo ? "Последние 30 дней · демо" : "Выберите период"} readOnly /></label>
      <label>Менеджер<input type="text" value={demo ? "Все сотрудники · демо" : "Все сотрудники"} readOnly /></label>
      {approvedInbound && <div className="mode-switch" aria-label="Режим отчёта">
        <button className={mode === "cohort" ? "selected" : ""} onClick={() => setMode("cohort")}>Когорта</button>
        <button className={mode === "activity" ? "selected" : ""} onClick={() => setMode("activity")}>Активность</button>
      </div>}
    </div>

    {approvedInbound ? demo ? <DemoInbound mode={mode} stages={stages} /> : <>
      <div className="section-title-row"><div><h2>Путь обращения</h2><p>{mode === "cohort" ? "Группировка по дате первого обращения" : "Группировка по дате каждого достижения этапа"}</p></div><span className="mode-chip">{mode === "cohort" ? "КОГОРТНЫЙ РЕЖИМ" : "РЕЖИМ АКТИВНОСТИ"}</span></div>
      <section className="funnel-grid">{stages.map((stage, index) => <article className="funnel-stage card" key={stage}>
        <span className="stage-index">0{index + 1}</span><div className="skeleton-value" /><h3>{stage}</h3>
        <div className="skeleton-line" /><div className="skeleton-line short" />
        {index < stages.length - 1 && <span className="funnel-arrow" aria-hidden="true">›</span>}
      </article>)}</section>
      <section className="screen-grid two-cols">
        <Panel title="Ключевые конверсии" subtitle="Целевые → успешные и переходы между этапами" kind="bars" />
        <Panel title="Динамика обращений" subtitle="Когорта и активность отображаются раздельно" kind="chart" />
        <Panel title="Источники обращений" subtitle="Канал первого контакта и источник привлечения" kind="donut" />
        <Panel title="Скорость реакции и потери" subtitle="SLA, отсутствие ответа и точки потери" kind="split" />
      </section>
    </> : <>
      <section className="kpi-placeholder-grid">{["Главный показатель", "Количество событий", "Доля / конверсия", "Изменение за период"].map((label) => <article className="card kpi-placeholder" key={label}><p>{label}</p><div className="skeleton-value" /><span>Показатель подключится после согласования матрицы</span></article>)}</section>
      <section className="screen-grid two-cols">
        <Panel title="Динамика за период" subtitle="Место под график после определения показателей" kind="chart" />
        <Panel title="Распределение" subtitle="Разбивка будет зависеть от согласованной методики" kind="bars" />
        <Panel title="Сравнение по менеджерам" subtitle="Предварительная область экрана" kind="table" />
        <Panel title="Детализация" subtitle="Список связанных обращений, звонков или сделок" kind="list" />
      </section>
    </>}
  </div>;
}

function DemoInbound({ mode, stages }: { mode: "cohort" | "activity"; stages: string[] }) {
  const counts = mode === "cohort" ? [1284, 742, 516, 328, 301, 276] : [1610, 922, 642, 407, 372, 341];
  const conversions = counts.map((count, index) => index ? count / counts[index - 1] * 100 : 100);
  const mainConversion = counts[1] > 0 ? counts[5] / counts[1] * 100 : null;
  const conversionRows = [
    ["Обращение → целевая сделка", 57.8, "bg-sky-500"],
    ["Целевая сделка → КП", 69.5, "bg-cyan-500"],
    ["КП → запись", 63.6, "bg-indigo-500"],
    ["Запись → состоялась", 91.8, "bg-violet-500"],
    ["Состоялась → успех", 91.7, "bg-emerald-500"]
  ] as const;
  const weekly = mode === "cohort" ? [38, 48, 55, 62, 57, 72] : [44, 53, 61, 70, 65, 81];
  const sources = [
    ["Телефон", "482", "37,5%", "#1687d9"],
    ["Сайт", "321", "25,0%", "#22b8cf"],
    ["Авито", "276", "21,5%", "#7c5ce7"],
    ["Мессенджеры и соцсети", "205", "16,0%", "#34b27b"]
  ];
  return <>
    <div className="section-title-row"><div><h2>Путь обращения</h2><p>{mode === "cohort" ? "По дате первого обращения · пример за последние 30 дней" : "По дате каждого достижения этапа · пример за последние 30 дней"}</p></div><span className="mode-chip">{mode === "cohort" ? "КОГОРТНЫЙ РЕЖИМ" : "РЕЖИМ АКТИВНОСТИ"}</span></div>
    <article className="card mb-4 flex flex-wrap items-center justify-between gap-4 border-sky-200 bg-gradient-to-r from-sky-50 to-white p-5 md:px-7">
      <div>
        <p className="text-xs font-semibold tracking-[0.16em] text-sky-700">ОСНОВНАЯ КОНВЕРСИЯ</p>
        <h3 className="mt-1 text-base font-semibold text-slate-900">Целевая сделка → успешно реализовано</h3>
        <p className="mt-1 text-sm text-slate-600">{counts[5].toLocaleString("ru-RU")} из {counts[1].toLocaleString("ru-RU")} целевых сделок · от первого обращения до успеха</p>
      </div>
      <strong className="text-4xl font-semibold tracking-tight text-sky-800">{mainConversion === null ? "—" : mainConversion.toLocaleString("ru-RU", { maximumFractionDigits: 1 }) + "%"}</strong>
    </article>
    <section className="funnel-grid">{stages.map((stage, index) => <article className="funnel-stage card" key={stage}>
      <span className="stage-index">0{index + 1} · {index ? conversions[index].toLocaleString("ru-RU", { maximumFractionDigits: 1 }) + "% от предыдущего" : "100%"}</span>
      <strong className="mt-4 block text-2xl font-semibold tracking-tight text-slate-900">{counts[index].toLocaleString("ru-RU")}</strong>
      <h3>{stage}</h3>
      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100"><div className="h-full rounded-full bg-sky-500" style={{ width: (index ? conversions[index] : 100) + "%" }} /></div>
      {index < stages.length - 1 && <span className="funnel-arrow" aria-hidden="true">›</span>}
    </article>)}</section>

    <section className="screen-grid two-cols">
      <article className="card panel-card"><div><h2>Конверсия между этапами</h2><p>Доля переходов от предыдущего этапа</p></div>
        <div className="mt-6 space-y-4">{conversionRows.map(([label, value, color]) => <div key={label}>
          <div className="mb-1.5 flex justify-between gap-3 text-xs"><span className="text-slate-600">{label}</span><strong>{value.toLocaleString("ru-RU")}%</strong></div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full rounded-full ${color}`} style={{ width: value + "%" }} /></div>
        </div>)}</div><span className="placeholder-caption">Вымышленный пример</span>
      </article>
      <article className="card panel-card"><div><h2>Динамика обращений</h2><p>По неделям · {mode === "cohort" ? "по первому обращению" : "по дате события"}</p></div>
        <div className="mt-6 flex h-36 items-end gap-3 border-b border-slate-200 px-2">{weekly.map((height, index) => <div className="flex h-full flex-1 flex-col justify-end" key={index}><span className="mb-1 text-center text-[10px] text-slate-500">{height * 18}</span><div className="rounded-t-md bg-gradient-to-t from-sky-600 to-cyan-400" style={{ height: height + "%" }} /></div>)}</div>
        <div className="mt-2 flex justify-between text-[10px] text-slate-400"><span>Нед. 1</span><span>Нед. 2</span><span>Нед. 3</span><span>Нед. 4</span><span>Нед. 5</span><span>Нед. 6</span></div>
      </article>
      <article className="card panel-card"><div><h2>Источники обращений</h2><p>Доля от всех обращений в демо-выборке</p></div>
        <div className="mt-5 flex flex-wrap items-center justify-center gap-8">
          <div className="grid h-36 w-36 place-items-center rounded-full" style={{ background: "conic-gradient(#1687d9 0 37.5%, #22b8cf 37.5% 62.5%, #7c5ce7 62.5% 84%, #34b27b 84% 100%)" }}><div className="grid h-24 w-24 place-items-center rounded-full bg-white text-center"><div><strong className="block text-lg">1 284</strong><span className="text-[10px] text-slate-500">обращения</span></div></div></div>
          <div className="space-y-3">{sources.map(([name, count, share, color]) => <div className="flex items-center gap-2 text-xs" key={name}><span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: color }} /><span className="min-w-32 text-slate-600">{name}</span><strong>{share}</strong><span className="text-slate-400">{count}</span></div>)}</div>
        </div>
      </article>
      <article className="card panel-card"><div><h2>Скорость реакции и потери</h2><p>SLA первого ответа и завершённые без продажи обращения</p></div>
        <div className="mt-5 grid grid-cols-2 gap-3">
          <DemoStat label="Медиана первого ответа" value="4 мин 12 сек" accent="sky" />
          <DemoStat label="Ответили до 5 минут" value="82,4%" accent="emerald" />
          <DemoStat label="Пропущенные обращения" value="173" accent="amber" />
          <DemoStat label="Не перешли в целевую сделку" value="542" accent="rose" />
        </div>
        <div className="mt-4 rounded-lg bg-slate-50 p-3 text-xs text-slate-600">Основной источник обращений — телефон; максимальная потеря — до создания целевой сделки.</div>
      </article>
    </section>
  </>;
}

function DemoStat({ label, value, accent }: { label: string; value: string; accent: string }) {
  const colors: Record<string, string> = { sky: "border-sky-200 bg-sky-50 text-sky-800", emerald: "border-emerald-200 bg-emerald-50 text-emerald-800", amber: "border-amber-200 bg-amber-50 text-amber-800", rose: "border-rose-200 bg-rose-50 text-rose-800" };
  return <div className={`rounded-lg border p-3 ${colors[accent] || colors.sky}`}><span className="block text-[10px]">{label}</span><strong className="mt-1 block text-lg">{value}</strong></div>;
}
function Panel({ title, subtitle, kind }: { title: string; subtitle: string; kind: string }) {
  return <article className="card panel-card"><div><h2>{title}</h2><p>{subtitle}</p></div><div className={`visual-placeholder ${kind}`} aria-hidden="true">
    {kind === "table" ? <><div className="placeholder-row header" /><div className="placeholder-row" /><div className="placeholder-row" /><div className="placeholder-row" /></>
      : kind === "list" ? <><div className="placeholder-row" /><div className="placeholder-row" /><div className="placeholder-row" /></>
      : kind === "donut" ? <div className="donut-outline" />
      : <><div /><div /><div /><div /><div /><div /></>}
  </div><span className="placeholder-caption">Здесь пока нет расчётных данных</span></article>;
}
