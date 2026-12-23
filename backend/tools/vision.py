"""
JARVIS — Screen Vision Tool

Captures the screen using mss, returns base64 image.
When sent to Claude, the screenshot is provided as an image content block
so Claude's vision capabilities can analyze it.
"""

from __future__ import annotations

import logging

from tools import capture

log = logging.getLogger("jarvis.tools.vision")

# Max dimension to resize screenshots to (saves tokens)
MAX_DIMENSION = 800


async def take_screenshot() -> list[dict]:
    """
    Capture the primary monitor and return a Claude-compatible
    image content block (base64 JPEG by default, see JARVIS_SHOT_FORMAT).

    Returns a list with a single image block for Claude vision.
    """
    log.info("📸 Capturing screenshot...")
    img, _, _ = capture.grab()
    data = capture.encode(capture.downscale(img, MAX_DIMENSION))
    log.info(f"Screenshot captured: {len(data) / 1024:.0f} KB")
    return [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": capture.media_type(data),
                "data": capture.to_b64(data),
            },
        }
    ]
