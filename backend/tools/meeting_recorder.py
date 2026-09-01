"""
JARVIS — Native Meeting Capture (self-contained; no Flow, no Screenpipe)

Captures meeting audio, transcribes it with the built-in faster-whisper, then
has Claude extract a summary + action items, and stores the result in Jarvis's
own database. This is what lets the standalone app capture meetings itself.

Audio: WASAPI loopback of the system output (so you get the OTHER participants)
mixed with the microphone (your voice). If loopback isn't available, it falls
back to mic-only. Everything runs locally except the final Claude extraction.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from datetime import datetime, timezone

import numpy as np
import sounddevice as sd

from config import cfg

log = logging.getLogger("jarvis.meeting")

_WHISPER_SR = 16000


class MeetingRecorder:
    def __init__(self):
        self._active = False
        self._loop_frames: list[np.ndarray] = []
        self._mic_frames: list[np.ndarray] = []
        self._loop_stream = None
        self._mic_stream = None
        self._loop_sr = _WHISPER_SR
        self._loop_ch = 1
        self._lock = threading.Lock()

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> dict:
        if self._active:
            return {"ok": True, "already": True}
        self._loop_frames, self._mic_frames = [], []

        # 1) System audio via WASAPI loopback (captures remote participants)
        try:
            out_idx = sd.default.device[1]
            out_info = sd.query_devices(out_idx)
            self._loop_sr = int(out_info["default_samplerate"])
            self._loop_ch = min(2, int(out_info["max_output_channels"]) or 2)
            extra = sd.WasapiSettings(loopback=True)

            def loop_cb(indata, frames, time_info, status):
                if self._active:
                    with self._lock:
                        self._loop_frames.append(indata.copy())

            self._loop_stream = sd.InputStream(
                device=out_idx, samplerate=self._loop_sr, channels=self._loop_ch,
                dtype="float32", callback=loop_cb, extra_settings=extra,
            )
            self._loop_stream.start()
            log.info(f"🎙 Loopback capture on '{out_info['name']}' @ {self._loop_sr}Hz x{self._loop_ch}")
        except Exception as e:
            self._loop_stream = None
            log.warning(f"Loopback capture unavailable ({e}); mic-only.")

        # 2) Microphone (your voice)
        try:
            def mic_cb(indata, frames, time_info, status):
                if self._active:
                    with self._lock:
                        self._mic_frames.append(indata.copy())

            self._mic_stream = sd.InputStream(
                samplerate=_WHISPER_SR, channels=1, dtype="float32", callback=mic_cb,
            )
            self._mic_stream.start()
            log.info("🎙 Mic capture started")
        except Exception as e:
            self._mic_stream = None
            log.warning(f"Mic capture unavailable ({e}).")

        if not self._loop_stream and not self._mic_stream:
            return {"ok": False, "error": "No audio input available."}

        self._active = True
        return {"ok": True}

    def stop(self) -> np.ndarray | None:
        """Stop streams and return mixed 16kHz mono int16 audio."""
        self._active = False
        for st in (self._loop_stream, self._mic_stream):
            try:
                if st:
                    st.stop(); st.close()
            except Exception:
                pass
        self._loop_stream = self._mic_stream = None

        with self._lock:
            loop = np.concatenate(self._loop_frames) if self._loop_frames else None
            mic = np.concatenate(self._mic_frames) if self._mic_frames else None

        tracks = []
        if loop is not None and len(loop):
            mono = loop.mean(axis=1) if loop.ndim > 1 else loop
            tracks.append(_resample(mono.astype(np.float32), self._loop_sr, _WHISPER_SR))
        if mic is not None and len(mic):
            m = mic.mean(axis=1) if mic.ndim > 1 else mic
            tracks.append(m.astype(np.float32))
        if not tracks:
            return None

        n = max(len(t) for t in tracks)
        mixed = np.zeros(n, dtype=np.float32)
        for t in tracks:
            padded = np.zeros(n, dtype=np.float32)
            padded[: len(t)] = t
            mixed += padded
        if tracks:
            mixed /= len(tracks)
        np.clip(mixed, -1.0, 1.0, out=mixed)
        return (mixed * 32767).astype(np.int16)


def _resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to or len(x) == 0:
        return x
    n = int(round(len(x) * sr_to / sr_from))
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    return np.interp(
        np.linspace(0, len(x), n, endpoint=False), np.arange(len(x)), x
    ).astype(np.float32)


# ── Claude extraction ─────────────────────────────────────────
async def extract_meeting(transcript: str) -> dict:
    """Return {title, summary, action_items[]} from a transcript via Claude."""
    if not transcript.strip():
        return {"title": "Meeting", "summary": "(no speech captured)", "action_items": []}
    import anthropic

    prompt = (
        "You are given a raw meeting transcript. Return ONLY JSON with keys: "
        '{"title": short title, "summary": a concise structured summary, '
        '"action_items": [list of action item strings with owner if known]}. '
        "No markdown.\n\nTRANSCRIPT:\n" + transcript[:12000]
    )
    try:
        client = anthropic.AsyncAnthropic(api_key=cfg.ANTHROPIC_API_KEY)
        resp = await client.messages.create(
            model=cfg.CLAUDE_MODEL, max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1].lstrip("json").strip()
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
        return {
            "title": data.get("title", "Meeting"),
            "summary": data.get("summary", ""),
            "action_items": data.get("action_items", []),
        }
    except Exception as e:
        log.error(f"Meeting extraction failed: {e}")
        return {"title": "Meeting", "summary": transcript[:500], "action_items": []}


async def transcribe_and_store(audio: np.ndarray | None) -> dict:
    """Transcribe mixed audio, extract, store a Meeting row AND write a Markdown
    note so the capture actually shows up in the Notes panel. Returns its dict."""
    from audio.listener import get_listener
    from db.database import session_scope
    from db.models import Meeting

    transcript = ""
    if audio is not None and len(audio):
        transcript = await asyncio.to_thread(get_listener().transcribe, audio)

    duration_s = (len(audio) / _WHISPER_SR) if audio is not None else 0

    info = await extract_meeting(transcript)
    action_items_json = json.dumps(info["action_items"])
    with session_scope() as s:
        m = Meeting(
            title=info["title"], platform="local", status="done",
            ended_at=datetime.now(timezone.utc),
            transcript=transcript, summary=info["summary"], action_items=action_items_json,
        )
        s.add(m)
        s.flush()
        result = {"id": m.id, "title": m.title, "summary": m.summary,
                  "action_items": info["action_items"], "has_transcript": bool(transcript)}

    # Write the note file so it appears in the Notes panel immediately.
    try:
        note_name = _write_meeting_note(info, transcript, duration_s)
        result["note"] = note_name
    except Exception as e:
        log.error(f"Could not write meeting note: {e}")

    # Push the action points straight to the To-do screen as PENDING proposals the
    # user can Save or Delete — no manual "suggest" step. Then tell the UI to open
    # the Tasks panel so they're reviewed right away.
    try:
        import tasks_store
        n = 0
        for item in info["action_items"]:
            text = str(item).strip()
            if text and tasks_store.add_task(text, pending=True, source=f"Meeting: {info['title']}", category="business"):
                n += 1
        result["proposed_tasks"] = n
        if n:
            from events import bus
            await bus.emit({"type": "tasks_update", "open": True,
                            "reason": "meeting", "count": n, "title": info["title"]})
    except Exception as e:
        log.error(f"Could not propose meeting tasks: {e}")

    log.info(f"📝 Meeting stored: {result['title']} ({len(transcript)} transcript chars)")
    return result


def _write_meeting_note(info: dict, transcript: str, duration_s: float) -> str:
    """Save the captured meeting as a note. Cloud `notes` table (kind='meeting')
    when Supabase is on — so it syncs to Telegram — else a local Markdown file."""
    now = datetime.now()
    body_lines = [
        f"# {info['title']}",
        f"_Captured {now:%A, %d %b %Y at %H:%M} · {round(duration_s / 60, 1)} min_",
        "",
        "## Summary",
        info["summary"] or "_(no summary)_",
        "",
        "## Action items",
    ]
    if info["action_items"]:
        body_lines += [f"- [ ] {item}" for item in info["action_items"]]
    else:
        body_lines.append("_None captured._")
    body_lines += ["", "## Transcript"]
    if transcript.strip():
        body_lines.append(transcript.strip())
    else:
        body_lines.append(
            "_No speech was transcribed._ This usually means the meeting audio "
            "wasn't reaching the recorder: check that Windows isn't muting the "
            "output device, that the meeting app (Teams/Zoom) is actually playing "
            "through the default speakers, and that JARVIS has microphone access. "
            "The recorder mixes system audio (other people) with your mic; if both "
            "were silent or the loopback device was unavailable, nothing is captured."
        )
    body = "\n".join(body_lines)

    import notes_store, supabase_store
    if supabase_store.enabled():
        n = notes_store.create_note(info["title"] or "Meeting", body, kind="meeting")
        log.info(f"📝 Meeting note → cloud ({n.get('id')})")
        return n.get("name") or info["title"]

    # Local fallback: Markdown file with frontmatter.
    d = cfg.NOTES_DIR
    d.mkdir(parents=True, exist_ok=True)
    safe_title = "".join(c for c in info["title"] if c.isalnum() or c in " -_").strip() or "Meeting"
    fname = f"{now:%Y-%m-%d %H%M} {safe_title}"[:80].strip()
    path = d / f"{fname}.md"
    fm = ["---", "type: meeting", f"date: {now:%Y-%m-%d %H:%M}",
          f"duration_min: {round(duration_s / 60, 1)}", "---", ""]
    path.write_text("\n".join(fm) + body, encoding="utf-8")
    log.info(f"📝 Meeting note written → {path}")
    return path.stem


# module-level singleton
recorder = MeetingRecorder()
