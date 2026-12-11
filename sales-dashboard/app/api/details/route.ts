import { NextRequest, NextResponse } from "next/server";
import { getAnalyticsClient, getAuthenticatedUser } from "@/lib/supabase-server";

export const dynamic = "force-dynamic";

export async function GET(request: NextRequest) {
  if (!await getAuthenticatedUser()) return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  const params = request.nextUrl.searchParams;
  const version = params.get("published_version");
  if (!version || !/^[1-9][0-9]{0,17}$/.test(version)) return NextResponse.json({ error: "publication_version_required" }, { status: 400 });
  const dateFrom = params.get("date_from");
  const dateTo = params.get("date_to");
  if (!dateFrom || !dateTo || !/^\d{4}-\d{2}-\d{2}$/.test(dateFrom) || !/^\d{4}-\d{2}-\d{2}$/.test(dateTo) || dateFrom > dateTo) {
    return NextResponse.json({ error: "Некорректный период" }, { status: 400 });
  }
  const filters: Record<string, string> = { date_from: dateFrom, date_to: dateTo, event_type: params.get("event_type") || "won", published_version: version };
  for (const key of ["manager_id", "primary_service_id", "additional_service_id", "service_direction_id", "premises_type_id", "source_id", "sales_direction"]) {
    const value = params.get(key);
    if (value) filters[key] = value;
  }
  const rawLimit = Number(params.get("limit") || 50);
  const rawOffset = Number(params.get("offset") || 0);
  const supabase = getAnalyticsClient();
  const { data, error } = await supabase.rpc("get_sales_deals_v1", {
    p_filters: filters,
    p_limit: Number.isInteger(rawLimit) ? Math.min(100, Math.max(1, rawLimit)) : 50,
    p_offset: Number.isInteger(rawOffset) ? Math.max(0, rawOffset) : 0,
  });
  if (error?.message === "publication_unavailable") return NextResponse.json({ error: "publication_unavailable" }, { status: 409, headers: { "Cache-Control": "private, no-store" } });
  if (error) return NextResponse.json({ error: "Не удалось получить сделки" }, { status: 503, headers: { "Cache-Control": "private, no-store" } });
  return NextResponse.json({ published_version: version, rows: data || [], total_count: data?.[0]?.total_count || 0 }, { headers: { "Cache-Control": "private, no-store" } });
}
