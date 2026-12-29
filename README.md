# telegram-ai-search

AI Telegram Search Bot — 发送关键词，搜索公开网页上的 Telegram 资源并返回前几条结果。

## 运行

1. 在 Telegram 里找 [@BotFather](https://t.me/BotFather) 创建机器人，拿到 token。
2. 安装依赖并启动：

```bash
pip install -r requirements.txt
BOT_TOKEN=<your-token> python bot.py
```

也可以把 token 写进 `.env`（参考 `.env.example`），用你习惯的方式加载后运行。

## 部署

机器人用长轮询（polling），不需要公网域名或 webhook，任何能跑 Python 的
平台都可以：Render / Railway 的 background worker、自己的 VPS、家里的小主机等。
只需在平台的环境变量里设置 `BOT_TOKEN`，启动命令为 `python bot.py`。

## 结构

- `bot.py` — Telegram 机器人入口（命令与消息处理）
- `search.py` — 网页搜索与结果解析，可独立测试
- `test_search.py` — 解析逻辑的单元测试：`python -m unittest`
