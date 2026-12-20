# API 文档

Base URL：`http://127.0.0.1:8000/api/v1`

统一响应：

```json
{ "data": {}, "error": null, "source": { "rule_version": "2026.12.1", "knowledge_version": "2026.12.1" } }
```

出错时 `data` 为 `null`，`error` 含 `code`、`message`。

## 参与者

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/participants/anonymous` | 创建匿名参与者，body `{mode, is_demo?}` |
| GET | `/participants/{id}` | 查询参与者 |
| GET | `/participants/{id}/consents` | 授权记录 |
| POST | `/participants/{id}/consents` | 记录授权 `{scope, granted}` |

## 健康数据

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/participants/{id}/health-summary` | 写入某日某来源，body `{date, source_type, source_name, payload, ...}` |
| GET | `/participants/{id}/health-summary?date=YYYY-MM-DD` | 合并后的每日摘要（按来源优先级） |
| POST | `/participants/{id}/demo-seed` | 填充 3 天模拟数据 |

`source_type`：`device_measurement` / `phone_estimate` / `user_report` / `simulated_demo` / `rule_engine` / `llm_generated`。

合并优先级：`device_measurement > phone_estimate > user_report > simulated_demo > rule_engine > llm_generated`。

## 症状与智能体

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/participants/{id}/symptoms` | 写入已确认症状（`confirmed=false` 返回 400） |
| GET | `/participants/{id}/symptoms?date=` | 症状列表 |
| POST | `/participants/{id}/agent/turn` | 智能体一轮，body `{text, session_id?, confirm_symptoms?, selected_action_id?, feedback?}` |
| POST | `/participants/{id}/actions` | 记录行动 `{recommendation_id?, option_id, status}` |
| POST | `/participants/{id}/feedback` | 记录感受 `{recommendation_id?, action_id?, feeling, note?}` |
| GET | `/participants/{id}/pending-feedback` | 最近 3 天已完成但未反馈的行动 |

`agent/turn` 响应字段：`session_id`、`stage`、`message`、`safety`、`extracted`、`needs_confirmation`、`state_summary`、`evidence`、`options`、`recommendation_id`、`mock`、`model`、`rule_version`、`knowledge_version`。

状态机：`COLLECT → UNDERSTAND_STATE → SAFETY_CHECK → RETRIEVE_EVIDENCE → PROPOSE_ACTIONS → NEGOTIATE → RECORD_ACTION → OPTIONAL_FEEDBACK → UPDATE_PROFILE`。

## 时间线、就医摘要与数据管理

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/participants/{id}/timeline?days=7` | 7 天趋势、最近症状与行动 |
| GET | `/participants/{id}/doctor-summary?days=14` | 就医摘要：统计、趋势、可问医生的问题、可选模型摘要 |
| GET | `/participants/{id}/weekly-report?days=7` | 周报：本周与上周对比、亮点、可选模型总结 |
| GET | `/admin/overview` | 管理后台概览（计数、最近安全事件、最近模型调用） |
| GET | `/participants/{id}/export` | 导出 JSON |
| DELETE | `/participants/{id}/data` | 删除该参与者全部数据 |

## 知识库与动作库

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/knowledge?q=潮热&k=3` | 知识检索 |
| GET | `/actions` | 动作库 |

## 示例

```bash
curl -s http://127.0.0.1:8000/api/v1/participants/anonymous -X POST -H "Content-Type: application/json" -d '{"mode":"manual"}'
```

```json
{ "data": { "id": "xxxx", "mode": "manual", "is_demo": false }, "error": null, "source": {} }
```

```bash
curl -s http://127.0.0.1:8000/api/v1/participants/xxxx/agent/turn -X POST -H "Content-Type: application/json" \
  -d '{"text":"昨晚热醒三次，今天很累"}'
```
