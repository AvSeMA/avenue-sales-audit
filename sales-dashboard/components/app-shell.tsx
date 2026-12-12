"use client";

import { useEffect, useState } from "react";
import Dashboard from "@/components/dashboard";
import DataQualityScreen from "@/features/data-quality/data-quality-screen";
import { DashboardNavigation, SectionId, SectionScreen } from "@/components/section-screens";

export default function AppShell() {
  const [active, setActive] = useState<SectionId>("sales");
  const [demo, setDemo] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    setDemo(new URLSearchParams(window.location.search).get("demo") === "1");
    setReady(true);
  }, []);

  function toggleDemo() {
    const next = !demo;
    const url = new URL(window.location.href);
    if (next) url.searchParams.set("demo", "1");
    else url.searchParams.delete("demo");
    window.history.replaceState(null, "", url);
    setDemo(next);
  }

  return <div className="app-shell">
    <DashboardNavigation active={active} onSelect={setActive} />
    <main className="app-main">
      <div className={demo ? "flex items-center justify-between gap-3 border-b border-amber-300 bg-amber-50 px-5 py-3 text-amber-950 md:px-8" : "flex items-center justify-end border-b border-slate-200 bg-white px-5 py-2 md:px-8"}>
        {demo && <div><strong className="block text-xs font-bold tracking-wide">ДЕМО-РЕЖИМ · ВЫМЫШЛЕННЫЕ ДАННЫЕ</strong><span className="text-xs">Эти цифры созданы только для презентации и не относятся к реальным продажам.</span></div>}
        <button type="button" onClick={toggleDemo} className={demo ? "shrink-0 rounded-lg border border-amber-400 bg-white px-3 py-2 text-xs font-semibold text-amber-900" : "rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50"}>
          {demo ? "Выйти из демо" : "Включить демо-режим"}
        </button>
      </div>
      {ready ? (active === "sales" ? <Dashboard demo={demo} /> : active === "data-health" ? <DataQualityScreen demo={demo} /> : <SectionScreen id={active} demo={demo} />) : <div className="p-8 text-sm text-slate-500">Загрузка интерфейса…</div>}
    </main>
  </div>;
}
