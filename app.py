import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from uuid import UUID, uuid4

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from director import QWEN_VOICES, ProductionError, Script, Settings, direct, headline, rehearsal
from render import Scene, render
import speech
from speech import load_qwen_key, save_qwen_key, speak
import theater

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
OUTPUT = ROOT / "outputs"
CONFIG = Path(os.environ["LOCALAPPDATA"]) / "Ziying" / "settings.bin"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
lock = threading.Lock()
settings_lock = threading.Lock()
sample_lock = threading.Lock()
active = None
log = logging.getLogger("uvicorn.error")


class QwenKey(BaseModel):
    key: str = Field(min_length=1, max_length=512, pattern=r"^[!-~]+$")


def error(message, status=400):
    return JSONResponse({"error": message}, status_code=status)


@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.method not in ("GET", "HEAD"):
        if (request.headers.get("x-ziying") != "studio"
                or request.headers.get("origin", str(request.base_url).rstrip("/")) != str(request.base_url).rstrip("/")):
            return error("请从本地创作台发起操作。", 403)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    # Pages and scripts must be revalidated, or the browser keeps running an outdated studio.
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    if request.url.path == "/api/settings/qwen":
        return error("请填写有效的千问 API Key。")
    if request.url.path.startswith("/api/settings"):
        return error("请填写有效模型名和 HTTPS 接口地址（本机支持 HTTP），检查密钥格式。")
    return error("请检查文案与参数，文案需包含文字或数字。")


@app.exception_handler(ProductionError)
async def expected(request, exc):
    return error(str(exc))


@app.get("/api/settings")
def get_settings():
    config = Settings.load(CONFIG)
    if not config:
        return {"configured": False}
    return {"configured": True, "base": config.base, "model": config.model}


@app.post("/api/settings/test")
def test_settings(config: Settings):
    config.with_key(Settings.load(CONFIG)).chat("只回复 OK。", "连接测试")
    return {"ok": True}


@app.post("/api/settings")
def save_settings(config: Settings):
    with settings_lock:
        config.with_key(Settings.load(CONFIG)).save(CONFIG)
    return get_settings()


@app.get("/api/settings/qwen")
def get_qwen():
    return {"configured": load_qwen_key() is not None}


@app.post("/api/settings/qwen")
def save_qwen(config: QwenKey):
    key = config.key
    # Synthesizing two characters proves the key works before it replaces the saved one.
    with tempfile.TemporaryDirectory() as folder:
        speak(Script(text="你好", voice=QWEN_VOICES[0], ai=False), Path(folder) / "test.mp3", key)
    save_qwen_key(key)
    return get_qwen()


@app.get("/api/voices/{voice}/sample")
def voice_sample(voice: str):
    if voice not in QWEN_VOICES:
        return error("没有这个音色的试听。", 404)
    sample = speech.QWEN_KEY.with_name(f"sample-{voice}.mp3")
    with sample_lock:
        if not sample.is_file():
            temp = sample.with_name(f"sample-{voice}.tmp.mp3")
            speak(Script(text="你好，听听我的声音，让文字动起来。", voice=voice, ai=False), temp)
            temp.replace(sample)
    return FileResponse(sample, media_type="audio/mpeg")


def update(**fields):
    with lock:
        active.update(fields)


def new_folder(root, title):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", title).strip(" .") or "未命名"
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name, re.IGNORECASE):
        name = "_" + name
    folder, number = root / name, 1
    while True:
        try:
            folder.mkdir(parents=True)
            return folder
        except FileExistsError:
            number += 1
            folder = root / f"{name} ({number})"


def work_folder(uid: UUID):
    # Folders are named after titles, so a work is found by the id it recorded.
    for path in OUTPUT.glob("*/result.json"):
        if json.loads(path.read_text("utf8"))["id"] == uid.hex:
            return path.parent
    raise ProductionError("找不到成片，文件可能已被移动。")


