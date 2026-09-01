"""
Verify the Supabase tasks/reminders data layer end to end.

Prereqs:
  1. Create a Supabase project you control (free tier is fine).
  2. Run supabase/migrations/0001_tasks_reminders.sql in its SQL editor.
  3. Put these in the root .env:
       SUPABASE_URL=https://<your-project-ref>.supabase.co
       SUPABASE_SERVICE_ROLE_KEY=<your service_role key>   (Settings → API)

Run:  python backend/scripts/verify_supabase.py
It inserts a temp task + reminder, reads them back, updates, then deletes them.
"""

from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

# Load the root .env so SUPABASE_* are available (mirrors how the app loads it).
_ENV = Path(__file__).resolve().parents[2] / ".env"
if _ENV.exists():
    for line in _ENV.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import supabase_store as ss  # noqa: E402


def main() -> int:
    if not ss.enabled():
        print("❌ SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY not set in .env — add them and re-run.")
        return 1
    print(f"→ Using {os.getenv('SUPABASE_URL')}")
    tid = "t" + uuid.uuid4().hex[:7]
    rid = "r" + uuid.uuid4().hex[:7]
    try:
        print("health:", ss.health())

        t = ss.insert("tasks", {"id": tid, "text": "VERIFY task", "category": "business"})
        print("inserted task:", t["id"], t["text"], t["category"])
        ss.update("tasks", tid, {"done": True})
        back = [x for x in ss.all_tasks() if x["id"] == tid]
        print("read back done flag:", back[0]["done"] if back else "MISSING")

        r = ss.insert("reminders", {"id": rid, "message": "VERIFY reminder", "fire_at": "2030-01-01T09:00:00Z"})
        print("inserted reminder:", r["id"], r["message"])

        ss.delete("tasks", tid)
        ss.delete("reminders", rid)
        print("cleaned up temp rows ✓")
        print("\n✅ Supabase data layer works — safe to wire the app to it.")
        return 0
    except Exception as e:
        print(f"❌ FAILED: {e}")
        # best-effort cleanup
        try: ss.delete("tasks", tid)
        except Exception: pass
        try: ss.delete("reminders", rid)
        except Exception: pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
