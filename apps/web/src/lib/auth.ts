import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { api, ApiError } from "./api";
let client: SupabaseClient | undefined;
export function supabase() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL,
    key = process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY;
  if (!url || !key || typeof window === "undefined") return null;
  return (client ??= createClient(url, key, {
    auth: {
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
    },
  }));
}
export async function privateApi<T>(path: string, options?: RequestInit) {
  try {
    const token = (await supabase()?.auth.getSession())?.data.session
      ?.access_token;
    if (!token) throw new ApiError(401);
    return await api<T>(path, options, token);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401)
      window.dispatchEvent(new Event("session-expired"));
    throw error;
  }
}
