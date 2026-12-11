# Avenue Sales Audit dashboard

Next.js App Router application served from the repository's `sales-dashboard/` directory. The published Sales page uses the existing `analytics.get_sales_dashboard_v1` RPC. The navigation also contains a visual-only Incoming Funnel prototype and preliminary visual shells for the remaining work areas. No figures are seeded or fabricated in these shells.

## Sales data readiness

The production project was inspected on 2026-12-11. It contains 15,623 typed amoCRM deals and 25 stage-dictionary rows, but no typed deal-history rows. `analytics.sales_publication_state` reports `blocked_missing_history`, published version `0`, and no coverage dates; the Sales KPI RPC therefore returns unavailable metrics instead of presenting zeros. The read-only Python source adapter and deterministic 37-indicator calculator remain in `math_layer/` and are not replaced by this UI.

The Sales page exposes the nine required filters, first-transition/history limitation, current amoCRM Budget, period comparisons, services, add-on analysis and separate event summaries. Where the database RPC returns no verified data, the page renders an unavailable state. The formulas and data structures are not recalculated in the browser.

## Section states

- **Продажи**: connected to the existing published analytics API; remains unavailable until a complete verified history publication exists.
- **Входящая воронка**: visual prototype follows the approved cohort/activity modes and six stages. It does not call APIs or display calculated figures yet.
- **Other sections**: visual-only drafts. Indicator lists and business rules remain subject to separate matrices.

## Local setup

1. Use Node.js 20.9 or later.
2. Set `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY` in `.env.local`.
3. Keep the service role key server-side. The browser receives neither privileged key.
4. Run `npm ci`, `npm test`, `npm run build`, then `npm run dev`.

The application authenticates through Supabase Auth. Read-only data requests run on Next.js server routes and call the existing analytics RPC. Do not execute collector jobs, write analytics facts, or apply migrations as part of a frontend deployment.

## Vercel

The Vercel project should use the repository `AvSeMA/avenue-sales-audit` with root directory `sales-dashboard`. Configure the three environment variables above as server-side environment variables in Vercel. Production deployment is complete only after the resulting deployment reports Ready and a signed-in session can open the dashboard.
