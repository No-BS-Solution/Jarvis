-- JARVIS — Supabase schema for cloud-synced notes (Phase 2).
--
-- Notes (hand-written + meeting captures) become cloud rows so they sync across
-- the PC and Telegram, same single-source-of-truth model as tasks/reminders.

create table if not exists public.notes (
  id          text primary key,
  title       text not null,
  body        text not null default '',
  kind        text not null default 'note',   -- 'note' | 'meeting'
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create index if not exists notes_updated_idx on public.notes (updated_at desc);

drop trigger if exists notes_touch on public.notes;
create trigger notes_touch before update on public.notes
  for each row execute function public.touch_updated_at();

alter table public.notes enable row level security;  -- server-side (service_role) only
