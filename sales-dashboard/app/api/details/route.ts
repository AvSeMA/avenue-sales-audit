import { NextRequest, NextResponse } from "next/server";
import { getAnalyticsClient, getAuthenticatedUser } from "@/lib/supabase-server";

import { salesScope } from "@/lib/sales-access.mjs";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  const user = await getAuthenticatedUser();
  if (!user) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const params = request.nextUrl.searchParams;
  const allowed = new Set(["date_from", "date_to", "event_type", "manager_id", "primary_service_id", "additional_service_id", "service_direction_id", "premises_type_id", "source_id", "sales_direction", "limit", "offset"]);
  for (const [key, value] of params) {
    if (!allowed.has(key) || params.getAll(key).length !== 1 || value.length > 128 || /[\x00-\x1f\x7f]/.test(value)) {
      return NextResponse.json({ error: "invalid filters" }, { status: 400, headers: { "Cache-Control": "private, no-store" } });
    }
  }
  if (params.has("event_type") && !["created","booked","completed","won","lost","cancelled"].includes(params.get("event_type")!)) {
    return NextResponse.json({ error: "invalid event type" }, { status: 400 });
  }
  const dateFrom = params.get("date_from");
  const dateTo = params.get("date_to");
  if (!dateFrom || !dateTo || !/^\d{4}-\d{2}-\d{2}$/.test(dateFrom) || !/^\d{4}-\d{2}-\d{2}$/.test(dateTo) || dateFrom > dateTo || ![dateFrom, dateTo].every(value => !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) && new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) === value)) {
    return NextResponse.json({ error: "Некорректный период" }, { status: 400 });
  }
  const filters: Record<string, string> = { date_from: dateFrom, date_to: dateTo, event_type: params.get("event_type") || "won" };
  for (const key of ["manager_id", "primary_service_id", "additional_service_id", "service_direction_id", "premises_type_id", "source_id", "sales_direction"]) {
    const value = params.get(key);
    if (value) filters[key] = value;
  }
  const rawLimit = Number(params.get("limit") || 50);
  const rawOffset = Number(params.get("offset") || 0);
  const scope = salesScope(user, filters.manager_id);
  if (!scope) return NextResponse.json({ error: "forbidden" }, { status: 403, headers: { "Cache-Control": "private, no-store" } });
  if (scope.managerId) filters.manager_id = scope.managerId;
  if (!Number.isSafeInteger(rawLimit) || rawLimit < 1 || rawLimit > 100 || !Number.isSafeInteger(rawOffset) || rawOffset < 0 || rawOffset > 2147483647) return NextResponse.json({ error: "invalid pagination" }, { status: 400 });
  const supabase = getAnalyticsClient();
  const { data, error } = await supabase.rpc("get_sales_deals_v1", {
    p_filters: filters,
    p_limit: Number.isInteger(rawLimit) ? Math.min(100, Math.max(1, rawLimit)) : 50,
    p_offset: Number.isInteger(rawOffset) ? Math.max(0, rawOffset) : 0,
  });
  if (error) return NextResponse.json({ error: "Не удалось получить сделки" }, { status: 503, headers: { "Cache-Control": "private, no-store" } });
  return NextResponse.json({ rows: data || [], total_count: data?.[0]?.total_count || 0 }, { headers: { "Cache-Control": "private, no-store" } });
}
