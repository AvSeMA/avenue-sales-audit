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

export function SectionScreen({ id }: { id: Exclude<SectionId, "sales"> }) {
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
      <div><strong>{approvedInbound ? "Матрица раздела согласована" : "Предварительный макет раздела"}</strong>
        <p>{approvedInbound
          ? "Сейчас подготовлена только визуальная структура. Источники и расчёты подключаются отдельным этапом."
          : "Состав показателей и правила будут уточнены в отдельной матрице. Числовые данные не подставляются."}</p>
      </div>
    </div>

    <div className="filter-bar card">
      <label>Период<input type="text" value="Выберите период" readOnly /></label>
      <label>Менеджер<input type="text" value="Все сотрудники" readOnly /></label>
      {approvedInbound && <div className="mode-switch" aria-label="Режим отчёта">
        <button className={mode === "cohort" ? "selected" : ""} onClick={() => setMode("cohort")}>Когорта</button>
        <button className={mode === "activity" ? "selected" : ""} onClick={() => setMode("activity")}>Активность</button>
      </div>}
    </div>

    {approvedInbound ? <>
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

function Panel({ title, subtitle, kind }: { title: string; subtitle: string; kind: string }) {
  return <article className="card panel-card"><div><h2>{title}</h2><p>{subtitle}</p></div><div className={`visual-placeholder ${kind}`} aria-hidden="true">
    {kind === "table" ? <><div className="placeholder-row header" /><div className="placeholder-row" /><div className="placeholder-row" /><div className="placeholder-row" /></>
      : kind === "list" ? <><div className="placeholder-row" /><div className="placeholder-row" /><div className="placeholder-row" /></>
      : kind === "donut" ? <div className="donut-outline" />
      : <><div /><div /><div /><div /><div /><div /></>}
  </div><span className="placeholder-caption">Здесь пока нет расчётных данных</span></article>;
}
