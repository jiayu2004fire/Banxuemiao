# 小学英语辅导智能体（Flask + DeepSeek + MySQL）

一个面向小学生的英语学习 AI Agent：注册登录 → 多轮问答 → 记录入库 → 学情统计。
项目按 V1~V4 的教学路线演进，最终形态是「Flask 分层架构 + DeepSeek 大模型 + MySQL 持久化 + Session 身份验证 + 数据库版上下文管理」。

---

## 一、技术栈

| 层次 | 技术 | 作用 |
| --- | --- | --- |
| Web 后端 | Flask 3 | 路由、请求响应、Session |
| 大模型 | DeepSeek（OpenAI 兼容接口） | 扮演小学英语老师生成回答 |
| 模型调用 | requests | 调用 `/chat/completions`，带超时与重试 |
| 数据库 | MySQL 8 + PyMySQL | 用户、档案、会话、消息、问答台账 |
| 鉴权 | Werkzeug 密码哈希 + Flask Session | 注册登录、记住我、访问控制 |
| 前端 | Jinja2 + 原生 CSS/JS | 聊天界面、fetch 调用 JSON 接口 |
| 配置 | python-dotenv | 密钥与连接串全部放 `.env` |

---

## 二、目录结构

```
english-tutor-agent/
├── app.py                       # 应用工厂 + 入口，注册蓝图与错误处理
├── config.py                    # 所有配置集中管理
├── requirements.txt
├── .env                         # 真实密钥（不进仓库）
├── .env.example                 # 配置模板
├── database/
│   ├── db.py                    # 连接 / 游标上下文 / 查询封装
│   ├── schema.sql               # 完整建表语句
│   └── migrate.py               # 一键建库建表，兼容 V1 老表升级
├── routes/
│   ├── auth.py                  # 注册 / 登录 / 退出
│   ├── pages.py                 # 首页、学习记录页、健康检查、改档案
│   ├── chat.py                  # /api/chat 等领域接口（JSON）
│   └── student.py               # /api/student/me 档案接口
├── services/
│   ├── user_service.py          # 用户与学生档案
│   ├── conversation_service.py  # 会话、消息、清空对话
│   ├── learning_service.py      # 问答台账：保存 / 分页 / 统计
│   ├── llm_service.py           # 大模型调用（换模型只改这里）
│   ├── agent_service.py         # Agent 主流程：Prompt + 上下文 + 调用
│   └── intent_service.py        # 意图识别（关键词规则，可选模型）
├── prompts/
│   ├── teacher_prompt.py        # 小学英语教师角色 + 各学习模式要求
│   └── intent_prompt.py         # 意图识别 Prompt
├── utils/
│   ├── auth.py                  # 登录态、装饰器、会话标识
│   ├── response.py              # 统一 JSON 响应
│   ├── validators.py            # 手机号 / 密码 / 枚举校验
│   └── logger.py                # 滚动日志
├── templates/
│   ├── base.html                # 页面骨架 + 背景场景层
│   ├── login.html / register.html
│   ├── index.html / history.html / error.html
│   └── partials/                # 内联 SVG（小舟 / 水波 / 猫脸）
├── static/
│   ├── style.css / script.js
│   └── img/cat_hero.png         # 水粉布偶猫插画（透明底）
└── logs/                        # app.log（运行时生成）
```

分层原则：**路由只做调度，服务负责业务，数据层只管 SQL**。
以后换模型只改 `services/llm_service.py`；加功能只加 service + route，不动已有逻辑。

---

## 三、快速开始

### 1. 准备 MySQL

MySQL 服务必须已启动，账号需要建库权限。库名默认 `english_agent`，脚本会自动创建。

### 2. 配置 `.env`

复制 `.env.example` 为 `.env`，填入真实值（本项目仓库里已有 `.env`，按需修改）：

```env
SECRET_KEY=随机长字符串
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=你的密码
MYSQL_DATABASE=english_agent
LLM_API_KEY=sk-xxx
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash
```

生成密钥：`python -c "import secrets;print(secrets.token_hex(32))"`

### 3. 安装依赖

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

