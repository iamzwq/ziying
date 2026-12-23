import base64
import html
import json
import os
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

import httpx
import numpy as np
import win32crypt

from director import QWEN_VOICES, ProductionError, Script, _director_parts

# Words the voices misread. Qwen takes the pinyin; Edge TTS accepts no phoneme markup,
# so it is sent a homophone of the same length instead.
# (word, pinyin, homophone, script context in which the word takes that reading)
READINGS = [
    # The philosopher is lǎo zǐ; the slang "I" keeps its neutral tone.
    ("老子", "lao3 zi3", "老紫", r"道德经|道家|庄子|孔子|《老子》"),
    # 道德经 chapter 1 reads 徼 as jiào; Edge says jiǎo.
    ("观其徼", "guan1 qi2 jiao4", "观其叫", r"观其徼"),
]

QWEN_URL = "https://cn-beijing.maas.qianwenaiapi.com/api/v1/services/audio/tts/SpeechSynthesizer"
QWEN_MODEL = "qwen-audio-3.1-tts-plus"
QWEN_KEY = Path(os.environ["LOCALAPPDATA"]) / "Ziying" / "qwen.bin"
RATE = 24000


def readings(text):
    return [(word, pinyin, sound) for word, pinyin, sound, context in READINGS
            if word in text and re.search(context, text)]


def save_qwen_key(key: str):
    QWEN_KEY.parent.mkdir(parents=True, exist_ok=True)
    temp = QWEN_KEY.with_suffix(".tmp")
    temp.write_bytes(win32crypt.CryptProtectData(key.encode(), "Ziying", None, None, None, 1))
    temp.replace(QWEN_KEY)


def load_qwen_key():
    if not QWEN_KEY.exists():
        return None
    return win32crypt.CryptUnprotectData(QWEN_KEY.read_bytes(), None, None, None, 1)[1].decode()


def speak(script: Script, path: Path, key: str | None = None):
    if script.voice in QWEN_VOICES:
        return speak_qwen(script, path, key or load_qwen_key())

    # Keep the Edge networking stack out of the offline renderer. On Windows
    # loading it before Skia can crash the native module during import.
    import aiohttp
    import edge_tts

    narration = script.text
    for word, _, sound in readings(script.text):
        narration = narration.replace(word, sound)
    voice = edge_tts.Communicate(
        narration, f"zh-CN-{script.voice}Neural", rate=f"{script.rate:+d}%",
        boundary="WordBoundary", receive_timeout=40,
    )
    words, cursor = [], 0
    try:
        with path.open("wb") as audio:
            for event in voice.stream_sync():
                if event["type"] == "audio":
                    audio.write(event["data"])
                elif event["type"] == "WordBoundary":
                    word = html.unescape(event["text"])
                    at = narration.find(word, cursor)
                    if at >= 0:
                        # Homophones have the same length, so the original sits at the same place.
                        word, cursor = script.text[at:at+len(word)], at + len(word)
                    words.append((word, event["offset"] / 1e7, event["duration"] / 1e7))
    except (TimeoutError, aiohttp.ClientError, edge_tts.exceptions.EdgeTTSException) as exc:
        raise ProductionError("Edge TTS 配音失败，请检查网络后重试。") from exc
    if not words or not path.stat().st_size:
        raise ProductionError("配音没有返回有效音频或词级时间戳。")
    duration = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", str(path),
    ]))
    return words, duration


def speak_qwen(script: Script, path: Path, key: str | None):
    if not key:
        raise ProductionError("请先在模型设置中填写千问配音 API Key。")
    fixes = [{word: pinyin} for word, pinyin, _ in readings(script.text)]
    pcm, words = bytearray(), []
    # Short requests stay within the service limit; raw PCM joins them without gaps.
    for part in _director_parts(script.text):
        if not re.search(r"\w", part):
            continue
        offset = len(pcm) / (2 * RATE)
        request = {"text": part, "voice": script.voice, "format": "pcm", "sample_rate": RATE,
                   "rate": 1 + script.rate / 100, "word_timestamp_enabled": True}
        if fixes:
            request["hot_fix"] = {"pronunciation": fixes}
        audio, items = _qwen_request(request, key)
        pcm += audio
        words += [(word, offset + start, length) for word, start, length in _segment(part, items)] if items else []
    if not words or not pcm:
        raise ProductionError("配音没有返回有效音频或字级时间戳。")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1",
                    "-i", "pipe:0", str(path)], input=bytes(pcm), check=True)
    return words, len(pcm) / (2 * RATE)


def _qwen_request(request, key):
    """PCM audio and the timed characters of one streamed synthesis."""
    pcm, timed = bytearray(), {}
    try:
        with httpx.stream(
            "POST", QWEN_URL, json={"model": QWEN_MODEL, "input": request},
            headers={"Authorization": "Bearer " + key, "X-DashScope-SSE": "enable"},
            timeout=httpx.Timeout(120, connect=10),
        ) as response:
            if response.status_code != 200:
                raise ProductionError(f"千问配音返回 HTTP {response.status_code}，请检查 API Key 和额度。")
            for line in response.iter_lines():
                if not line.startswith("data:"):
                    continue
                event = json.loads(line[5:])
                if "output" not in event:
                    raise ProductionError(f"千问配音失败（{event.get('code', '未知错误')}），请稍后重试。")
                output = event["output"]
                pcm += base64.b64decode((output.get("audio") or {}).get("data") or "")
                sentence = output.get("sentence") or {}
                # A character may be repeated by later events of its sentence.
                for item in sentence.get("words") or []:
                    timed[sentence.get("index", 0), item["begin_index"]] = (
                        item["text"], item["begin_time"] / 1000, item["end_time"] / 1000)
    except httpx.HTTPError as exc:
        raise ProductionError("连接千问配音失败或超时，请检查网络后重试。") from exc
    except (ValueError, KeyError, TypeError) as exc:
        raise ProductionError("千问配音返回格式异常。") from exc
    return pcm, [timed[position] for position in sorted(timed)]


def _segment(text, items):
    """Time whole words of the script, so captions never wrap inside one."""
    import rjieba

    timed, fixed = [], []
    for item, start, end in items:
        # Words with a pinyin fix come back as syllables such as [l][ǎo], not as characters.
        if "[" in item:
            fixed.append((start, end))
        found = letters(re.sub(r"\[[^\]]*\]", "", item))
        step = (end - start) / max(1, len(found))
        timed += [(c, start + step*i, start + step*(i+1)) for i, c in enumerate(found)]
    source = letters(text)
    spans = [None] * len(source)
    matcher = SequenceMatcher(None, source, "".join(c for c, *_ in timed), autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        spans[a:a+size] = [(start, end) for _, start, end in timed[b:b+size]]
    first = 0
    while None in spans:
        first = spans.index(None, first)
        last = next((i for i in range(first, len(spans)) if spans[i]), len(spans))
        low = spans[first-1][1] if first else items[0][1]
        high = spans[last][0] if last < len(spans) else items[-1][2]
        syllables = [(start, end) for start, end in fixed if low <= start and end <= high]
        if syllables:
            low, high = syllables[0][0], syllables[-1][1]
        step = (high - low) / (last - first)
        spans[first:last] = [(low + step*i, low + step*(i+1)) for i in range(last - first)]
    words, position = [], 0
    for token in rjieba.cut(text):
        word = "".join(re.findall(r"\w", token))
        if word:
            span = spans[position:position+len(word)]
            words.append((word, span[0][0], span[-1][1] - span[0][0]))
            position += len(word)
    return words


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
