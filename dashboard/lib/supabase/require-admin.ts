import { redirect } from "next/navigation";
import { connection } from "next/server";
import { cache } from "react";
import { createClient } from "./server";

/** Checked once per request: the layout and the page both call it. */
export const requireAdmin = cache(async () => {
  // Auth is per request. With partialPrefetching, cookies() can resolve during a
  // runtime prerender, and supabase-js then reads Date.now() (token expiry), which
  // Next.js rejects ("blocking-prerender-current-time"). Wait for the real request.
  await connection();
  const supabase = await createClient();
  const {
    data: { user },
  } = await supabase.auth.getUser();

  if (!user) {
    redirect("/login");
  }

  const { data: isAdmin, error: adminError } = await supabase.rpc("is_admin");
  if (adminError || isAdmin !== true) {
    redirect("/login?error=unauthorized");
  }

  return {
    supabase,
    user,
    email: user.email ?? user.id,
  };
});
