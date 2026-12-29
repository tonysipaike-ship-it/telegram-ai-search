# telegram-ai-search

AI Telegram Search Bot — 万能搜：

- 直接发送关键词（或 `/all 关键词`）：万能搜，Telegram 频道/群组 + 全网一起找，结果合并去重、t.me 链接优先
- `/tg 关键词`：只搜 Telegram 资源（先查 site:t.me，再查 Telegram 相关网页）
- `/web 关键词`：只搜全网任意内容

结果下方有按钮，可一键切换模式用同一关键词重搜。

> 说明：机器人通过搜索引擎检索公开索引到的 Telegram 频道/群组页面，
> Bot API 本身无法搜索 Telegram 内部，也读不到机器人未加入的群组内容。

## 运行

1. 在 Telegram 里找 [@BotFather](https://t.me/BotFather) 创建机器人，拿到 token。
2. 安装依赖并启动：

```bash
pip install -r requirements.txt
BOT_TOKEN=<your-token> python bot.py
```

也可以把 token 写进 `.env`（参考 `.env.example`），用你习惯的方式加载后运行。

## AI 总结（可选）

设置 `AI_API_KEY` 后，机器人会先用 AI 把搜索结果总结成一段话，再附上编号来源；
不设置则直接返回结果列表。接口兼容 OpenAI 格式，可换任意兼容服务：

```bash
AI_API_KEY=<your-key> \
AI_BASE_URL=https://api.openai.com/v1 \
AI_MODEL=gpt-4o-mini \
BOT_TOKEN=<your-token> python bot.py
```

`AI_BASE_URL` / `AI_MODEL` 可选，默认如上；DeepSeek、OpenRouter、本地 Ollama 等
把地址和模型名换成对应的即可。AI 调用失败时会自动退回普通结果列表。

## 部署

机器人用长轮询（polling），不需要公网域名或 webhook，任何能跑 Python 的
平台都可以：Render / Railway 的 background worker、自己的 VPS、家里的小主机等。
只需在平台的环境变量里设置 `BOT_TOKEN`，启动命令为 `python bot.py`。

## 结构

- `bot.py` — Telegram 机器人入口（命令与消息处理）
- `search.py` — 网页搜索与结果解析，可独立测试
- `summarize.py` — 可选的 AI 总结（OpenAI 兼容接口）
- `test_search.py` / `test_summarize.py` — 单元测试：`python -m unittest`