VS Code 里 `Ctrl+Shift+P` → `Python: Select Interpreter` → 选择 `./.venv/Scripts/python.exe`。
直接按 F5 会用 `.vscode/launch.json` 里的配置启动。

### 4. 初始化数据库（可重复执行）

```powershell
python -m database.migrate
# 想顺便创建演示账号 13800138000 / demo1234：
python -m database.migrate --demo
```

脚本做三件事：建库 → 建表 → 给 V1 老表补 `user_id` / `conversation_id` 等字段（幂等，不会删数据）。
`AUTO_MIGRATE=true` 时每次启动也会自动检查一次。

### 5. 启动

```powershell
python app.py
```

- 首页：<http://127.0.0.1:5000/>
- 健康检查：<http://127.0.0.1:5000/health> → `{"status":"ok","database":"connected",...}`

---

## 四、数据库设计

| 表 | 一行代表 | 用途 |
| --- | --- | --- |
| `users` | 一个账号 | 手机号唯一，只存密码哈希 |
| `students` | 一份学习档案 | 与 users 一对一，存姓名 / 年级 / 英语水平 |
| `conversations` | 一段连续对话 | 按 (user_id, session_id) 唯一，存标题与更新时间 |
| `messages` | 一条消息 | `role` + `content`，**模型上下文的唯一来源** |
| `chat_records` | 一轮问答 | 一问一答一行，用于历史分页与学习统计 |

为什么 `messages` 和 `chat_records` 都写？
`messages` 保留消息粒度，未来可扩展 system / tool 角色；`chat_records` 一行一问答，分页展示和 `GROUP BY` 统计都更直接。
两者在同一事务里写入，不会出现「有台账没上下文」的情况。

---

## 五、接口一览

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET/POST | `/register` | 注册（手机号 + 密码 + 年级） |
| GET/POST | `/login` | 登录，可勾选「记住我」 |
| GET | `/logout` | 退出登录 |
| GET | `/` | 聊天主页（需登录） |
| GET | `/history?page=1` | 学习记录分页（需登录） |
| POST | `/profile` | 修改姓名 / 年级 / 英语水平 |
| POST | `/api/chat` | AI 问答 `{question, learning_mode, conversation_id?}` |
| GET | `/api/messages` | 当前会话消息 |
| GET | `/api/history` | 问答台账分页 |
| POST | `/api/clear` | 清空当前会话（消息 + 台账） |
| GET | `/api/conversations` | 会话列表 |
| GET | `/api/statistics` | 学习统计 |
| GET/PUT | `/api/student/me` | 档案查询 / 更新 |
| GET | `/health` | Flask + MySQL 健康检查 |

`/api/*` 未登录统一返回 `401 {"code":401,...}`，页面未登录则跳转 `/login?next=原路径`。

---

## 六、测试步骤（照着做一遍就能验收）

准备：项目已启动，浏览器打开 <http://127.0.0.1:5000/>。

### 测试 1：未登录访问拦截

1. 直接访问 `http://127.0.0.1:5000/`。
2. **预期**：自动跳到 `/login?next=/`，地址栏能看到 `next=/`。
3. 登录成功后应回到原地址。

### 测试 2：注册与密码加密

1. 点「去注册」，填手机号 `13900001111`、昵称「小测」、年级「三年级」、密码 `test12345`（8 位以上）、确认密码一致。
2. **预期**：注册成功直接进入课堂，右上角显示昵称，左侧显示「三年级 / 初级」。
3. 再注册一次同样的手机号 → 提示「该手机号码已经注册，请直接登录」。
4. 手机号填 `12345` → 提示「请输入正确的 11 位中国大陆手机号码」。
5. 两次密码不一致 → 提示「两次输入的密码不一致」。

数据库验证：

```sql
USE english_agent;
SELECT id, phone, nickname, LEFT(password_hash, 30) AS hash_head FROM users;
SELECT * FROM students;
```

**关键点**：`password_hash` 是 `scrypt:...` 开头的哈希串，绝不是明文密码。

### 测试 3：登录记忆（两种都要测）

> 先分清两件事：
> **「记住我」只作用于「关闭浏览器」**，不作用于「退出登录」。
> 点「退出登录」= 主动注销，服务端 `session.clear()`，任何网站都必须重新登录，否则退出按钮就没有意义。
> 退出后不需要重新敲手机号：登录页会自动填好上次的号码，只输密码即可。

