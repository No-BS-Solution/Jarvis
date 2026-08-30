# Supabase cloud backup — one-time setup

The JARVIS Supabase project is hard-coded (URL + **publishable** key) in
`backend/backup_manager.py`, so Settings → Backup already shows **Connected**.

But a publishable key respects Row-Level Security, so Supabase must be told to
**allow that key to use the `jarvis-backups` bucket**. Do this once:

1. Open your project → **SQL Editor** → **New query**.
2. Paste and **Run** this — copy from `insert` to the last `);`, and do NOT
   include the ``` fence lines (Supabase will error `syntax error at or near "```"`):

```sql
-- 1) Create the private backups bucket
insert into storage.buckets (id, name, public)
values ('jarvis-backups', 'jarvis-backups', false)
on conflict (id) do nothing;

-- 2) Let the publishable/anon key read + write ONLY this bucket
drop policy if exists "jarvis backups anon read"  on storage.objects;
drop policy if exists "jarvis backups anon write" on storage.objects;

create policy "jarvis backups anon read"
  on storage.objects for select
  to anon
  using (bucket_id = 'jarvis-backups');

create policy "jarvis backups anon write"
  on storage.objects for insert
  to anon
  with check (bucket_id = 'jarvis-backups');

create policy "jarvis backups anon update"
  on storage.objects for update
  to anon
  using (bucket_id = 'jarvis-backups')
  with check (bucket_id = 'jarvis-backups');
```

3. In JARVIS → **Settings → Backup & Restore → Back up now**. It should say
   "Backed up to cloud ✓". Use **Restore latest** on a new machine.

## Notes
- This grants access to the `jarvis-backups` bucket only, not the rest of your data.
- The backup `.zip` contains secrets (`.env`, `jarvis.db`) — keep the bucket **private** (public=false, as above).
- If you'd rather not run SQL, put a **service_role** key in Settings → Backup
  instead (it bypasses RLS and needs no policy) — but don't commit that key.
- Alternative without any setup: **Download backup (.zip)** and copy the file yourself.
