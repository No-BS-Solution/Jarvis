"""
JARVIS — Configuration
Loads environment variables and exposes typed config.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Walk up to find .env at project root
_root = Path(__file__).resolve().parent.parent
load_dotenv(_root / ".env")


class Config:
    # ── API Keys ──────────────────────────────────────────────
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    FISH_AUDIO_API_KEY: str = os.getenv("FISH_AUDIO_API_KEY", "")
    FISH_AUDIO_VOICE_ID: str = os.getenv("FISH_AUDIO_VOICE_ID", "")

    # ── Telegram ──────────────────────────────────────────────
    TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

    # ── Email (IMAP, read-only, local) ────────────────────────
    IMAP_HOST: str = os.getenv("JARVIS_IMAP_HOST", "imap.gmail.com")
    IMAP_USER: str = os.getenv("JARVIS_IMAP_USER", "")
    IMAP_PASSWORD: str = os.getenv("JARVIS_IMAP_PASSWORD", "")

    @property
    def EMAIL_ACCOUNTS(self) -> list[dict]:
        """All configured mailboxes. Reads JARVIS_EMAIL_ACCOUNTS (JSON list of
        {label, host, user, password}) plus the single IMAP_* vars as 'Primary'."""
        import json as _json
        accts: list[dict] = []
        raw = os.getenv("JARVIS_EMAIL_ACCOUNTS", "").strip()
        if raw:
            try:
                accts = _json.loads(raw)
            except Exception:
                accts = []
        if self.IMAP_USER and self.IMAP_PASSWORD:
            accts = [{"label": "Primary", "host": self.IMAP_HOST,
                      "user": self.IMAP_USER, "password": self.IMAP_PASSWORD}] + accts
        return accts

    # ── Flow app integration (meetings live in Flow's local SQLite) ──
    FLOW_DB: str = os.getenv(
        "JARVIS_FLOW_DB",
        str(Path(os.getenv("APPDATA", str(Path.home()))) / "Flow" / "flow.db"),
    )

    # ── User ──────────────────────────────────────────────────
    USERNAME: str = os.getenv("JARVIS_USERNAME", "User")
    NOTES_DIR: Path = Path(os.getenv("JARVIS_NOTES_DIR", "~/Notes")).expanduser()

    # ── Location ──────────────────────────────────────────────
    LOCATION: str = os.getenv("JARVIS_LOCATION", "Belgrade, Serbia")
    LATITUDE: float = float(os.getenv("JARVIS_LATITUDE", "44.8176"))
    LONGITUDE: float = float(os.getenv("JARVIS_LONGITUDE", "20.4633"))

    # ── Whisper ───────────────────────────────────────────────
    WHISPER_MODEL: str = os.getenv("WHISPER_MODEL", "small")

    # ── Claude ────────────────────────────────────────────────
    # Sonnet 4.6 (env-overridable): far more reliable at tool use / following
    # routing rules than Haiku for agentic desktop+browser tasks. Set
    # CLAUDE_MODEL in .env to override (e.g. claude-haiku-4-5-20251001 for cheap).
    CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")
    CLAUDE_MAX_TOKENS: int = 4096

    # ── Desktop control speed (each toggle: "1" on, "0" off) ──
    # Direct clicks + clipboard-paste typing instead of Bezier moves / ~60wpm typing.
    FAST_INPUT: bool = os.getenv("JARVIS_FAST_INPUT", "1") == "1"
    # Screenshot pipeline: capture backend (auto = dxcam if installed, else mss),
    # and what we send the model (jpeg|png, longest side, JPEG quality).
    CAPTURE_BACKEND: str = os.getenv("JARVIS_CAPTURE_BACKEND", "auto").lower()
    SHOT_FORMAT: str = os.getenv("JARVIS_SHOT_FORMAT", "jpeg").lower()
    SHOT_MAX_SIDE: int = int(os.getenv("JARVIS_SHOT_MAX_SIDE", "1280"))
    SHOT_JPEG_QUALITY: int = int(os.getenv("JARVIS_SHOT_JPEG_QUALITY", "70"))
    # After click/type/hotkey/scroll, wait until the screen stops changing (max
    # SETTLE_TIMEOUT s; give up early after SETTLE_QUIET s with no change at all).
    SETTLE: bool = os.getenv("JARVIS_SETTLE", "1") == "1"
    SETTLE_TIMEOUT: float = float(os.getenv("JARVIS_SETTLE_TIMEOUT", "2.0"))
    SETTLE_QUIET: float = float(os.getenv("JARVIS_SETTLE_QUIET", "0.15"))
    # Cheap GUI loop: after a batch of plain desktop actions, the next step runs on
    # router.pick("gui_step") (Haiku; override CLAUDE_MODEL_GUI_STEP). Escalate to
    # router.pick("agentic") (override CLAUDE_MODEL_AGENTIC) for the rest of the turn
    # after GUI_ESCALATE_AFTER consecutive failed GUI actions or a ToolGuard nudge.
    GUI_FAST_LOOP: bool = os.getenv("JARVIS_GUI_FAST_LOOP", "1") == "1"
    GUI_ESCALATE_AFTER: int = int(os.getenv("JARVIS_GUI_ESCALATE_AFTER", "2"))
    # Vision-free tools for common tasks: play_youtube, open_url.
    FAST_PATHS: bool = os.getenv("JARVIS_FAST_PATHS", "1") == "1"
    # Who answers "where is this element?" for the vision fallbacks: gemini | claude
    # (claude uses router.pick("vision"); override with CLAUDE_MODEL_VISION).
    VISION_PROVIDER: str = os.getenv("JARVIS_VISION_PROVIDER", "gemini").lower()
    # Keep per-step context small: drop the agenda/email playbooks from the system
    # prompt unless the conversation is about the day/calendar/email, and replace
    # stale screen-state tool output (old ui_inspect lists…) with a stub.
    LEAN_CONTEXT: bool = os.getenv("JARVIS_LEAN_CONTEXT", "1") == "1"
    # Record a request's safe tool sequence and replay it next time without a
    # model call per step (routines.py).
    ROUTINES: bool = os.getenv("JARVIS_ROUTINES", "1") == "1"
    # Microsoft 365 direct access (Graph): Azure app client id; empty = feature off.
    GRAPH_CLIENT_ID: str = os.getenv("JARVIS_GRAPH_CLIENT_ID", "")
    # Global emergency-stop hotkey (Windows): cancels the running task and all input.
    ESTOP: bool = os.getenv("JARVIS_ESTOP", "1") == "1"
    ESTOP_HOTKEY: str = os.getenv("JARVIS_ESTOP_HOTKEY", "ctrl+alt+shift+q")

    # ── Gemini ────────────────────────────────────────────────
    GEMINI_MODEL: str = "gemini-2.0-flash"
    GEMINI_MAX_TOKENS: int = 4096

    # ── Server ────────────────────────────────────────────────
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # ── Fish Audio TTS ────────────────────────────────────────
    FISH_AUDIO_BASE_URL: str = "https://api.fish.audio/v1/tts"

    # ── Dangerous commands that need confirmation ─────────────
    DANGEROUS_COMMANDS: list[str] = [
        "rm ", "rmdir", "mkfs", "dd ", "format",
        "del ", "shutdown", "reboot", "kill ",
        "sudo rm", "chmod 777", "> /dev/",
    ]

    # ── Screen Watcher Auto-Approve Rules ──────────────────────────
    AUTO_CLICK_RULES = [
        {
            "watch": "Allow button in VS Code",
            "method": "template",          # use saved template
            "template": "vscode-allow",
            "action": "click",
            "confirm": False               # click without asking
        },
        {
            "watch": "OK button any app",
            "method": "text",
            "search_text": "OK",
            "action": "click",
            "confirm": False
        },
        {
            "watch": "Delete confirmation",
            "method": "text", 
            "search_text": "Delete",
            "action": "notify",            # never auto-click, always ask
            "confirm": True
        },
    ]

    # ── Audio ───────────────────────────────────────────────────
    # See available voices by running `say -v '?'` in your terminal
    MACOS_VOICE: str = os.getenv("JARVIS_MACOS_VOICE", "Daniel")

    @classmethod
    def validate(cls) -> list[str]:
        """Return list of missing required keys."""
        missing = []
        if not cls.ANTHROPIC_API_KEY:
            missing.append("ANTHROPIC_API_KEY")
        return missing

    @property
    def LOG_LEVEL(self):
        return os.environ.get("LOG_LEVEL", "INFO").upper()

    @property
    def AUTO_CLICK_RULES(self):
        return globals().get("AUTO_CLICK_RULES", [])


cfg = Config()
