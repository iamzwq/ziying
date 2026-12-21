import html
import re
import subprocess
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

from director import Plan, ProductionError, Script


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


def caption_lines(text):
    # Keep punctuation with its phrase even across a hard wrap.
    lines = []
    for phrase in re.findall(r".+?(?:[，。？！；、：,;!?\n]+[”’」』）]*|$)", text, re.S):
        while len(phrase) > 16:
            cut = min(16, (len(phrase)+1)//2)
            while cut > 1 and phrase[cut] in "，。？！；、：,;!?”’」』）\n":
                cut -= 1
            lines.append(phrase[:cut])
            phrase = phrase[cut:]
        if (lines and len(lines[-1])+len(phrase) <= 16
                and not lines[-1].endswith(("。", "！", "？", "\n"))
                and not phrase.startswith(("而是", "但是", "然而", "所以", "因此"))):
            lines[-1] += phrase
        else:
            lines.append(phrase)
    return lines


def align(plan: Plan, words, duration: float):
    text = "".join(s.segment for s in plan.shots)
    source = letters(text)
    spoken, times = [], []
    for word, offset, length in words:
        chars = letters(word)
        spoken.extend(chars)
        times.extend(offset + length * i / len(chars) for i in range(len(chars)))
    # Pronounced numbers and abbreviations may differ from the script. Interpolate
    # only the unmatched characters between measured word boundaries.
    transcript = "".join(spoken)
    timeline = times
    if source != transcript:
        anchors = {0: words[0][1], len(source): duration}
        for a, b, size in SequenceMatcher(None, source, transcript, autojunk=False).get_matching_blocks():
            for i in range(size):
                anchors[a + i] = times[b + i]
        positions = sorted(anchors)
        timeline = np.interp(range(len(source)), positions, [anchors[p] for p in positions])
    cues = []
    index = 0
    for shot in plan.shots:
        before = shot.segment[:shot.segment.index(shot.focus)]
        focus = index + len(letters(before))
        cues.append({"start": float(timeline[index]), "accent": float(timeline[focus])})
        index += len(letters(shot.segment))
    if any(c["start"] >= end for c, end in zip(cues, [s["start"] for s in cues[1:]] + [duration])):
        raise ProductionError("语音时间戳异常，无法对齐分镜，请重试。")
    captions = []
    index = 0
    for line in caption_lines(text):
        if not letters(line):
            if captions and line.strip():
                captions[-1]["lines"][-1] += line
            continue
        start = float(timeline[index])
        if captions and len(captions[-1]["lines"]) == 1 and (
                start - captions[-1]["start"] < 1.2 or duration-start < 1):
            captions[-1]["lines"].append(line)
        else:
            captions.append({"start": start, "lines": [line]})
        index += len(letters(line))
    return cues, captions
