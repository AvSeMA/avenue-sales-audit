import { dataQualityResponse } from "@/features/data-quality/server";
export const dynamic = "force-dynamic";
export async function GET() { return dataQualityResponse(); }
