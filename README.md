# telegram-ai-search

AI Telegram Search Bot — 万能搜：

- 直接发送关键词（或 `/all 关键词`）：万能搜，群组索引 + Telegram 频道/群组 + 全网一起找，结果合并去重、t.me 链接优先
- `/find 关键词`：只搜机器人所在群组里索引到的资源
- `/tg 关键词`：只搜 Telegram 资源（先查 site:t.me，再查 Telegram 相关网页）
- `/web 关键词`：只搜全网任意内容

结果下方有按钮，可一键切换模式用同一关键词重搜。

> 说明：机器人通过搜索引擎检索公开索引到的 Telegram 频道/群组页面，
> Bot API 本身无法搜索 Telegram 内部，也读不到机器人未加入的群组内容。

## 群组索引

把机器人拉进你的群组后，群里的消息（文字、说明、文件名）会被索引到本地
SQLite（`INDEX_DB` 环境变量可改路径，默认 `index.db`），之后用 `/find 关键词`
或万能搜就能跨群检索，并附原消息链接。`/stats` 查看已索引的群组和消息数。

注意两点：

1. 默认隐私模式下机器人只能看到命令和 @ 它的消息。要索引全部群消息，
   先在 @BotFather 里 `/setprivacy` 关闭隐私模式，再把机器人移出群重新拉进来。
2. 只能索引机器人加入之后的新消息，历史消息拿不到。部署平台请给
   `index.db` 挂持久化存储，否则重启会丢索引。

## 主人转发（列群 + 发消息到群）

不用把机器人 token 交给任何第三方：部署好之后，你私聊机器人就能让它
往它所在的群里发消息。

1. 私聊机器人发 `/myid`，拿到你的数字用户 ID。
2. 把它填到部署环境的 `OWNER_USER_ID`，重启机器人。
3. 私聊发 `/chats`：列出机器人所在的群（编号、群名、已索引条数）。
   机器人被拉进群时会自动记住；老群在群里发一条消息后也会出现。
4. 私聊发 `/send 编号 内容`（或 `/send @群用户名 内容`）：
   机器人把内容发到那个群，并回你消息链接。

只有 `OWNER_USER_ID` 本人、且在私聊里能用这两个命令；不设置
`OWNER_USER_ID` 时转发功能默认关闭，避免任何人借机器人往群里刷消息。
频道里发消息需要机器人是频道管理员。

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

机器人用长轮询（polling），不需要公网域名或 webhook。仓库里备了三种配置：

**Render（推荐）**：Render 控制台 `New > Blueprint`，选择本仓库，
`render.yaml` 会自动建好 worker 服务和 1GB 持久化磁盘（存群组索引）。
创建时填入 `BOT_TOKEN`（必填）和 `AI_API_KEY`（可选）即可。

**Docker（自己的服务器/VPS）**：

```bash
docker build -t telegram-ai-search .
docker run -d --restart unless-stopped \
  -e BOT_TOKEN=<your-token> \
  -e AI_API_KEY=<your-key> \
  -v telegram-index:/data \
  telegram-ai-search
```

**Railway / Heroku 类平台**：`Procfile` 已备好，启动命令 `python bot.py`，
在平台环境变量里设置 `BOT_TOKEN`；注意给 `INDEX_DB` 指向持久化卷，
否则重启会丢群组索引。

## 群组索引

把机器人拉进你的群组后，群里的消息（文字、说明、文件名）会被索引到本地
SQLite（`INDEX_DB` 环境变量可改路径，默认 `index.db`），之后用 `/find 关键词`
或万能搜就能跨群检索，并附原消息链接。`/stats` 查看已索引的群组和消息数。

注意两点：

1. 默认隐私模式下机器人只能看到命令和 @ 它的消息。要索引全部群消息，
   先在 @BotFather 里 `/setprivacy` 关闭隐私模式，再把机器人移出群重新拉进来。
2. 只能索引机器人加入之后的新消息，历史消息拿不到。部署平台请给
   `index.db` 挂持久化存储，否则重启会丢索引。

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
- `index.py` — 群组消息本地索引（SQLite）
- `relay.py` — 主人转发逻辑（列群、选群、权限校验）
- `test_*.py` — 单元测试：`python -m unittest`