def produce(script, config, folder):
    uid = folder.name
    try:
        acting = script.style == "theater"
        choosing = "AI 导演正在设计分镜" if acting else "AI 正在挑选重点词"
        update(stage=choosing if config else "正在按规则拆分文案", progress=6)
        if acting:
            plan = theater.direct(script.text, config) if config else theater.rules(script.text)
        else:
            plan = direct(script.text, config) if config else rehearsal(script.text)
        if not script.title:
            update(stage="正在拟定封面标题", progress=20)
        title = script.title or headline(script.text, config)
        update(stage="正在生成中文配音", progress=23)
        folder = new_folder(folder.parent, title)
        audio = folder / "voice.mp3"
        words, duration = speak(script, audio)
        storyboard = {"plan": plan.model_dump(), "duration": duration, "title": title,
                      "style": script.style, "script": script.text, "words": words}
        if acting:
            update(stage="正在编排角色动作与音效", progress=36)
            scene = theater.Stage(plan, words, duration, title)
            soundtrack = folder / "mix.wav"
            theater.soundtrack(audio, *scene.sounds(), soundtrack)
        else:
            update(stage="正在排版大字幕与标注", progress=36)
            scene = Scene(plan, script.text, words, duration, script.style, title)
            soundtrack = audio
        scene.save_cover(folder / "cover.png")
        (folder / "storyboard.json").write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), "utf8")
        temp = folder / "rendering.mp4"
        label = "正在渲染动画" if acting else "正在渲染大字幕"
        render(scene, soundtrack, temp, duration, lambda p: update(stage=label, progress=40+int(p*58)))
        update(stage="正在导出 MP4", progress=99)
        temp.replace(folder / "video.mp4")
        result = {"id": uid, "script": script.model_dump(), "duration": duration, "title": title,
                  "created": datetime.now().isoformat(timespec="seconds"), "count": len(scene.nodes)}
        (folder / "result.tmp").write_text(json.dumps(result, ensure_ascii=False), "utf8")
        (folder / "result.tmp").replace(folder / "result.json")
        update(status="done", progress=100, stage="视频已生成", result=result)
    except ProductionError as exc:
        update(status="failed", stage=str(exc))
    except FileNotFoundError:
        log.exception("Missing media program or file")
        update(status="failed", stage="缺少运行文件，请检查 FFmpeg 和 FFprobe 是否可用。")
    except Exception as exc:
        # The background worker has no HTTP exception handler. Never return provider data.
        log.error("Generation %s failed: %s\n%s", folder.name, type(exc).__name__,
                  "".join(traceback.format_tb(exc.__traceback__)))
        message = "无法排版特殊字符，请去除表情符号后重试。" if str(exc) == "Unsupported glyph" else (
            f"制作失败（{type(exc).__name__}），请检查文案、字体和磁盘空间后重试。"
        )
        update(status="failed", stage=message)


@app.post("/api/jobs")
def generate(script: Script):
    global active
    config = Settings.load(CONFIG) if script.ai else None
    if script.ai and not config:
        raise ProductionError("请先在模型设置中配置 AI 导演。")
    if script.voice in QWEN_VOICES and not load_qwen_key():
        raise ProductionError("请先在模型设置中填写千问配音 API Key。")
    with lock:
        if active and active["status"] == "running":
            return error("已有视频正在生成，请等待完成。", 409)
        uid = uuid4().hex
        active = {"id": uid, "status": "running", "stage": "准备创作", "progress": 1,
                  "script": script.model_dump()}
        threading.Thread(target=produce, args=(script, config, OUTPUT / uid)).start()
        return active.copy()


@app.get("/api/jobs/current")
def current():
    with lock:
        return active.copy() if active else None


@app.get("/api/works")
def works():
    results = []
    for path in OUTPUT.glob("*/result.json"):
        if path.with_name("video.mp4").is_file():
            results.append(json.loads(path.read_text("utf8")))
    return sorted(results, key=lambda item: item["created"], reverse=True)


def movie(uid: UUID):
    video = work_folder(uid) / "video.mp4"
    if not video.is_file():
        raise ProductionError("找不到成片，文件可能已被移动。")
    return video


@app.get("/api/works/{uid}/video")
def video(uid: UUID):
    return FileResponse(movie(uid), media_type="video/mp4")


@app.get("/api/works/{uid}/cover")
def cover(uid: UUID):
    path = work_folder(uid) / "cover.png"
    if not path.is_file():
        return error("该作品没有封面图。", 404)
    return FileResponse(path, media_type="image/png")


@app.post("/api/works/{uid}/reveal")
def reveal(uid: UUID):
    path = movie(uid)
    subprocess.Popen(f'explorer.exe /select,"{path}"', executable=str(Path(os.environ["WINDIR"]) / "explorer.exe"))
    return {"ok": True}


@app.post("/api/works/{uid}/delete")
def delete(uid: UUID):
    with lock:
        if active and active["id"] == uid.hex and active["status"] == "running":
            return error("该作品正在生成，请等待完成。", 409)
    folder = movie(uid).parent
    trash = OUTPUT / f"{uid.hex}.deleting"
    # Windows refuses to rename a folder with open files, so a busy work is left intact
    # rather than half deleted. The retries cover a preview stream that is still closing.
    for attempt in range(10):
        try:
            folder.rename(trash)
            break
        except PermissionError:
            if attempt == 9:
                return error("文件正在被使用，请关闭播放器或预览页面后重试。", 409)
            time.sleep(.2)
    shutil.rmtree(trash)
    return {"ok": True}


@app.get("/settings")
@app.get("/library")
@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


app.mount("/static", StaticFiles(directory=WEB))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8080, proxy_headers=False)
