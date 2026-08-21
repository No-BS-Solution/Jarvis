"""
JARVIS — Apprentice bootstrap

The product is one master apprentice that learns how the user works and takes
over simple tasks (with approval). On first run we provision that single
apprentice worker and seed a LIBRARY of starter skills (templates the user can
run, refine in Shadow Mode, or edit). Seeding is idempotent by skill name, so an
existing apprentice is upgraded with any missing templates without duplicates.
"""

from __future__ import annotations

import json
import logging

from sqlmodel import select

from config import cfg
from db.database import session_scope
from db.models import Worker, Workflow

log = logging.getLogger("jarvis.apprentice")

APPRENTICE_ROLE = (
    "Digital apprentice for {user}. Learns how they work by interview and by shadowing, "
    "then takes over simple, repetitive tasks AS them — never sending, posting, or deleting "
    "anything without explicit approval."
)


def _step(sid, title, description, expected):
    return {"id": sid, "title": title, "description": description, "expected_outcome": expected}


# ── Starter skill library ─────────────────────────────────────
# Each skill is a template: sensible default steps the apprentice can run now
# and the user can refine (Shadow Mode / Edit Skill). Everything irreversible
# still goes through request_approval at run time.
SKILL_TEMPLATES = [
    {
        "name": "Meeting → Notes → Action Plan",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Read the latest captured meeting",
                  "Use read_meetings (include_transcript=true) to get the most recent meeting JARVIS captured itself "
                  "(Record Meeting → audio → Whisper transcript). No Teams, no screenshots. If none exist yet, tell the "
                  "user to record a meeting first with the Record Meeting button.",
                  "The captured meeting content is loaded as text."),
            _step("s2", "Write structured notes",
                  "Summarize into concise structured notes: attendees, key discussion points, and decisions.",
                  "Clean, structured meeting notes are drafted."),
            _step("s3", "Extract action plan",
                  "From the notes, extract every action item with an owner and a due date into a clear, ordered action plan.",
                  "An action plan with owners and dates is ready."),
            _step("s4", "Save",
                  "Save the notes and action plan with create_note titled 'Meeting notes - <topic>'. Do not send or post anything.",
                  "Saved locally to Notes; nothing sent."),
        ],
    },
    {
        "name": "Inbox Triage (Review Only)",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Read the real inbox",
                  "Call read_emails. If it returns EMAIL_NOT_CONNECTED: open_application('https://mail.google.com/mail/u/0/'), "
                  "wait ~2s, get_screen_state, and READ the inbox rows directly from the screenshot (sender, subject, preview). "
                  "Do NOT click into individual emails — just read the visible list; scroll once if you need more. "
                  "NEVER use demo/invented data.",
                  "The user's actual inbox list has been read."),
            _step("s2", "Categorize & prioritize",
                  "From the text only, sort emails into: Needs my reply / FYI / Can ignore, and flag anything urgent or important. Do not act on any of them.",
                  "Emails are categorized with important ones flagged."),
            _step("s3", "Summarize what matters",
                  "Write a short summary of ONLY what needs my attention (skip newsletters/promos like Spotify). Do NOT draft or send any replies. Save it with create_note titled 'Inbox summary'.",
                  "A summary is saved to notes; nothing is sent."),
        ],
    },
    {
        "name": "Morning Briefing (All Inboxes)",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Read Gmail account 1",
                  "get_screen_state first. If a Gmail tab is already open, switch to it; else open "
                  "'https://mail.google.com/mail/u/0/'. Then get_screen_state and READ the inbox rows from the screenshot "
                  "(sender, subject, preview) — do NOT click into emails. Note the account email (top-right).",
                  "Gmail account 1 inbox list has been read."),
            _step("s2", "Read Gmail account 2",
                  "Open 'https://mail.google.com/mail/u/1/', get_screen_state, and READ the list from the screenshot. "
                  "VERIFY the account email (top-right) DIFFERS from step 1; if it's the same (only one Gmail), say so and move on. "
                  "Do NOT click into emails.",
                  "Gmail account 2 read, or noted only one Gmail exists."),
            _step("s3", "Read business Outlook",
                  "Open 'https://outlook.office.com/mail/', get_screen_state, and READ the inbox list from the screenshot. "
                  "If not logged in, note that and move on. Do NOT click into emails. Do NOT skip this step.",
                  "Outlook inbox list read, or noted as not logged in."),
            _step("s4", "Check meetings",
                  "Use read_meetings for recent/upcoming meeting context.",
                  "Meeting context gathered."),
            _step("s5", "Write the briefing",
                  "Combine everything into ONE briefing, GROUPED BY SOURCE (Gmail 1 / Gmail 2 / Outlook / Meetings). "
                  "For each: what needs my reply, what's urgent, what to ignore (skip promos). Write clean Markdown with a "
                  "'# Morning Briefing' title, bold section labels, and bullets. Do NOT reply or send. Save with create_note "
                  "titled 'Morning briefing'.",
                  "A clean, grouped briefing is saved to Notes; nothing sent."),
        ],
    },
    {
        "name": "Email + Research Digest",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Read the real inbox",
                  "Call read_emails. If EMAIL_NOT_CONNECTED: open 'https://mail.google.com/mail/u/0/', get_screen_state, and "
                  "READ the inbox rows from the screenshot (sender/subject/preview). Do NOT click into emails. No demo data.",
                  "The user's actual inbox list has been read."),
            _step("s2", "Pick topics to research",
                  "From the emails, identify up to 3 topics or questions worth researching further (skip promos/newsletters).",
                  "A short list of research topics is chosen."),
            _step("s3", "Research the topics",
                  "For each chosen topic, use web_search to gather the key facts and links. Use the topics from the previous step.",
                  "Key findings gathered for each topic."),
            _step("s4", "Compile digest",
                  "Combine the inbox summary and the research findings into one digest and save it with create_note titled 'Email + Research digest'. Do not send anything.",
                  "A digest note is saved; nothing sent."),
        ],
    },
    {
        "name": "Daily Status Update",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Collect highlights",
                  "Read recent notes locally (list_directory + read_file in the Notes folder) to see what was worked on. "
                  "If you can't tell, call ask_human to ask the user for today's highlights. Do NOT open browser tabs or apps.",
                  "Today's highlights are gathered."),
            _step("s2", "Draft the update",
                  "Write a short standup-style update — Done / Doing / Blockers — in the user's voice, from the highlights.",
                  "A concise status update is drafted."),
            _step("s3", "Save the draft",
                  "Save the draft with create_note titled 'Status update'. Do NOT post it anywhere — the user posts it themselves.",
                  "Draft saved to Notes; nothing posted."),
        ],
    },
    {
        "name": "Research & Summarize",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Ask what to research",
                  "Unless the user has ALREADY given a specific research topic in this run, you MUST call ask_human "
                  "to ask exactly what they want researched and any constraints. Do NOT start searching until you have "
                  "a clear, confirmed topic.",
                  "A clear research topic is confirmed by the user."),
            _step("s2", "Gather sources",
                  "Use web_search / the browser to collect the most relevant, credible sources.",
                  "A set of relevant sources is collected."),
            _step("s3", "Synthesize",
                  "Write a clear, cited summary with key findings and a recommendation.",
                  "A cited summary is drafted."),
            _step("s4", "Save",
                  "Save the summary to the user's notes/docs location.",
                  "Summary saved locally."),
        ],
    },
    {
        "name": "Prepare Teams Update",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Draft the message",
                  "Write a clear Teams update in the user's tone based on recent notes/status. Save it with create_note titled 'Teams update draft'.",
                  "Message drafted and saved to Notes."),
            _step("s2", "Ready to send",
                  "Summarize the final draft and where it should go. It is now ready for the user to copy into Teams, "
                  "or the user can approve sending it. Do NOT auto-post (Teams is a desktop app that needs a human to send). "
                  "Mark the step done once the draft is ready.",
                  "Draft is ready for the user to post; nothing sent automatically."),
        ],
    },
    {
        "name": "Organize Project Docs",
        "trigger_type": "manual",
        "steps": [
            _step("s1", "Scan the target folder",
                  "Ask the user (ask_human) which folder to organize if not given (e.g. ~/Downloads). "
                  "Then use list_directory to see what's there.",
                  "File inventory is understood."),
            _step("s2", "Propose an organization",
                  "Propose subfolders and moves/renames. Summarize the plan clearly.",
                  "An organization plan is ready."),
            _step("s3", "Apply with file_operation",
                  "Create folders with file_operation(action='mkdir') and move files with file_operation(action='move'). "
                  "Each destructive op will prompt the user for approval automatically. Never delete unless asked.",
                  "Files organized; every change was approved."),
        ],
    },
]


