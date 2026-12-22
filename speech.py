import html
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from director import ProductionError, Script


def speak(script: Script, path: Path):
    # Keep the Edge networking stack out of the offline renderer. On Windows
    # loading it before Skia can crash the native module during import.
    import aiohttp
    import edge_tts

    voice = edge_tts.Communicate(
        script.text, f"zh-CN-{script.voice}Neural", rate=f"{script.rate:+d}%",
        boundary="WordBoundary", receive_timeout=40,
    )
    words = []
    try:
        with path.open("wb") as audio:
            for event in voice.stream_sync():
                if event["type"] == "audio":
                    audio.write(event["data"])
                elif event["type"] == "WordBoundary":
                    words.append((html.unescape(event["text"]), event["offset"] / 1e7,
                                  event["duration"] / 1e7))
    except (TimeoutError, aiohttp.ClientError, edge_tts.exceptions.EdgeTTSException) as exc:
        raise ProductionError("Edge TTS 配音失败，请检查网络后重试。") from exc
    if not words or not path.stat().st_size:
        raise ProductionError("配音没有返回有效音频或词级时间戳。")
    duration = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", str(path),
    ]))
    return words, duration


def letters(text):
    return "".join(re.findall(r"\w", text.lower()))


def timeline(text, words, duration: float):
    """Spoken time of every letter and digit in the script."""
    source = letters(text)
    spoken, times = [], []
    for word, offset, length in words:
        chars = letters(word)
        spoken.extend(chars)
        times.extend(offset + length * i / len(chars) for i in range(len(chars)))
    # Pronounced numbers and abbreviations may differ from the script. Interpolate
    # only the unmatched characters between measured word boundaries.
    transcript = "".join(spoken)
    if source == transcript:
        return times
    anchors = {0: words[0][1], len(source): duration}
    for a, b, size in SequenceMatcher(None, source, transcript, autojunk=False).get_matching_blocks():
        for i in range(size):
            anchors[a + i] = times[b + i]
    positions = sorted(anchors)
    return np.interp(range(len(source)), positions, [anchors[p] for p in positions])
