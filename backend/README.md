# 知更智护 · 后端

更年期健康陪伴平台后端：FastAPI + SQLAlchemy + SQLite。

## 快速开始

```bash
cd backend
uv venv --python 3.11 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[dev]"
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

启动后：

- 前端：<http://127.0.0.1:8000/app/>
- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/health>

## 环境变量

复制 `.env.example` 为 `.env`：

| 变量 | 说明 | 默认 |
|---|---|---|
| `DATABASE_URL` | SQLite 路径 | `sqlite:///./data/app.db` |
| `LLM_PROVIDER` | `mock` 或 `openai_compatible` | `mock` |
| `LLM_BASE_URL` | 兼容 OpenAI 的地址，如 `https://api.deepseek.com/v1` | 空 |
| `LLM_API_KEY` | 模型密钥（只放后端，不进前端） | 空 |
| `LLM_MODEL` | 模型名 | 空 |
| `CRISIS_HOTLINE` / `EMERGENCY_NUMBER` / `POLICE_NUMBER` | 危机与急救号码 | 12356 / 120 / 110 |

没有密钥时使用 `MockLLMProvider`，所有回复由确定性规则与模板生成，功能不受影响。

## 目录

```
app/
  main.py            FastAPI 入口、CORS、静态托管、异常封装
  config.py          配置
  db.py              引擎与会话
  models.py          12 张表
  schemas.py         Pydantic 模型
  routers/api.py     /api/v1 接口
  services/
    safety.py        确定性红线规则
    knowledge.py     知识检索（标签 + 二元组，无向量库）
    extraction.py    口语 → 结构化字段、协商/反馈意图
    state.py         多源数据合并、每日摘要、7 天趋势
    actions.py       动作库排序与选择
    llm.py           Mock / OpenAI 兼容 Provider
    agent.py         单编排器状态机
  data/
    rules.json       红线规则
    knowledge.json   知识库
    actions.json     动作库
    demo.json        演示数据
```

## 接口（统一返回 `{data, error, source}`）

- `POST /api/v1/participants/anonymous` 匿名参与者
- `GET  /api/v1/participants/{id}`
- `POST /api/v1/participants/{id}/health-summary` 写入某日某来源
- `GET  /api/v1/participants/{id}/health-summary?date=YYYY-MM-DD` 合并后的每日摘要
- `POST /api/v1/participants/{id}/symptoms` 写入已确认症状（未确认返回 400）
- `GET  /api/v1/participants/{id}/symptoms`
- `POST /api/v1/participants/{id}/agent/turn` 智能体一轮对话
- `POST /api/v1/participants/{id}/actions` 记录行动状态
- `POST /api/v1/participants/{id}/feedback` 记录感受
- `GET  /api/v1/participants/{id}/timeline?days=7`
- `GET  /api/v1/participants/{id}/doctor-summary?days=14` 就医摘要（统计、趋势、可问医生的问题）
- `POST /api/v1/participants/{id}/consents` / `GET .../consents`
- `GET  /api/v1/participants/{id}/export`
- `DELETE /api/v1/participants/{id}/data`
- `GET  /api/v1/knowledge?q=潮热`
- `GET  /api/v1/actions`
- `POST /api/v1/participants/{id}/demo-seed`

## 智能体

单编排器状态机：

```
COLLECT → UNDERSTAND_STATE → SAFETY_CHECK → RETRIEVE_EVIDENCE
→ PROPOSE_ACTIONS → NEGOTIATE → RECORD_ACTION → OPTIONAL_FEEDBACK → UPDATE_PROFILE
```

`agent/turn` 的响应保留：`stage`、`safety`、`extracted`、`state_summary`、`evidence`、`options`、`recommendation_id`、`mock`、`rule_version`、`knowledge_version`。

规则：

1. 红线永远最先执行，命中后停止普通建议，不调用模型生成替代建议。
2. 抽取结果未确认前不写入症状表。
3. 所有建议来自 `actions.json`，每条带 `evidence_id`，对应 `knowledge.json` 的条目。
4. 知识库查不到时回答“没有找到有依据的建议”，不编造。
5. 用户拒绝时排除已给选项，连续拒绝两次后提供“今天先不安排”。

## 数据来源优先级

`device_measurement > phone_estimate > user_report > simulated_demo > rule_engine > llm_generated`

同一天多来源合并时按此优先级取值，不做重复相加；所有来源都会在接口和界面上标注。

## 测试与评估

```bash
.venv/Scripts/python.exe -m pytest          # 29 项测试
.venv/Scripts/python.exe scripts/eval_agent.py   # 输出 eval_report.md
.venv/Scripts/python.exe scripts/check_llm.py    # 检查真实模型连通性
```

评估覆盖：红线召回 7/7、红线误报 0/4、抽取字段 14/14、协商识别 4/4、无依据不编造、建议可追溯。

## 真实模型接入了哪里

`OpenAICompatibleProvider` 在以下三处被调用（`mock` 模式下自动跳过）：

1. **抽取补缺**：规则没抽到的字段，由模型以 JSON 补全，经 `sanitize_fields` 校验后合并，规则结果优先。
2. **建议文案改写**：把规则选出的 2–3 个选项改写成更自然的说法，禁止新增选项。
3. **基于证据回答**：只把检索到的知识条目交给模型，禁止诊断/处方，输出经 `FORBIDDEN_ADVICE_RE` 检查。

每次调用写入 `model_run` 表（provider、model、phase、latency_ms、output）。红线检查、行动选择、来源引用不经过模型。

## 已知限制

- 语音识别在浏览器端用 Web Speech API，Chrome/Edge 可用；没有原生 ASR。
- 知识库为生活方式建议的转述，标注“待专业人员复核”，上线前必须由专业人员审校。
- 未接入 Health Connect（Android 工程需另做，见 `android/README.md`）。
- 真实模型只用于改写建议文案，必须经过结构化校验；红线和行动选择始终由规则决定。
- 没有注册登录与多用户鉴权，仅按匿名 participant id 隔离，属于竞赛演示范围。
