import "server-only";
import { createServerClient } from "@supabase/ssr";
import { cookies } from "next/headers";

async function sessionClient() {
  const cookieStore = await cookies();
  return createServerClient(
    process.env.SUPABASE_URL!,
    process.env.SUPABASE_ANON_KEY!,
    {
      db: { schema: "public" },
      cookies: {
        getAll: () => cookieStore.getAll(),
        setAll: (values) => {
          try {
            values.forEach(({ name, value, options }) => cookieStore.set(name, value, {
              ...options, httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "lax"
            }));
          } catch {
            // Server Components may not write cookies; route handlers can.
          }
        },
      },
    },
  );
}

export async function getAuthenticatedUser() {
  const supabase = await sessionClient();
  const { data, error } = await supabase.auth.getUser();
  return error ? null : data.user;
}

// Use the verified end-user JWT, never a service-role key. The public RPC
// delegates to a non-login role with scoped RLS and a live entitlement check.
export async function getAuthenticatedAnalyticsClient() {
  const supabase = await sessionClient();
  const { data, error } = await supabase.auth.getUser();
  return error || !data.user ? null : supabase;
}
