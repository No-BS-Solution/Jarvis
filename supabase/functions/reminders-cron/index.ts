// JARVIS — reminder scheduler (Supabase Edge Function)
//
// Runs every minute (via pg_cron). Fires any due reminders and due task-reminders
// to Telegram — so reminders arrive even when the PC is off. Marks them
// fired/reminded so they don't repeat.
//
// Times are stored as WALL-CLOCK (tz stripped) in timestamptz columns, so we
// compare against "now in the user's timezone" (USER_TZ), formatted the same way.
//
// Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, USER_TZ (e.g. Europe/Belgrade),
// optional CRON_SECRET. SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY are injected.

const TG_TOKEN = Deno.env.get("TELEGRAM_BOT_TOKEN")!;
const CHAT_ID = Deno.env.get("TELEGRAM_CHAT_ID")!;
const SB_URL = Deno.env.get("SUPABASE_URL")!;
const SB_KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const USER_TZ = Deno.env.get("USER_TZ") || "Europe/Belgrade";
const CRON_SECRET = Deno.env.get("CRON_SECRET") || "";

const REST = `${SB_URL}/rest/v1`;
const sbHeaders = () => ({
  apikey: SB_KEY,
  Authorization: `Bearer ${SB_KEY}`,
  "Content-Type": "application/json",
});

async function sbSelect(table: string, query: string): Promise<any[]> {
  const r = await fetch(`${REST}/${table}?${query}`, { headers: sbHeaders() });
  return r.ok ? await r.json() : [];
}
async function sbPatch(table: string, id: string, fields: unknown): Promise<void> {
  await fetch(`${REST}/${table}?id=eq.${id}`, { method: "PATCH", headers: sbHeaders(), body: JSON.stringify(fields) });
}
// Atomically set flag=true only if currently false; returns true if we claimed it.
async function sbClaim(table: string, id: string, flag: string): Promise<boolean> {
  const r = await fetch(`${REST}/${table}?id=eq.${id}&${flag}=eq.false`, {
    method: "PATCH", headers: { ...sbHeaders(), Prefer: "return=representation" },
    body: JSON.stringify({ [flag]: true }),
  });
  if (!r.ok) return false;
  const j = await r.json();
  return Array.isArray(j) && j.length > 0;
}
async function tgSend(text: string) {
  await fetch(`https://api.telegram.org/bot${TG_TOKEN}/sendMessage`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: CHAT_ID, text }),
  });
}

// "now" in the user's timezone as YYYY-MM-DDTHH:MM:SS (matches wall-clock storage).
function nowLocalIso(): string {
  return new Date().toLocaleString("sv-SE", { timeZone: USER_TZ }).replace(" ", "T");
}

Deno.serve(async (req) => {
  if (CRON_SECRET) {
    const got = req.headers.get("x-cron-secret");
    if (got !== CRON_SECRET) return new Response("forbidden", { status: 403 });
  }
  const now = nowLocalIso();
  let fired = 0;

  // Standalone reminders due now — claim each before sending (skip if PC already did).
  const rems = await sbSelect("reminders", `select=*&fired=eq.false&fire_at=lte.${now}`);
  for (const r of rems) {
    if (await sbClaim("reminders", r.id, "fired")) {
      await tgSend(`⏰ Reminder: ${r.message}`);
      fired++;
    }
  }

  // Task reminders due now.
  const tasks = await sbSelect("tasks", `select=*&reminded=eq.false&done=eq.false&remind_at=not.is.null&remind_at=lte.${now}`);
  for (const t of tasks) {
    if (await sbClaim("tasks", t.id, "reminded")) {
      await tgSend(`⏰ Task reminder: ${t.text}`);
      fired++;
    }
  }

  return new Response(JSON.stringify({ now, fired }), { headers: { "Content-Type": "application/json" } });
});
