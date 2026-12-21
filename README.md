# 字映 · AI 动态口播

单用户本机 Web 应用。浏览器负责输入和预览，FastAPI 服务负责编排、配音、绘制和编码。输出为 9:16、1080×1920、30 fps 的 H.264/AAC MP4。

## 运行

在 Windows 10/11 上安装 `uv` 和带 `libx264`、`aac` 的 FFmpeg，确保 `ffmpeg`、`ffprobe` 在 PATH。需要本机字体 `msyh.ttc`、`msyhbd.ttc`、`simkai.ttf`、`STXINGKA.TTF`、`STZHONGS.TTF`（后两种为华文行楷、中宋）。不分发字体，商用发布请确认字体和语音授权。

双击 [start.cmd](./start.cmd) 或在项目目录运行：

```powershell
uv sync --frozen --python 3.12
.\.venv\Scripts\python.exe app.py
```

打开 <http://127.0.0.1:8765/>，关闭启动窗口或按 Ctrl+C 停止服务。一次只制作一条视频；生成中刷新创作台可继续查看进度。关闭服务会中断未完成的任务。

1. 在「模型设置」填写 API Base URL（如 `https://api.openai.com/v1`）、API Key、Model，测试连接并保存。使用支持 JSON 文本输出的 Chat Completions 模型，地址会自动追加 `/chat/completions`。除本机接口外只允许 HTTPS。
2. 返回创作台，确认显示「AI 导演已启用」。未配置时，「规则体验」只按本地规则分镜，不调用模型；模型失败时不会静默改用规则。预览区的示例是手工编排的分镜，使用同一配音和渲染管线。
3. 输入文案，选声音、语速、风格，点击生成。文案不设总字数上限；长稿会分批生成 AI 分镜，再按原文顺序合成一条视频。长稿可能产生多次模型调用，配音与渲染耗时、磁盘占用也会增加。避免字体不支持的表情。作品库可回看、下载、定位及重新生成。

## 镜头与字幕

- 上方画布只排关键词、手绘标记和插图，不再显示关键词前后的句子。对比和并列观点可以在同一个镜头依次强调。
- 底部字幕直接取自完整原稿，按 Edge TTS 词时间戳切换，每行通常不超过 16 字、最多两行。字幕在镜头变换后单独绘制，固定在安全区，已嵌入 MP4。
- 导演输出的每个分镜项是一个关键词节拍，`join: true` 表示希望和上一项同框。渲染时根据真实音频时长合并过密的节拍，每个场景最多保留 3 个关键词，通常隔 4–8 秒才换镜。作品库统计的是实际镜头数，不是字幕数。
- 更新不会改写原有视频；要让旧作品使用新画面，可从作品库打开后重新生成。

## 数据与复现

- API Key 通过 Windows DPAPI 以当前用户身份加密到 `%LOCALAPPDATA%\Ziying\settings.bin`。接口只返回配置状态、模型及地址；更换地址需重新输入密钥。删除该文件可清除配置。
- AI 模式将原稿发送到指定模型，所有生成模式都需联网调用 Edge TTS。服务仅监听本机，无多用户鉴权，不要代理到公网或在不受信任的共享机器上运行。浏览器会在当前标签页会话中保留草稿。
- `outputs\<作品ID>` 保存明文原稿、`storyboard.json`（分镜、词时间戳、关键词节拍、字幕）、`voice.mp3` 和 `video.mp4`。手动移除对应目录可删除作品。网页重新生成会重新请求模型和语音并生成新作品。
- 如要锁定同一套分镜和配音，在项目目录运行 `uv run python render.py "outputs\<作品ID>"`，离线写入该目录的 `replay.mp4`，不会覆盖原片。相同字体和渲染版本下可复现镜头。

## 实现与测试

[director.py](./director.py) 将全文转换为有语义关系、方向、镜头、停留、笔触和插图的结构化分镜，校验原稿与重点词；[speech.py](./speech.py) 按 Edge 词边界对齐，读法变化的数字和缩写在已知时间锚点间插值。[render.py](./render.py) 在共享画布上避让排版、计算平滑镜头、逐帧绘制并通过管道交给 FFmpeg；[ink.py](./ink.py) 实现手绘笔触和插图。

```powershell
uv run python -m unittest -v
# 额外运行真实 Edge TTS、编码和视频范围请求集成测试；模型响应使用固定样本
$env:ZIYING_LIVE_TTS = '1'
uv run python -m unittest -v
```

`uv run python sample.py` 可重新制作三种样片、封面和缺失的试听。示例配音缓存在 `outputs\sample`，改动示例文字后需清除该缓存再制作。
