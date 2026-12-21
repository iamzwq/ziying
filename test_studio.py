import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

import app
from director import Plan, ProductionError, Settings, direct, rehearsal
from render import FPS, camera, layout
from sample import SAMPLE
from speech import align


class DirectionTests(unittest.TestCase):
    def test_plan_preserves_breaks_and_rejects_rewrites(self):
        shots = SAMPLE.shots[:2]
        text = "\n".join(s.segment for s in shots)
        config = Settings(base="https://example.com/v1", model="test", key="test-only")
        plan = Plan(shots=shots)
        with patch.object(Settings, "chat", return_value=f"```json\n{plan.model_dump_json()}\n```"):
            result = direct(text, config)
            self.assertEqual("".join(s.segment for s in result.shots), text)
            with self.assertRaises(ProductionError):
                direct(text.replace("停止", "拒绝"), config)

    def test_timing_preserves_pause_after_spoken_number(self):
        first = SAMPLE.shots[0].model_copy(update={"segment": "第2次行动。", "focus": "行动"})
        last = SAMPLE.shots[-1]
        plan = Plan(shots=[first, last])
        words = [("第二次", .1, .6), ("行动", .9, .5), ("行动", 2.5, .5), ("才是最好的答案", 3.2, 1)]
        cues = align(plan, words, 4.6)
        self.assertEqual([c["accent"] for c in cues], [.9, 2.5])
        nodes = layout(plan, cues, 4.6)
        positions = [camera(nodes, [.1, 2.5], t) for t in [1.8, 2.4, 3.1]]
        self.assertLess(positions[0][1], positions[1][1])
        self.assertLess(positions[1][1], positions[2][1])
        self.assertLess(positions[1][2], positions[2][2])

    def test_rehearsal_preserves_unpunctuated_and_short_phrases(self):
        for text in ["因为坚持，所以改变。", "笔记"*300, "一、\n先行动，再思考！"]:
            plan = rehearsal(text)
            self.assertEqual("".join(s.segment for s in plan.shots), text)
            self.assertTrue(all(s.focus in s.segment for s in plan.shots))


class ServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.enterContext(patch.multiple(app, CONFIG=self.root / "settings.bin",
                                        OUTPUT=self.root / "videos", active=None))
        self.client = self.enterContext(TestClient(app.app, base_url="http://localhost",
                                                  headers={"X-Ziying": "studio"}))
        self.config = {"base": "http://localhost:9999/v1", "model": "demo", "key": "test-only-key"}

    def test_config_is_write_only_and_bound_to_endpoint(self):
        saved = self.client.post("/api/settings", json=self.config)
        self.assertEqual(saved.status_code, 200)
        self.assertNotIn(self.config["key"].encode(), app.CONFIG.read_bytes())
        self.assertNotIn("key", saved.json())
        self.assertNotIn("key", self.client.get("/api/settings").json())
        changed = dict(self.config, key="", base="https://example.com/v1")
        self.assertEqual(self.client.post("/api/settings/test", json=changed).status_code, 400)
        with patch("director.httpx.post", return_value=httpx.Response(401, text=self.config["key"])):
            rejected = self.client.post("/api/settings/test", json=dict(self.config, key=""))
            self.assertNotIn(self.config["key"], rejected.text)
            self.assertIn("401", rejected.text)

    @unittest.skipUnless(os.getenv("ZIYING_LIVE_TTS") == "1", "requires Edge TTS and FFmpeg")
    def test_full_job_with_model_fixture_and_real_voice(self):
        plan = Plan(shots=SAMPLE.shots[:2])
        text = "".join(s.segment for s in plan.shots)
        response = httpx.Response(200, json={"choices": [{"message": {"content": plan.model_dump_json()}}]})
        with patch("director.httpx.post", return_value=response) as model:
            self.assertEqual(self.client.post("/api/settings/test", json=self.config).status_code, 200)
            self.client.post("/api/settings", json=self.config).raise_for_status()
            started = self.client.post("/api/jobs", json={"text": text, "rate": 15})
            started.raise_for_status()
            self.assertEqual(self.client.post("/api/jobs", json={"text": text}).status_code, 409)
            for _ in range(300):
                job = self.client.get("/api/jobs/current").json()
                if job["status"] != "running":
                    break
                time.sleep(.3)
            self.assertEqual(job["status"], "done", job)
            self.assertEqual(model.call_args.args[0], self.config["base"]+"/chat/completions")
            self.assertEqual(model.call_args.kwargs["json"]["messages"][-1]["content"], text)
        result = self.client.get("/api/works").json()[0]
        self.assertEqual(result["count"], 2)
        uid = result["id"]
        media = self.client.get(f"/api/works/{uid}/video", headers={"Range": "bytes=0-127"})
        self.assertEqual(media.status_code, 206)
        self.assertIn(b"ftyp", media.content)
        with patch("app.subprocess.Popen") as explorer:
            self.client.post(f"/api/works/{uid}/reveal", json={}).raise_for_status()
            self.assertIn(str(app.OUTPUT / uid / "video.mp4"), explorer.call_args.args[0])
        streams = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json",
            str(app.OUTPUT / uid / "video.mp4")
        ]))["streams"]
        video, audio = streams
        self.assertEqual((video["width"], video["height"], video["codec_name"], audio["codec_name"]),
                         (1080, 1920, "h264", "aac"))
        self.assertLess(abs(float(video["duration"])-float(audio["duration"])), 1/FPS)


if __name__ == "__main__":
    unittest.main()
