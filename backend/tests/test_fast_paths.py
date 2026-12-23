"""Vision-free fast paths: open_url validation, play_youtube resolution + fallback."""

import httpx

from tools import fast_paths

_HTML = ('..."adSlotRenderer":{}..."videoRenderer":{"videoId":"abcDEF12345","thumbnail":{},'
         '"title":{"runs":[{"text":"Lofi \\u0026 chill \\"radio\\""}]}}...'
         '"videoRenderer":{"videoId":"zzzzzzzzzzz"')


def test_first_video_parses_id_and_title():
    assert fast_paths.first_video(_HTML) == ("abcDEF12345", 'Lofi & chill "radio"')
    assert fast_paths.first_video("<html>consent wall</html>") is None


def test_open_url_only_http(monkeypatch):
    opened = []
    monkeypatch.setattr(fast_paths.webbrowser, "open", lambda u, new=0: opened.append(u))
    assert "Refused" in fast_paths.open_url("javascript:alert(1)")
    assert "Refused" in fast_paths.open_url("file:///C:/Windows/System32")
    assert "Refused" in fast_paths.open_url("shell:startup")
    fast_paths.open_url("www.youtube.com")
    fast_paths.open_url("msteams:/l/chat/0/0?users=ana@htecgroup.com&message=hi")
    fast_paths.open_url("mailto:ana@x.com?subject=Hi")
    assert opened == ["https://www.youtube.com", "msteams:/l/chat/0/0?users=ana@htecgroup.com&message=hi",
                      "mailto:ana@x.com?subject=Hi"]


async def test_play_youtube_opens_first_result_or_falls_back(monkeypatch):
    opened = []
    monkeypatch.setattr(fast_paths.webbrowser, "open", lambda u, new=0: opened.append(u))
    pages = {"html": _HTML}

    async def fake_get(self, url, **kw):
        return httpx.Response(200, text=pages["html"])
    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)

    out = await fast_paths.play_youtube("lofi")
    assert opened[-1] == "https://www.youtube.com/watch?v=abcDEF12345" and "Playing" in out

    pages["html"] = "no results here"
    out = await fast_paths.play_youtube("lofi chill")
    assert opened[-1] == "https://www.youtube.com/results?search_query=lofi+chill" and "Click the first" in out