**A. 不勾「记住我」**

1. 退出登录 → 用手机号密码登录，**不勾**「记住我」。
2. 按 F5 刷新页面：仍处于登录状态（Session 记忆）。
3. 关闭整个浏览器再打开首页：需要重新登录（Cookie 是浏览器的会话 Cookie）。

**B. 勾「记住我」**

1. 退出登录 → 登录时**勾选**「记住我」。
2. **不要点退出**，直接关闭浏览器 → 重新打开 `http://127.0.0.1:5000/`：**仍然登录**，有效期 7 天（`.env` 的 `SESSION_DAYS`）。
3. 开发者工具 → Application → Cookies：`session` 有 `Expires`（7 天后），`last_phone` 有 30 天有效期。
4. 现在点「退出登录」→ 再访问首页：会回到登录页，但手机号已自动填好，只需输密码。

也可以直接看响应头：

```powershell
curl -i -X POST http://127.0.0.1:5000/login `
  -d "phone=13900001111&password=test12345&remember=on"
# 不勾选时：Set-Cookie 没有 Expires
# 勾选时：  Set-Cookie: ...; Expires=Mon, 14 Dec 2026 ...
```

### 测试 4：问答是否写入 MySQL（最重要）

1. 在主页选择模式「单词学习」，问：`apple 是什么意思？请给我一个简单的例句。`
2. **预期**：约 2~10 秒后出现老师回答（含中文意思、音标、例句）。
3. 刷新页面：这轮问答仍在页面上（说明来自数据库，不是前端缓存）。

数据库验证（二选一：命令行 / Workbench）：

```sql
-- 消息流水：应当正好 2 条，user 一条、assistant 一条
SELECT id, conversation_id, user_id, role, LEFT(content, 30) AS content_head, created_at
FROM messages ORDER BY id DESC LIMIT 4;

-- 问答台账：应当 1 条，含学习模式与意图类型
SELECT id, student_id, user_id, conversation_id, question_type, learning_mode,
       LEFT(question, 25) AS q, created_at
FROM chat_records ORDER BY id DESC LIMIT 3;

-- 会话表：updated_at 已更新，title 变成第一句提问
SELECT * FROM conversations ORDER BY id DESC LIMIT 3;
```

命令行快速核对（在项目根目录）：

```powershell
python -c "from database.db import fetch_all as f; print(f('SELECT id,role,LEFT(content,20) c FROM messages'))"
python -c "from database.db import fetch_all as f; print(f('SELECT id,learning_mode,question_type,LEFT(question,20) q FROM chat_records'))"
```

### 测试 5：多轮上下文（AI 记忆）

1. 接着上一轮问：`那它的复数是什么呢？`
2. **预期**：老师直接回答 `apples`，不会反问「你说的『它』是什么」。
3. 接口返回里 `history_count` 会大于 0（表示这次把历史消息一起发给了模型）。

原理：每次请求都从 `messages` 表取最近 20 条（约 10 轮）重新拼成 `messages` 发给模型。
大模型 API 本身不记忆，记忆来自数据库。

### 测试 6：历史记录分页

1. 多聊几轮（比如 12 轮以上），点顶部「学习记录」。
2. **预期**：按时间倒序展示，每页 10 条，可上一页 / 下一页，显示「共 N 条」。
3. 访问 `/history?page=999` → 自动回到最后一页，不会出现空白页。
4. 接口验证：`GET /api/history?page=1&page_size=2`。

### 测试 7：清空对话

1. 点聊天区右上角「清空对话」→ 确认。
2. **预期**：页面消息清空，标题回到「新的对话」，学习统计归零。
3. 数据库验证：

```sql
SELECT COUNT(*) FROM messages WHERE conversation_id = 1;      -- 应为 0
SELECT COUNT(*) FROM chat_records WHERE conversation_id = 1;  -- 应为 0
SELECT id, title FROM conversations WHERE id = 1;             -- 会话壳保留，title 重置
```

### 测试 8：数据隔离（越权）

1. 账号 A 登录，在开发者工具里记下 `conversation_id`（页面 `<main data-conversation-id="1">`）。
2. 退出，注册账号 B，用 B 的 Cookie 请求 A 的会话：

```powershell
curl -b b_cookie.txt -X POST http://127.0.0.1:5000/api/chat `
  -H "Content-Type: application/json" `
  -d "{\"question\":\"hi\",\"conversation_id\":1}"
# 预期：404 {"message":"会话不存在或无权访问"}
```

