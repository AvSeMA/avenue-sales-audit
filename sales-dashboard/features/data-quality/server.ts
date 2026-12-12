import "server-only";
import { NextResponse } from "next/server";
import { getAnalyticsClient, getAuthenticatedUser } from "@/lib/supabase-server";
import { qualityResponse } from "./policy.mjs";

type Page = { limit: number; offset: number };

export async function dataQualityResponse(params?: URLSearchParams) {
  const result = await qualityResponse({
    getUser: getAuthenticatedUser,
    params,
    // This closure is called only after verified user + explicit permission.
    // The actor is never accepted from query parameters or user_metadata.
    load: async (actor: string, page: Page | null) => {
      const client = getAnalyticsClient();
      return page
        ? client.rpc("get_quarantine_errors_v1", {p_actor_id: actor, p_limit: page.limit, p_offset: page.offset})
        : client.rpc("get_data_quality_summary_v1", {p_actor_id: actor, p_exact_typed: false});
    },
  });
  return NextResponse.json(result.body, { status: result.status, headers: { "Cache-Control": "private, no-store, max-age=0", "Vary": "Cookie" } });
}
