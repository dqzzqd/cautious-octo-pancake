package com.example.zhigeng.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.example.zhigeng.data.ActionOption
import com.example.zhigeng.data.AgentTurnRequest
import com.example.zhigeng.data.AgentTurnResponse
import com.example.zhigeng.data.ApiClient
import com.example.zhigeng.data.ApiService
import com.example.zhigeng.data.AppPrefs
import com.example.zhigeng.data.HealthRepository
import com.example.zhigeng.data.HealthSummary
import com.example.zhigeng.data.HealthSummaryIn
import com.example.zhigeng.data.TimelineResponse
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.time.LocalDate

const val DEFAULT_API = "http://10.0.2.2:8000/"

data class UiState(
    val loading: Boolean = false,
    val apiBase: String = DEFAULT_API,
    val agreed: Boolean = false,
    val ready: Boolean = false,
    val summary: HealthSummary? = null,
    val confirmFields: Map<String, Any>? = null,
    val safetyTitle: String? = null,
    val safetyMessage: String? = null,
    val observations: List<String> = emptyList(),
    val options: List<ActionOption> = emptyList(),
    val selectedOption: ActionOption? = null,
    val showFeedback: Boolean = false,
    val message: String? = null,
    val recommendationId: String? = null,
    val timeline: TimelineResponse? = null,
    val doctorSummary: String? = null,
    val weeklyReport: String? = null,
    val pendingActionId: Int? = null,
    val pendingActionTitle: String? = null,
    val promptEnabled: Boolean = true,
    val exportText: String? = null,
)

class AppViewModel(application: Application) : AndroidViewModel(application) {
    private val prefs = AppPrefs(application)
    private var apiBase: String = DEFAULT_API
    private var api: ApiService = ApiClient.create(apiBase)
    private var participantId: String? = null
    private var sessionId: String? = null

    private val _state = MutableStateFlow(UiState())
    val state: StateFlow<UiState> = _state

    init {
        viewModelScope.launch {
            apiBase = prefs.apiBase() ?: DEFAULT_API
            api = ApiClient.create(apiBase)
            participantId = prefs.participantId()
            sessionId = prefs.sessionId()
            val agreed = prefs.agreed()
            val promptEnabled = prefs.promptEnabled()
            _state.update { it.copy(apiBase = apiBase, agreed = agreed, ready = true, promptEnabled = promptEnabled) }
            if (agreed) {
                runCatching {
                    loadSummaryNow()
                    loadTimelineNow()
                    loadPendingFeedbackNow()
                }.onFailure { e ->
                    _state.update { it.copy(message = "后端未启动：${e.message}") }
                }
            }
        }
    }

    private suspend fun ensureParticipant(): String {
        participantId?.let { return it }
        val res = api.createParticipant(mapOf("mode" to "manual", "is_demo" to false))
        val id = res.data?.id ?: error(res.error?.message ?: "创建参与者失败")
        participantId = id
        prefs.setParticipantId(id)
        return id
    }

    private suspend fun turn(request: AgentTurnRequest): AgentTurnResponse {
        val pid = ensureParticipant()
        val res = api.agentTurn(pid, request.copy(sessionId = sessionId))
        val data = res.data ?: error(res.error?.message ?: "请求失败")
        data.sessionId?.let {
            sessionId = it
            prefs.setSessionId(it)
        }
        return data
    }

    private fun applyTurn(data: AgentTurnResponse) {
        val safety = data.safety
        if (safety?.triggered == true) {
            _state.update {
                it.copy(
                    safetyTitle = safety.title ?: "请注意安全",
                    safetyMessage = data.message,
                    confirmFields = null,
                    options = emptyList(),
                    selectedOption = null,
                    showFeedback = false,
                )
            }
            return
        }
        if (data.needsConfirmation == true && data.extracted != null) {
            _state.update {
                it.copy(
                    confirmFields = data.extracted.fields ?: emptyMap(),
                    safetyTitle = null,
                    safetyMessage = null,
                    options = emptyList(),
                    message = null,
                )
            }
            return
        }
        if (!data.options.isNullOrEmpty()) {
            _state.update {
                it.copy(
                    options = data.options,
                    recommendationId = data.recommendationId,
                    observations = data.stateSummary?.observations ?: it.observations,
                    confirmFields = null,
                    safetyTitle = null,
                    safetyMessage = null,
                    message = data.message,
                    selectedOption = null,
                    showFeedback = false,
                )
            }
            return
        }
        _state.update {
            it.copy(
                message = data.message,
                confirmFields = null,
                options = emptyList(),
                safetyTitle = null,
                safetyMessage = null,
                selectedOption = null,
                showFeedback = false,
            )
        }
    }

    private fun fail(e: Throwable) {
        _state.update { it.copy(message = "请求失败：${e.message}") }
    }

