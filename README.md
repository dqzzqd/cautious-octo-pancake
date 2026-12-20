# 知更智护 · 更年期健康陪伴平台

第二十届全国大学生软件创新大赛 · 华北区域赛 · AI+健康方向参赛项目。

## 当前进度

| 模块 | 状态 |
|---|---|
| FastAPI 后端 | 已完成，29 项测试通过 |
| 手机端 Web 应用 | 已完成，可跑通完整闭环 |
| 智能体（规则 + 检索 + 可切换模型） | 已完成，评估脚本全过 |
| 前端原稿（队友） | 保留在 `frontend/original/` |
| Android APK | 已完成：Kotlin + Jetpack Compose 原生工程，`assembleDebug` 构建成功 |

## 跑起来

```bash
cd backend
uv venv --python 3.11 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000/app/>。首次进入点“先看看演示数据”即可看到完整界面。

## Android

```bash
cd android
./gradlew assembleDebug
```

产物：`android/app/build/outputs/apk/debug/app-debug.apk`。模拟器访问宿主机后端用 `http://10.0.2.2:8000/`（默认值），真机需要改成局域网 IP。详见 `android/README.md`。

## 演示脚本（约 2 分钟）

1. 点击“先看看演示数据”，首页出现睡眠、心率、步数、潮热四项，来源标注“模拟数据”。
2. 点“热醒三次”或输入“昨晚热醒三次，今天很累，心情有点烦躁”，发送。
3. 出现确认卡片（夜醒 3 次、盗汗、疲劳明显、心情烦躁），点“确认记录”。
4. 出现 2–3 个行动选项，每个都带知识来源；点“太累了”，选项立刻换成室内低负担的。
5. 点“选这个”，点“已完成”，再点“好一些了”。
6. 切到“历史”，看到 7 天趋势和记录；点“生成一页纸”生成近 14 天就医摘要，可复制文本。
7. 下次打开时首页会问“上次做的那件事，后来怎么样？”，可回答，也可“今天不再问”或“关闭这个提醒”。
8. 切到“陪伴”，输入“胸痛，呼吸困难”，出现红色安全提示并提示拨打 120；输入“我不想活了”提示 12356。
9. 切到“我的”，可导出 JSON、删除全部数据。

更多文档：[演示流程](docs/DEMO.md)、[API 文档](docs/API.md)、[开发报告](docs/DEV_REPORT.md)。

## 架构

```
frontend/ (手机端 Web 应用)
  index.html / app.js / styles.css
  original/            队友原稿 4 页 + 公共样式
        |
        |  HTTP /api/v1
        v
backend/ (FastAPI)
  routers/api.py       统一 {data, error, source}
  services/agent.py    单编排器状态机
  services/safety.py   确定性红线（先于一切）
  services/extraction.py  口语 → 结构化字段
  services/state.py    多源合并 + 每日摘要
  services/actions.py  动作库排序
  services/knowledge.py   知识检索
  services/llm.py      Mock / OpenAI 兼容
  data/*.json          规则、知识、动作、演示数据
```

## 设计原则

- 红线优先于普通建议，规则引擎决定，不依赖大模型。
- 所有建议必须能追溯到知识条目；查不到就不给。
- 症状必须经用户确认才写入。
- 数据来源（设备 / 手机 / 自报 / 模拟）在界面上始终标明。
- 不做诊断、处方、药物剂量。

## 关于“训练智能体”

这里没有训练模型，而是把智能体拆成可验证的四层：

1. **规则层**：红线与安全边界，确定性、可测试。
2. **抽取层**：正则 + 中文数字解析，把口语变成字段。
3. **检索层**：`knowledge.json` 标签 + 字符二元组检索，可追溯到来源。
4. **模型层**：可选接入 OpenAI 兼容模型，只做文案改写，输出受结构校验约束。

用 `backend/scripts/eval_agent.py` 量化：红线召回、误报、抽取准确率、协商识别、不编造。调优就是改规则、改词表、改 Prompt，然后重跑评估。

## 接入真实模型

在 `backend/.env` 设置（不要在聊天里发密钥）：

```
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.deepseek.com/v1
LLM_API_KEY=你的密钥
LLM_MODEL=deepseek-chat
```

通义千问把地址换成 `https://dashscope.aliyuncs.com/compatible-mode/v1`、模型 `qwen-plus`；OpenAI 用 `https://api.openai.com/v1` 和 `gpt-4o-mini`。

保存后重启后端，再运行：

```bash
cd backend
.venv/Scripts/python.exe scripts/check_llm.py
```

看到 `调用成功` 即可。访问 `/health` 也会显示 `llm_provider` 与 `llm_model`。

没有密钥时保持 `mock`，一切照常可用。真实模型只负责抽取补缺、建议文案改写和基于知识库的回答；红线检查、行动选择、来源引用仍由规则与检索决定，模型输出会经过字段校验与禁用词检查。
