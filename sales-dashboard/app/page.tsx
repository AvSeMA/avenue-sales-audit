import { redirect } from "next/navigation";
import { getAuthenticatedUser } from "@/lib/supabase-server";
import AppShell from "@/components/app-shell";

export const dynamic = "force-dynamic";

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ demo?: string }>;
}) {
  const params = await searchParams;

  // This route only exposes hard-coded synthetic fixtures; normal data APIs still
  // require Supabase Auth and are never called in demo mode.
  if (params.demo === "1") return <AppShell />;

  const user = await getAuthenticatedUser();
  if (!user) redirect("/login");
  return <AppShell />;
}
