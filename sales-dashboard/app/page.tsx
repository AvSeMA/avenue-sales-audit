import { redirect } from "next/navigation";
import { getAuthenticatedUser } from "@/lib/supabase-server";
import AppShell from "@/components/app-shell";

export const dynamic = "force-dynamic";

export default async function Home() {
  const user = await getAuthenticatedUser();
  if (!user) redirect("/login");
  return <AppShell />;
}
