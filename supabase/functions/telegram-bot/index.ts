// JARVIS — Telegram bot (Supabase Edge Function)
//
// Always-on CRUD for tasks + reminders against the same Supabase tables the PC
// uses, so you can manage your lists from Telegram even when the PC is off.
// Set as the Telegram webhook target. Auth = your chat id (whitelist).
//
// Secrets (supabase secrets set): TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
// SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are injected automatically.

import * as chrono from "https://esm.sh/chrono-node@2.7.6";

const TG_TOKEN = Deno.env.get("TELEGRAM_BOT_TOKEN")!;
const CHAT_ID = Deno.env.get("TELEGRAM_CHAT_ID")!;
const SB_URL = Deno.env.get("SUPABASE_URL")!;
const SB_KEY = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
const USER_TZ = Deno.env.get("USER_TZ") || "Europe/Belgrade";

// Parse a natural-language time ("tomorrow 9am", "next Thu 2pm") from `text`.
// Returns { iso (wall-clock), matchText, index } or null. We reason in the
// user's timezone by building a ref whose UTC fields equal their local "now",
// then read the result's UTC fields back as wall-clock (matches how we store).
function parseWhen(text: string): { iso: string; matchText: string; index: number } | null {
  const localNow = new Date(new Date().toLocaleString("sv-SE", { timeZone: USER_TZ }).replace(" ", "T") + "Z");
  const results = chrono.parse(text, localNow, { forwardDate: true });
  if (!results.length) return null;
  const r = results[0];
  const d = r.date();
  return { iso: d.toISOString().slice(0, 19), matchText: r.text, index: r.index };
}

function cleanReminderText(raw: string, matchText: string, index: number): string {
  let msg = (raw.slice(0, index) + raw.slice(index + matchText.length));
  msg = msg.replace(/^\s*remind(\s+me)?(\s+to)?\s*/i, "")
           .replace(/\bremind(\s+me)?(\s+to)?\b/i, "")
           .replace(/\s+to\s*$/i, "")
           .replace(/\s{2,}/g, " ")
           .trim();
  return msg || raw;
}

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
  "🤖 JARVIS on Telegram",
  "",
  "TASKS",
  "• <text> → add a PRIVATE task",
  "• /b <text> → add a BUSINESS task",
  "• /list → open tasks (both lists)",
  "• /done <id or words> → mark done",
  "• /del <id> → delete a task",
  "",
  "REMINDERS",
  "• <text with a time> → timed reminder (e.g. 'remind me tomorrow 9am to check emails')",
  "• /remind <when> <text> → force a reminder",
  "• /rem → list reminders",
  "• /delrem <id> → delete a reminder",
  "",
  "SCHEDULE (after 'start my day' on the PC)",
  "• /next → your next meeting",
  "• /schedule (or /today) → today's meetings",
  "",
  "NOTES",
  "• /notes → list notes",
  "• /note <id> → read a note",
  "• /delnote <id> → delete a note",
  "",
  "• /help → this list",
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

  if (lower === "/next" || lower === "/schedule" || lower === "/today") {
    const nowLocal = new Date().toLocaleString("sv-SE", { timeZone: USER_TZ });
    const today = nowLocal.slice(0, 10);
    const hhmm = nowLocal.slice(11, 16);
    const rows = await sbSelect("schedule", `select=meetings&day=eq.${today}`);
    const meetings: any[] = rows.length ? (rows[0].meetings || []) : [];
    if (!meetings.length) return "No schedule saved for today — run 'start my day' on the PC first.";
    const startOf = (m: any) => { const s = String(m.start || ""); return s.includes("T") ? s.slice(11, 16) : s.slice(0, 5); };
    const sorted = meetings.slice().sort((a, b) => startOf(a).localeCompare(startOf(b)));
    if (lower === "/next") {
      const next = sorted.find((m) => startOf(m) > hhmm);
      if (!next) return "No more meetings today ✅";
      const acct = next.account ? ` [${next.account}]` : "";
      return `⏭️ Next: ${startOf(next)} — ${next.title}${acct}`;
    }
    return "📅 Today:\n" + sorted.map((m) => `  • ${startOf(m)} — ${m.title}${m.account ? ` [${m.account}]` : ""}`).join("\n");
  }

  if (lower === "/notes") {
    const notes = await sbSelect("notes", "select=id,title,kind&order=updated_at.desc&limit=25");
    if (!notes.length) return "No notes yet.";
    return "📝 Notes:\n" + notes.map((n) => `  [${n.id}] ${n.kind === "meeting" ? "🎙️ " : ""}${n.title}`).join("\n") + "\n\nRead one: /note <id>";
  }
  if (lower.startsWith("/note ")) {
    const rows = await sbSelect("notes", `select=title,body&id=eq.${arg}`);
    if (!rows.length) return `No note ${arg}.`;
    const body = rows[0].body || "(empty)";
    return `📝 ${rows[0].title}\n\n${body.length > 3500 ? body.slice(0, 3500) + "\n…(truncated)" : body}`;
  }
  if (lower.startsWith("/delnote ")) {
    await sbDelete("notes", arg);
    return `🗑️ Deleted note ${arg}`;
  }

  // /remind <text with a time> — force reminder parsing.
  if (lower.startsWith("/remind")) {
    const body = arg || raw;
    const when = parseWhen(body);
    if (!when) return "When? Try: /remind tomorrow 9am check emails";
    const msg = cleanReminderText(body, when.matchText, when.index);
    const t = await sbInsert("tasks", { id: newId(), text: msg, category: "private", done: false, pending: false, remind_at: when.iso, reminded: false });
    return `⏰ Reminder set: "${t.text}" for ${when.iso.slice(0, 16).replace("T", " ")} [${t.id}]`;
  }

  // Default: if the text contains a time, make a TASK WITH A REMINDER; otherwise
  // a plain private task. So "remind me tomorrow 9am to check emails" becomes a
  // real timed reminder that fires to Telegram.
  const when = parseWhen(raw);
  if (when) {
    const msg = cleanReminderText(raw, when.matchText, when.index);
    const t = await sbInsert("tasks", { id: newId(), text: msg, category: "private", done: false, pending: false, remind_at: when.iso, reminded: false });
    return `⏰ Reminder set: "${t.text}" for ${when.iso.slice(0, 16).replace("T", " ")} [${t.id}]\n(→ /help for more)`;
  }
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