3. B 的「学习记录」里也看不到 A 的任何内容（所有查询都带 `user_id` 过滤）。

### 测试 9：参数校验与异常

| 操作 | 预期 |
| --- | --- |
| 空问题提交 | 前端提示「先写一个问题吧」；接口返回 400 |
| 问题超过 1000 字 | 接口返回 400，提示长度超限 |
| 未登录调用 `/api/chat` | 401，前端跳登录页 |
| 停掉 MySQL 再访问 | 页面 500，日志 `logs/app.log` 有堆栈，`/health` 返回 disconnected |
| 模型 Key 失效 | 接口返回 502「老师暂时无法回答」，不会 500 崩溃 |

### 测试 10：日志

```powershell
Get-Content logs\app.log -Tail 30
```

应能看到：`新用户注册成功`、`本轮问答已入库`、`调用模型：mode=... intent=...`、异常堆栈等。
日志按 1MB 滚动，保留 5 份。

---

## 七、常见问题

**1. `Access denied for user 'root'@'localhost'`**
`.env` 里 `MYSQL_PASSWORD` 错了，或 MySQL 服务没启动。先确认 `mysql -u root -p` 能登录。

**2. `Unknown database 'english_agent'`**
运行 `python -m database.migrate`。

**3. 模型返回 400 / 模型不存在**
`LLM_MODEL` 要与账号实际可用的模型名一致（本机实测 `deepseek-flash` 可用）。
换服务商时只改 `LLM_BASE_URL` + `LLM_MODEL` + `LLM_API_KEY`。

**4. 端口 5000 被占用**
`set FLASK_PORT=5001` 后重新启动，或 `Get-NetTCPConnection -LocalPort 5000` 查占用进程。

**5. 想看数据库里到底存了什么**
Workbench 执行 `SELECT * FROM messages ORDER BY id DESC;`，或运行第六节里的两条 `python -c` 命令。

**6. 勾了「记住我」，为什么退出后再登录还要输密码？**
因为「退出登录」就是主动注销：服务端会 `session.clear()`，登录态立即失效，这是安全设计（否则"退出"形同虚设）。
「记住我」解决的是另一件事：**不点退出、直接关浏览器**，7 天内再打开仍然登录。
现在的折中：退出后不记密码，但记住手机号（`last_phone` Cookie，30 天），登录页自动填好，只需输密码。
如果确实要"退出后也免密自动登录"，需要额外的持久化令牌（remember-me token），安全性会下降，不建议在儿童产品里默认开启。

---

## 八、安全与边界（当前阶段的已知限制）

已做：密码哈希、参数化 SQL、Session 身份校验、会话归属校验、输入长度限制、统一异常处理、日志不记录密钥。

未做（下一阶段再补）：
- CSRF 防护（Flask-WTF `CSRFProtect`）
- 登录失败次数限制 / 验证码
- 数据库连接池（当前每次请求新建连接，单机 Demo 够用）
- Flask-Migrate 版本化迁移（当前用 `migrate.py` 幂等补丁）
- 面向儿童上线的合规项：监护人同意、数据保留与删除策略、内容安全审核

---

## 九、当前状态（本机已实测通过）

