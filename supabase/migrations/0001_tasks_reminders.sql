-- JARVIS — Supabase schema for cloud-synced tasks + reminders (Phase 1).
--
-- Single source of truth: the PC backend AND the always-on Telegram bot both
-- read/write these tables, so both devices always see the same data with no
-- merge/sync step. Both are SERVER-SIDE components and use the service_role key,
-- so RLS stays locked (deny-all to anon) and the Telegram bot enforces access by
-- whitelisting your chat id.
--
-- Run this once in your Supabase project: Dashboard → SQL Editor → paste → Run.

create table if not exists public.tasks (
  id          text primary key,           -- keep JARVIS's 8-char hex ids
  text        text not null,
  done        boolean not null default false,
  pending     boolean not null default false,   -- proposal awaiting Save (e.g. meeting action point)
  source      text default '',                  -- origin label, e.g. "Meeting: Standup"
  category    text not null default 'private',  -- 'private' | 'business'
  remind_at   timestamptz,                       -- optional reminder time for this task
  reminded    boolean not null default false,
  created_at  timestamptz not null default now(),
  done_at     timestamptz,
  updated_at  timestamptz not null default now()
);

create table if not exists public.reminders (
  id          text primary key,
  message     text not null,
  fire_at     timestamptz not null,
  fired       boolean not null default false,
  created_at  timestamptz not null default now()
);

-- Helpful indexes for the "what's due" and list queries.
create index if not exists tasks_open_idx      on public.tasks (done, pending);
create index if not exists tasks_remind_idx     on public.tasks (remind_at) where remind_at is not null and reminded = false and done = false;
create index if not exists reminders_due_idx    on public.reminders (fire_at) where fired = false;

-- Keep tasks.updated_at fresh on any change (used for lightweight change detection).
create or replace function public.touch_updated_at() returns trigger as $$
begin new.updated_at = now(); return new; end;
$$ language plpgsql;

drop trigger if exists tasks_touch on public.tasks;
create trigger tasks_touch before update on public.tasks
  for each row execute function public.touch_updated_at();

-- Lock everything down: only the service_role key (used by the PC backend and the
-- Telegram Edge Function) can touch these. No anon/public access.
alter table public.tasks     enable row level security;
alter table public.reminders enable row level security;
-- (No policies created on purpose → anon/authenticated get nothing; service_role
--  bypasses RLS.)
