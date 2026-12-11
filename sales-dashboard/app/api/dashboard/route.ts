import { NextRequest, NextResponse } from "next/server";
import { getAuthenticatedAnalyticsClient } from "@/lib/supabase-server";


export const dynamic = "force-dynamic";

function samaraToday() {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Samara", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}

function validDate(value: string | null): value is string {
  return !!value && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) && new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) === value;
}

export async function GET(request: NextRequest) {
  const supabase = await getAuthenticatedAnalyticsClient();
  if (!supabase) return NextResponse.json({ error: "unauthorized" }, { status: 401, headers: { "Cache-Control": "private, no-store" } });
  const params = request.nextUrl.searchParams;
  const allowed = new Set(["date_from", "date_to", "event_type", "manager_id", "primary_service_id", "additional_service_id", "service_direction_id", "premises_type_id", "source_id", "sales_direction"]);
  for (const [key, value] of params) {
    if (!allowed.has(key) || params.getAll(key).length !== 1 || value.length > 128 || /[\x00-\x1f\x7f]/.test(value)) {
      return NextResponse.json({ error: "invalid filters" }, { status: 400, headers: { "Cache-Control": "private, no-store" } });
    }
  }
  if (params.has("event_type") && !["created","booked","completed","won","lost","cancelled"].includes(params.get("event_type")!)) {
    return NextResponse.json({ error: "invalid event type" }, { status: 400 });
  }
  const today = samaraToday();
  const fallbackFrom = new Date(`${today}T00:00:00Z`);
  fallbackFrom.setUTCDate(fallbackFrom.getUTCDate() - 29);
  const dateFrom = params.get("date_from") || fallbackFrom.toISOString().slice(0, 10);
  const dateTo = params.get("date_to") || today;
  if (!validDate(dateFrom) || !validDate(dateTo) || dateFrom > dateTo) {
    return NextResponse.json({ error: "Некорректный период" }, { status: 400 });
  }
  const filters: Record<string, string> = { date_from: dateFrom, date_to: dateTo, event_type: "won" };
  for (const key of ["event_type", "manager_id", "primary_service_id", "additional_service_id", "service_direction_id", "premises_type_id", "source_id", "sales_direction"]) {
    const value = params.get(key);
    if (value) filters[key] = value;
  }
  const { data, error } = await supabase.rpc("get_sales_dashboard_scoped_v1", { p_filters: filters });
  if (error) {
    const status = error.code === "42501" ? 403 : ["22023", "22007", "22008"].includes(error.code) ? 400 : 503;
    return NextResponse.json({ error: status === 403 ? "forbidden" : status === 400 ? "invalid filters" : "analytics unavailable" },
      { status, headers: { "Cache-Control": "private, no-store" } });
  }
  return NextResponse.json(data, { headers: { "Cache-Control": "private, no-store" } });
}