| 验收项 | 结果 |
| --- | --- |
| Flask 启动 + `/health` | 通过，`database: connected`，模型 `deepseek-flash` |
| 未登录访问 `/` | 302 跳 `/login?next=/` |
| 注册 → 自动登录 → 进入课堂 | 通过，`users` / `students` 各写入一行，密码为 scrypt 哈希 |
| 未勾选「记住我」 | Session Cookie 无 `Expires`，关浏览器即失效 |
| 勾选「记住我」 | Cookie `Expires` 为 7 天后，重开浏览器仍登录 |
| 提问 → 回答 → 入库 | `messages` 写 2 条、`chat_records` 写 1 条，刷新页面仍在 |
| 多轮上下文 | 追问「那它的复数呢？」直接答 `apples`，`history_count=2` |
| 历史分页 / 越界页码 | 正常分页，`page=999` 回到最后一页 |
| 清空对话 | `messages`、`chat_records` 清零，会话壳保留 |
| 跨账号越权 | 访问他人 `conversation_id` 返回 404 |
| 同浏览器换账号 | 自动分配新会话，不报唯一键冲突 |
| 停止服务重启 | 历史记录仍在（数据在 MySQL，不在内存） |

数据库当前状态：只保留演示账号 `13800138000 / demo1234`（`python -m database.migrate --demo` 创建），
`conversations` / `messages` / `chat_records` 均为空，你可以用自己的手机号注册后从零开始测。

`legacy/` 目录里是早期 V1 单文件版本（`database.py`、`deepseek_chat.py`、`prompts.py`），
已被新结构取代，仅作留档，确认不需要可以整目录删除。

---

## 十、下一步可以做什么

1. 页面视觉与交互优化（按你的后续要求调整）。
2. 学习报告：按 `question_type` / `learning_mode` 生成周报与薄弱点建议。
3. 会话列表：多段对话切换、重命名、删除。
4. 流式输出（SSE），让回答像打字一样出现。
5. 教材知识库 RAG：先检索再回答，减少超纲内容。
6. 出题-判分闭环：题目入库、学生作答、自动批改，形成可量化的掌握度。

---

## 十一、视觉设计说明（水彩淡蓝 · 伴学喵）

### 11.1 设计语言

| 维度 | 做法 |
| --- | --- |
| 色板 | 天空 `#f6fbfe → #c9e2f3`；海水蓝 `#5b9dc4 / #417f9c`；墨色 `#2c4352 / #5a7386`；暖色点缀 `#e39a7c`（猫鼻、腮红） |
| 质感 | 三层水彩晕染（大块模糊径向渐变）+ SVG feTurbulence 纸纹（`multiply`，透明度极低） |
| 卡片 | 半透明白 `rgba(255,255,255,.76)` + 16px 背景模糊 + 双层白边 + 扩散阴影，靠"薄"而不是"重"来分层 |
| 字体 | 正文系统黑体；标题/数字用宋体（`Songti SC / SimSun` 兜底），拉开字距做书卷气 |
| 图形 | 全部手写 SVG，无外部图片依赖：睡觉的伴学喵、带爪印帆的小舟、双层水波、猫脸图标 |

### 11.2 插画与场景（`templates/partials/`）

- `static/img/` 三张"伴学喵"水粉插画（透明底，AI 生成后抠背景、去水印、压到 1000px 宽）：
  - `cat_reading.png`：趴在打开的书上认真看书 → 登录 / 注册页左下角
  - `cat_asking.png`：坐直举起一只前爪、旁边漂着书 → 课堂空状态、错误页
  - `cat_notebook.png`：趴在笔记本上写字，旁边一支铅笔 → 学习记录页右下角
  换姿势只要替换文件，模板不用动；`base.html` 里用 `{% block cat_art %}` 允许每页换图。
- `boat_scene.svg`：一叶小舟，帆上有小爪印、船尾有暖色小灯，配合"学海泛舟"。
- `waves.svg`：页面底部双层水波，缓慢左右位移。
- `cat_face.svg`：品牌图标与侧栏头像，统一线条风格。

### 11.3 动效清单（都很轻，不抢注意力）

| 元素 | 动效 |
| --- | --- |
| 小舟 | 上下浮动 + 轻微旋转（`boatBob`）；帆呼吸（`sailBreath`） |
| 猫 | 极缓慢的上下浮动与轻微缩放（`catFloat`），幅 4px，不抢视线 |
| 水波 | 两层反向平移，26s / 34s 一个来回 |
| 光点 | 5 个微粒循环上浮、淡出（18~26s） |
| 消息 | 新气泡淡入上移 0.5s |
| 降级 | `prefers-reduced-motion: reduce` 时全部关闭，光点隐藏 |

### 11.4 插画注意事项

