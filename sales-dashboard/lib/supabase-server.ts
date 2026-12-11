import "server-only";
import { createServerClient } from "@supabase/ssr";
import { createClient } from "@supabase/supabase-js";
import { cookies } from "next/headers";

export async function getAuthenticatedUser() {
  const cookieStore = await cookies();
  const supabase = createServerClient(
    process.env.SUPABASE_URL!,
    process.env.SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll: () => cookieStore.getAll(),
        setAll: (values) => {
          try {
            values.forEach(({ name, value, options }) => cookieStore.set(name, value, options));
          } catch {
            // Server Components may not write cookies; route handlers can.
          }
        },
      },
    },
  );
  const { data, error } = await supabase.auth.getUser();
  return error ? null : data.user;
}

export function getAnalyticsClient() {
  if (!process.env.SUPABASE_SERVICE_ROLE_KEY) throw new Error("Missing server-side Supabase service key");
  return createClient(
    process.env.SUPABASE_URL!,
    process.env.SUPABASE_SERVICE_ROLE_KEY,
    { auth: { persistSession: false, autoRefreshToken: false }, db: { schema: "analytics" } },
  );
}