    fun agree() {
        viewModelScope.launch {
            prefs.setAgreed()
            _state.update { it.copy(agreed = true) }
            runCatching {
                loadSummaryNow()
                loadTimelineNow()
            }.onFailure { fail(it) }
        }
    }

    fun setPromptEnabled(enabled: Boolean) {
        viewModelScope.launch {
            prefs.setPromptEnabled(enabled)
            _state.update { it.copy(promptEnabled = enabled, pendingActionId = null, pendingActionTitle = null) }
            if (enabled) loadPendingFeedbackNow()
        }
    }

    fun dismissPromptToday() {
        viewModelScope.launch {
            prefs.setDismissedDate(LocalDate.now().toString())
            _state.update { it.copy(pendingActionId = null, pendingActionTitle = null) }
        }
    }

    fun submitPendingFeedback(feeling: String) {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                val actionId = _state.value.pendingActionId ?: return@runCatching
                api.recordFeedback(pid, mapOf("action_id" to actionId, "feeling" to feeling))
                _state.update {
                    it.copy(pendingActionId = null, pendingActionTitle = null, message = "谢谢反馈")
                }
                loadTimelineNow()
            }.onFailure { fail(it) }
        }
    }

    fun exportData() {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                val res = api.export(pid)
                val data = res.data ?: error(res.error?.message ?: "导出失败")
                val gson = com.google.gson.GsonBuilder().setPrettyPrinting().create()
                _state.update {
                    it.copy(exportText = gson.toJson(data), message = "已生成导出内容，点“分享 JSON”发送")
                }
            }.onFailure { fail(it) }
        }
    }

    fun setApiBase(url: String) {
        val trimmed = url.trim()
        if (!trimmed.startsWith("http://") && !trimmed.startsWith("https://")) {
            _state.update { it.copy(message = "地址需要以 http:// 或 https:// 开头") }
            return
        }
        val normalized = if (trimmed.endsWith("/")) trimmed else "$trimmed/"
        viewModelScope.launch {
            apiBase = normalized
            api = ApiClient.create(apiBase)
            prefs.setApiBase(normalized)
            _state.update { it.copy(apiBase = normalized, message = "已保存后端地址") }
            runCatching {
                loadSummaryNow()
                loadTimelineNow()
            }.onFailure { fail(it) }
        }
    }

    fun refresh() {
        viewModelScope.launch {
            runCatching {
                loadSummaryNow()
                loadTimelineNow()
            }.onFailure { fail(it) }
        }
    }

    fun sendText(text: String) {
        if (text.isBlank()) return
        viewModelScope.launch {
            runCatching {
                applyTurn(turn(AgentTurnRequest(text = text)))
                loadSummaryNow()
            }.onFailure { fail(it) }
        }
    }

    fun confirmSymptoms(fields: Map<String, Any>) {
        viewModelScope.launch {
            runCatching {
                applyTurn(turn(AgentTurnRequest(text = "对", confirmSymptoms = fields)))
                loadSummaryNow()
            }.onFailure { fail(it) }
        }
    }

    fun negotiate(reason: String) {
        viewModelScope.launch {
            runCatching { applyTurn(turn(AgentTurnRequest(text = reason))) }.onFailure { fail(it) }
        }
    }

    fun selectOption(option: ActionOption) {
        viewModelScope.launch {
            runCatching {
                val data = turn(AgentTurnRequest(selectedActionId = option.id))
                _state.update {
                    it.copy(
                        selectedOption = data.options?.firstOrNull() ?: option,
                        options = emptyList(),
                        confirmFields = null,
                        safetyTitle = null,
                        safetyMessage = null,
                        message = null,
                        showFeedback = false,
                    )
                }
            }.onFailure { fail(it) }
        }
    }

    fun recordStatus(status: String) {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                val current = _state.value
                val option = current.selectedOption ?: return@runCatching
                val body = mutableMapOf<String, Any>(
                    "option_id" to option.id,
                    "status" to status,
                )
                current.recommendationId?.let { body["recommendation_id"] = it }
                api.recordAction(pid, body)
                _state.update { it.copy(showFeedback = true, message = "已记录行动") }
                loadTimelineNow()
            }.onFailure { fail(it) }
        }
    }

    fun sendFeedback(feeling: String) {
        viewModelScope.launch {
            runCatching {
                applyTurn(turn(AgentTurnRequest(text = feeling)))
                loadTimelineNow()
            }.onFailure { fail(it) }
        }
    }

    fun seedDemo() {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                api.demoSeed(pid)
                loadSummaryNow()
                loadTimelineNow()
                _state.update { it.copy(message = "已填充 3 天演示数据（标注为模拟数据）") }
            }.onFailure { fail(it) }
        }
    }

    fun importHealth() {
        viewModelScope.launch {
            runCatching {
                val repo = HealthRepository(getApplication())
                val data = repo.readToday()
                if (data == null) {
                    _state.update { it.copy(message = "没有读到可用的健康数据，请先授权或佩戴设备") }
                    return@runCatching
                }
                val pid = ensureParticipant()
                api.upsertHealth(
                    pid,
                    HealthSummaryIn(
                        date = LocalDate.now().toString(),
                        sourceType = data.sourceType,
                        sourceName = data.sourceName,
                        payload = data.payload,
                        qualityNote = if (data.sourceType == "device_measurement") "来自 Health Connect" else "手机估计",
                    ),
                )
                loadSummaryNow()
                _state.update { it.copy(message = "已导入健康数据（${data.sourceName}）") }
            }.onFailure { e -> _state.update { it.copy(message = "导入失败：${e.message}") } }
        }
    }

    fun deleteAll() {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                api.deleteData(pid)
                participantId = null
                sessionId = null
                prefs.clear()
                _state.update { UiState(apiBase = apiBase, agreed = true, ready = true) }
            }.onFailure { fail(it) }
        }
    }

    fun setMessage(text: String) {
        _state.update { it.copy(message = text) }
    }

    fun loadDoctorSummary() {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                val res = api.doctorSummary(pid, 14)
                val data = res.data ?: error(res.error?.message ?: "生成失败")
                _state.update { it.copy(doctorSummary = formatDoctorSummary(data)) }
            }.onFailure { fail(it) }
        }
    }

    fun loadWeeklyReport() {
        viewModelScope.launch {
            runCatching {
                val pid = ensureParticipant()
                val res = api.weeklyReport(pid, 7)
                val data = res.data ?: error(res.error?.message ?: "生成失败")
                _state.update { it.copy(weeklyReport = formatWeeklyReport(data)) }
            }.onFailure { fail(it) }
        }
    }

    private suspend fun loadSummaryNow() {
        val pid = ensureParticipant()
        val res = api.getSummary(pid)
        res.data?.let { summary ->
            _state.update { it.copy(summary = summary) }
        }
    }

    private suspend fun loadTimelineNow() {
        val pid = ensureParticipant()
        val res = api.timeline(pid, 7)
        res.data?.let { timeline ->
            _state.update { it.copy(timeline = timeline) }
        }
    }

    private suspend fun loadPendingFeedbackNow() {
        val current = _state.value
        if (!current.promptEnabled) return
        if (prefs.dismissedDate() == LocalDate.now().toString()) return
        runCatching {
            val pid = ensureParticipant()
            val res = api.pendingFeedback(pid)
            val action = res.data?.get("action") as? Map<*, *>
            if (action != null) {
                _state.update {
                    it.copy(
                        pendingActionId = (action["id"] as? Number)?.toInt(),
                        pendingActionTitle = action["title"] as? String,
                    )
                }
            }
        }
    }
}

