package com.example.zhigeng.data

import com.google.gson.annotations.SerializedName

data class ApiEnvelope<T>(
    @SerializedName("data") val data: T? = null,
    @SerializedName("error") val error: ApiError? = null,
    @SerializedName("source") val source: Map<String, Any>? = null,
)

data class ApiError(
    @SerializedName("code") val code: String? = null,
    @SerializedName("message") val message: String? = null,
)

data class Participant(
    @SerializedName("id") val id: String = "",
    @SerializedName("mode") val mode: String? = null,
    @SerializedName("is_demo") val isDemo: Boolean? = null,
)

data class MetricSource(
    @SerializedName("source_type") val sourceType: String? = null,
    @SerializedName("source_name") val sourceName: String? = null,
)

data class HealthSummary(
    @SerializedName("date") val date: String? = null,
    @SerializedName("fields") val fields: Map<String, Any>? = null,
    @SerializedName("metric_source") val metricSource: Map<String, MetricSource>? = null,
    @SerializedName("observations") val observations: List<String>? = null,
    @SerializedName("missing_fields") val missingFields: List<String>? = null,
    @SerializedName("quality") val quality: String? = null,
    @SerializedName("has_data") val hasData: Boolean? = null,
)

data class HealthSummaryIn(
    @SerializedName("date") val date: String,
    @SerializedName("source_type") val sourceType: String,
    @SerializedName("source_name") val sourceName: String,
    @SerializedName("payload") val payload: Map<String, Any>,
    @SerializedName("missing_fields") val missingFields: List<String> = emptyList(),
    @SerializedName("quality_note") val qualityNote: String? = null,
)

data class Safety(
    @SerializedName("triggered") val triggered: Boolean? = null,
    @SerializedName("severity") val severity: String? = null,
    @SerializedName("title") val title: String? = null,
    @SerializedName("message") val message: String? = null,
)

data class Extracted(
    @SerializedName("fields") val fields: Map<String, Any>? = null,
    @SerializedName("raw_text") val rawText: String? = null,
    @SerializedName("missing_fields") val missingFields: List<String>? = null,
    @SerializedName("has_symptoms") val hasSymptoms: Boolean? = null,
)

data class ActionOption(
    @SerializedName("id") val id: String = "",
    @SerializedName("title") val title: String = "",
    @SerializedName("summary") val summary: String? = null,
    @SerializedName("instructions") val instructions: List<String>? = null,
    @SerializedName("duration_min") val durationMin: Int? = null,
    @SerializedName("category") val category: String? = null,
    @SerializedName("burden") val burden: String? = null,
    @SerializedName("indoor") val indoor: Boolean? = null,
    @SerializedName("evidence_id") val evidenceId: String? = null,
    @SerializedName("evidence_title") val evidenceTitle: String? = null,
    @SerializedName("evidence_source") val evidenceSource: String? = null,
    @SerializedName("why") val why: String? = null,
)

data class KnowledgeEntry(
    @SerializedName("id") val id: String = "",
    @SerializedName("title") val title: String = "",
    @SerializedName("source") val source: String? = null,
    @SerializedName("content") val content: String? = null,
    @SerializedName("url") val url: String? = null,
)

data class AgentTurnRequest(
    @SerializedName("text") val text: String = "",
    @SerializedName("session_id") val sessionId: String? = null,
    @SerializedName("confirm_symptoms") val confirmSymptoms: Map<String, Any>? = null,
    @SerializedName("selected_action_id") val selectedActionId: String? = null,
    @SerializedName("feedback") val feedback: String? = null,
)

data class AgentTurnResponse(
    @SerializedName("session_id") val sessionId: String? = null,
    @SerializedName("stage") val stage: String? = null,
    @SerializedName("message") val message: String? = null,
    @SerializedName("safety") val safety: Safety? = null,
    @SerializedName("extracted") val extracted: Extracted? = null,
    @SerializedName("needs_confirmation") val needsConfirmation: Boolean? = null,
    @SerializedName("state_summary") val stateSummary: HealthSummary? = null,
    @SerializedName("evidence") val evidence: List<KnowledgeEntry>? = null,
    @SerializedName("options") val options: List<ActionOption>? = null,
    @SerializedName("recommendation_id") val recommendationId: String? = null,
    @SerializedName("mock") val mock: Boolean? = null,
    @SerializedName("model") val model: String? = null,
)

data class TrendDay(
    @SerializedName("date") val date: String = "",
    @SerializedName("sleep_hours") val sleepHours: Double? = null,
    @SerializedName("night_awakenings") val nightAwakenings: Int? = null,
    @SerializedName("hot_flash_count") val hotFlashCount: Int? = null,
    @SerializedName("fatigue") val fatigue: String? = null,
    @SerializedName("mood") val mood: String? = null,
    @SerializedName("steps") val steps: Int? = null,
    @SerializedName("resting_hr") val restingHr: Int? = null,
    @SerializedName("has_data") val hasData: Boolean? = null,
)

data class SymptomItem(
    @SerializedName("id") val id: Int = 0,
    @SerializedName("recorded_at") val recordedAt: String? = null,
    @SerializedName("payload") val payload: Map<String, Any>? = null,
    @SerializedName("raw_text") val rawText: String? = null,
)

data class ActionItem(
    @SerializedName("id") val id: Int = 0,
    @SerializedName("option_id") val optionId: String? = null,
    @SerializedName("title") val title: String? = null,
    @SerializedName("status") val status: String? = null,
    @SerializedName("created_at") val createdAt: String? = null,
)

data class TimelineResponse(
    @SerializedName("days") val days: Int? = null,
    @SerializedName("trend") val trend: List<TrendDay>? = null,
    @SerializedName("symptoms") val symptoms: List<SymptomItem>? = null,
    @SerializedName("actions") val actions: List<ActionItem>? = null,
)
