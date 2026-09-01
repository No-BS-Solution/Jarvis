// JARVIS — Telegram bot (Supabase Edge Function)
//
// Always-on CRUD for tasks + reminders against the same Supabase tables the PC
// uses, so you can manage your lists from Telegram even when the PC is off.
// Set as the Telegram webhook target. Auth = your chat id (whitelist).
//
// Secrets (supabase secrets set): TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
// SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are injected automatically.

const TG_TOKEN = Deno.env.get("TELEGRAM_BOT_TOKEN")!;
const CHAT_ID = Deno.env.get("TELEGRAM_CHAT_ID")!;
const SB_URL = Deno.env.get("SUPABASE_URL")!;
const SB_KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;

const REST = `${SB_URL}/rest/v1`;
const sbHeaders = (extra: Record<string, string> = {}) => ({
  apikey: SB_KEY,
  Authorization: `Bearer ${SB_KEY}`,
  "Content-Type": "application/json",
  ...extra,
});

const newId = () => crypto.randomUUID().replace(/-/g, "").slice(0, 8);

async function sbSelect(table: string, query = ""): Promise<any[]> {
  const r = await fetch(`${REST}/${table}?${query}`, { headers: sbHeaders() });
  return r.ok ? await r.json() : [];
}
async function sbInsert(table: string, row: unknown): Promise<any> {
  const r = await fetch(`${REST}/${table}`, {
    method: "POST", headers: sbHeaders({ Prefer: "return=representation" }), body: JSON.stringify(row),
  });
  const j = await r.json();
  return Array.isArray(j) ? j[0] : j;
}
async function sbUpdate(table: string, id: string, fields: unknown): Promise<any> {
  const r = await fetch(`${REST}/${table}?id=eq.${id}`, {
    method: "PATCH", headers: sbHeaders({ Prefer: "return=representation" }), body: JSON.stringify(fields),
  });
  const j = await r.json();
  return Array.isArray(j) ? j[0] : j;
}
async function sbDelete(table: string, id: string): Promise<void> {
  await fetch(`${REST}/${table}?id=eq.${id}`, { method: "DELETE", headers: sbHeaders() });
}

async function tgSend(text: string) {
  await fetch(`https://api.telegram.org/bot${TG_TOKEN}/sendMessage`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: CHAT_ID, text }),
  });
}

const HELP = [
  "🤖 JARVIS on Telegram — manage your lists:",
  "• just type text → add a PRIVATE task",
  "• /b <text> → add a BUSINESS task",
  "• /list → show open tasks (both lists)",
  "• /done <id or words> → mark a task done",
  "• /del <id> → delete a task",
  "• /rem → list reminders",
  "• /delrem <id> → delete a reminder",
  "• /help → this",
].join("\n");

function fmtTask(t: any): string {
  const chip = t.remind_at ? ` ⏰${String(t.remind_at).slice(0, 16).replace("T", " ")}` : "";
  return `  [${t.id}] ${t.text}${chip}`;
}

async function handle(text: string): Promise<string> {
  const raw = text.trim();
  const lower = raw.toLowerCase();
  const arg = raw.replace(/^\/\S+\s*/, "").trim();

  if (lower === "/start" || lower === "/help") return HELP;

  if (lower === "/list" || lower === "list" || lower === "/tasks") {
    const tasks = await sbSelect("tasks", "select=*&done=eq.false&pending=eq.false&order=created_at.asc");
    if (!tasks.length) return "No open tasks 🎉";
    const biz = tasks.filter((t) => t.category === "business");
    const priv = tasks.filter((t) => t.category !== "business");
    const out = ["📋 Open tasks", "", "💼 Business:", ...(biz.length ? biz.map(fmtTask) : ["  (none)"]),
      "", "🔒 Private:", ...(priv.length ? priv.map(fmtTask) : ["  (none)"])];
    return out.join("\n");
  }

  if (lower.startsWith("/b ")) {
    const t = await sbInsert("tasks", { id: newId(), text: arg, category: "business", done: false, pending: false });
    return `💼 Added business task: ${t.text} [${t.id}]`;
  }

  if (lower.startsWith("/done") || lower.startsWith("/d ")) {
    const key = arg.toLowerCase();
    const open = await sbSelect("tasks", "select=*&done=eq.false&order=created_at.asc");
    const hit = open.find((t) => t.id === key || t.text.toLowerCase().includes(key));
    if (!hit) return `No open task matches "${arg}".`;
    await sbUpdate("tasks", hit.id, { done: true, done_at: new Date().toISOString() });
    return `✅ Done: ${hit.text}`;
  }

  if (lower.startsWith("/del ")) {
    await sbDelete("tasks", arg);
    return `🗑️ Deleted task ${arg}`;
  }

  if (lower === "/rem" || lower === "/reminders") {
    const rems = await sbSelect("reminders", "select=*&fired=eq.false&order=fire_at.asc");
    if (!rems.length) return "No upcoming reminders.";
    return "⏰ Reminders:\n" + rems.map((r) => `  [${r.id}] ${String(r.fire_at).slice(0, 16).replace("T", " ")} — ${r.message}`).join("\n");
  }

  if (lower.startsWith("/delrem ")) {
    await sbDelete("reminders", arg);
    return `🗑️ Deleted reminder ${arg}`;
  }

  // Default: any plain text becomes a private task (quick capture).
  const t = await sbInsert("tasks", { id: newId(), text: raw, category: "private", done: false, pending: false });
  return `🔒 Added private task: ${t.text} [${t.id}]\n(type /help for commands)`;
}

Deno.serve(async (req) => {
  try {
    const update = await req.json();
    const msg = update.message ?? update.edited_message;
    if (!msg?.text) return new Response("ok");
    if (String(msg.chat?.id) !== String(CHAT_ID)) {
      // Not you — ignore silently.
      return new Response("ok");
    }
    const reply = await handle(msg.text);
    await tgSend(reply);
  } catch (e) {
    console.error("telegram-bot error", e);
  }
  return new Response("ok");
});
