import { NextRequest } from "next/server";
import { dataQualityResponse } from "@/features/data-quality/server";
export const dynamic = "force-dynamic";
export async function GET(request: NextRequest) { return dataQualityResponse(request.nextUrl.searchParams); }
