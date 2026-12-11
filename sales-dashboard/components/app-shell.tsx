"use client";

import { useState } from "react";
import Dashboard from "@/components/dashboard";
import { DashboardNavigation, SectionId, SectionScreen } from "@/components/section-screens";

export default function AppShell() {
  const [active, setActive] = useState<SectionId>("sales");
  return <div className="app-shell">
    <DashboardNavigation active={active} onSelect={setActive} />
    <main className="app-main">
      {active === "sales" ? <Dashboard /> : <SectionScreen id={active} />}
    </main>
  </div>;
}
