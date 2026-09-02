-- JARVIS — today's schedule cache (so Telegram can answer "what's next" PC-off).
create table if not exists public.schedule (
  day         text primary key,          -- ISO date, e.g. 2026-09-02
  meetings    jsonb not null default '[]',
  updated_at  timestamptz not null default now()
);
alter table public.schedule enable row level security;  -- server-side only