- 位图猫必须用普通 `<img>`，不要加 `decoding="async"`：无头浏览器（以及部分真实浏览场景）会在解码完成前截帧，导致画面里"看不到猫"。
- 三张图的画幅比例不同（阅读 1000×619、举手 1000×808、笔记 1000×537），尺寸分别在 `.page-auth / .page-error / .page-history` 里单独控制。
- 图片放在 `.scene-cat` 里，位置/大小由 CSS 控制；想换姿态只要替换 `cat_hero.png`，不必改模板。
- 小舟仍是内联 SVG：位图小舟的白底在浅色卡片上会留下方形光晕，而矢量版能干净融入。

### 11.5 页面结构与适配

- 登录/注册：左文案（标题 + 三条要点 + 水线上的小舟）、右毛玻璃表单卡；猫在左下角，不与卡片重叠。
- 课堂：左侧 292px 学生卡（头像、年级、航程统计、模式分布、改档案、水线上的小舟），右侧聊天卡；聊天区固定高度、内部滚动，顶部 22px 渐隐避免气泡被硬切。
- 记录页：940px 单栏"划过的水痕"，卡片带意图/模式标签与分页。
- ≤900px：侧栏折叠成一条学生信息条，聊天区占满剩余高度，避免整页滚动；≤640px 字号与间距再收紧。

### 11.6 想改风格时

只改 `static/style.css` 顶部的 `:root` 变量即可换肤：`--sky-1..4` 控制背景，`--blue` 控制主色，`--warm` 控制点缀，`--r-*` 控制圆角。插画在 `templates/partials/*.svg`，可直接替换。

---

## 十二、分享给别人用：GitHub + 云端

### 12.1  GitHub 备份（代码，不含密钥）

仓库已初始化并提交了全部代码。`.env` 被 `.gitignore` 排除，密钥不会上传。推送方法：

```bash
# 1) 在 github.com 新建一个空仓库（Public/Private 均可，不要勾 README/.gitignore）
# 2) 把 <你的仓库地址> 换成实际地址
git remote add origin <你的仓库地址>
git branch -M main
git push -u origin main
```

推送时若弹窗，填 GitHub 用户名 + **Personal Access Token**（不是登录密码）。

> 注意：GitHub 只存代码，别人 clone 回去还要自己装 Python/MySQL。想让别人**直接用手机打开**，用下面的云端链接。

### 12.2  云端分享链接（手机可直接打开）

**分享链接**：https://english-tutor-cat.app.workbuddy.host/?sharecode=GJP7R7KAR3

- 把这个完整链接（含 `?sharecode=...`）发到微信/QQ，对方用手机浏览器打开即用，无需安装。
- 演示账号：`13800138000 / demo1234`，也可以自己注册。
- **链接不要漏掉 `sharecode` 参数**，否则会提示"链接不完整"。
- 在「设置—数据管理—应用」里可以下线/重新发布。重新发布会换新的 sharecode，旧的失效。

### 12.3  双模式数据库是怎么做到的

同一份代码，两种运行方式，自动判断：

| 环境 | DB_DRIVER | 数据落点 | 判断依据 |
| --- | --- | --- | --- |
| 本机开发 | `mysql` | 本地 MySQL `english_agent` | 默认 |
| 云端发布 | `sqlite` | 沙箱内 `data/english_agent.db` | 检测到 `PORT` 环境变量自动切换 |

差异全部收在 `database/db.py` 适配层：`%s → ?`、`NOW() → CURRENT_TIMESTAMP`、`DATE_SUB`、`DATE()`、SQLite 时间文本转 `datetime`。业务 SQL 不用改。

也可以用环境变量强制指定：`DB_DRIVER=sqlite python app.py`（本地也能跑 SQLite 版做验证）。

### 12.4  云端版的限制（给使用者说明）

- 云端沙箱只有单个 HTTP 端口 + 一个 SQLite 文件，**没有常驻 MySQL**；每次重新发布会重置沙箱，线上数据会清空。
- 线上数据做持久化需要换真正的云数据库（Supabase 等），那就不是当前这套免费沙箱了。
- 演示账号的密码是公开的，别在线上存真实敏感内容。