private fun formatDoctorSummary(data: Map<String, Any>): String {    val stats = data["stats"] as? Map<*, *> ?: emptyMap<String, Any>()
    val period = data["period"] as? Map<*, *> ?: emptyMap<String, Any>()
    val lines = mutableListOf<String>()
    lines.add("统计周期：${period["start"]} 至 ${period["end"]}（${stats["data_days"]}/${stats["total_days"]} 天有记录）")
    (stats["sleep_avg"] as? Number)?.let { lines.add("平均睡眠：$it 小时") }
    (stats["night_wake_avg"] as? Number)?.let { lines.add("平均夜醒：$it 次") }
    lines.add("潮热合计：${stats["hot_flash_total"] ?: 0} 次")
    val selected = (stats["actions_selected"] as? Number)?.toInt() ?: 0
    if (selected > 0) lines.add("行动完成：${stats["actions_completed"]}/${selected}")
    (data["narrative"] as? String)?.takeIf { it.isNotBlank() }?.let { lines.add("摘要：$it") }
    val questions = data["questions"] as? List<*> ?: emptyList<Any>()
    if (questions.isNotEmpty()) {
        lines.add("可以问医生：")
        questions.forEachIndexed { i, q -> lines.add("${i + 1}. $q") }
    }
    (data["disclaimer"] as? String)?.let { lines.add(it) }
    return lines.joinToString("\n")
}

private fun formatWeeklyReport(data: Map<String, Any>): String {
    val period = data["period"] as? Map<*, *> ?: emptyMap<String, Any>()
    val lines = mutableListOf<String>()
    lines.add("${period["start"]} 至 ${period["end"]}")
    (data["highlights"] as? List<*>)?.forEach { lines.add("· $it") }
    (data["narrative"] as? String)?.takeIf { it.isNotBlank() }?.let { lines.add(it) }
    (data["disclaimer"] as? String)?.let { lines.add(it) }
    return lines.joinToString("\n")
}