def _ensure_apprentice(s) -> str:
    existing = s.exec(select(Worker)).first()
    if existing:
        return existing.id
    apprentice = Worker(
        name=f"{cfg.USERNAME}'s Apprentice",
        role_description=APPRENTICE_ROLE.format(user=cfg.USERNAME),
        avatar_color="amber",
    )
    s.add(apprentice)
    s.flush()
    log.info(f"🎓 Created apprentice for {cfg.USERNAME}")
    return apprentice.id


def seed_apprentice(registry) -> str | None:
    """Ensure the apprentice + the full starter skill library exist (idempotent)."""
    # Skills that were renamed/removed and should be cleaned up on startup.
    obsolete = {"Inbox Triage & Draft Replies", "Post Teams Update", "Workflow"}

    added = synced = 0
    with session_scope() as s:
        aid = _ensure_apprentice(s)
        for w in s.exec(select(Workflow).where(Workflow.worker_id == aid)).all():
            if w.name in obsolete:
                s.delete(w)
        existing = {
            w.name: w for w in s.exec(select(Workflow).where(Workflow.worker_id == aid)).all()
            if w.name not in obsolete
        }
        for tpl in SKILL_TEMPLATES:
            steps_json = json.dumps(tpl["steps"])
            if tpl["name"] in existing:
                # Keep built-in templates in sync with the latest step definitions.
                wf = existing[tpl["name"]]
                if wf.steps != steps_json:
                    wf.steps = steps_json
                    s.add(wf)
                    synced += 1
            else:
                s.add(Workflow(
                    worker_id=aid,
                    name=tpl["name"],
                    trigger_type=tpl.get("trigger_type", "manual"),
                    trigger_config=json.dumps({"autonomy": "approval"}),
                    steps=steps_json,
                ))
                added += 1

    registry.register(aid)
    if added or synced:
        log.info(f"🎓 Apprentice skills: +{added} new, {synced} updated")
    return aid
