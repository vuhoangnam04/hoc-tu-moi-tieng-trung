"""Cached Chinese pronunciation TTS helper (edge-tts primary, gTTS fallback)."""

from __future__ import annotations

import asyncio
import hashlib
import re
from pathlib import Path

TTS_CACHE_DIR = Path(__file__).resolve().parent.parent / "data" / "tts_cache"
DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural"


def _clean_for_speech(text: str) -> str:
    # Take primary form before slash for cleaner pronunciation (e.g. "星期日/天" -> "星期日")
    s = re.sub(r"\s*[（(][^）)]*[）)]", "", text or "").strip()
    if "/" in s:
        s = s.split("/")[0].strip()
    return s


def synthesize_chinese(text: str, voice: str = DEFAULT_VOICE) -> Path:
    spoken = _clean_for_speech(text)
    if not spoken:
        raise ValueError("Empty text for TTS")

    TTS_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{voice}|{spoken}".encode("utf-8")).hexdigest()[:20]
    mp3_path = TTS_CACHE_DIR / f"{key}.mp3"
    if mp3_path.exists() and mp3_path.stat().st_size > 200:
        return mp3_path

    # 1. Try edge-tts (natural Mandarin neural voice)
    try:
        import edge_tts

        async def _run():
            comm = edge_tts.Communicate(text=spoken, voice=voice, rate="-8%")
            await comm.save(str(mp3_path))

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_run())
        finally:
            loop.close()
        if mp3_path.exists() and mp3_path.stat().st_size > 200:
            return mp3_path
    except Exception:
        if mp3_path.exists():
            try:
                mp3_path.unlink()
            except Exception:
                pass

    # 2. Fallback: gTTS
    from gtts import gTTS

    tts = gTTS(text=spoken, lang="zh-CN", slow=False)
    tts.save(str(mp3_path))
    return mp3_path
