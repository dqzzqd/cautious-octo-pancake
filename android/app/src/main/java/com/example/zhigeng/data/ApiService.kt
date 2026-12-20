package com.example.zhigeng.data

import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

interface ApiService {
    @POST("participants/anonymous")
    suspend fun createParticipant(@Body body: Map<String, Any>): ApiEnvelope<Participant>

    @GET("participants/{id}/health-summary")
    suspend fun getSummary(
        @Path("id") id: String,
        @Query("date") date: String? = null,
    ): ApiEnvelope<HealthSummary>

    @POST("participants/{id}/health-summary")
    suspend fun upsertHealth(
        @Path("id") id: String,
        @Body body: HealthSummaryIn,
    ): ApiEnvelope<Map<String, Any>>

    @POST("participants/{id}/agent/turn")
    suspend fun agentTurn(
        @Path("id") id: String,
        @Body body: AgentTurnRequest,
    ): ApiEnvelope<AgentTurnResponse>

    @POST("participants/{id}/actions")
    suspend fun recordAction(
        @Path("id") id: String,
        @Body body: Map<String, Any>,
    ): ApiEnvelope<Map<String, Any>>

    @GET("participants/{id}/timeline")
    suspend fun timeline(
        @Path("id") id: String,
        @Query("days") days: Int = 7,
    ): ApiEnvelope<TimelineResponse>

    @POST("participants/{id}/demo-seed")
    suspend fun demoSeed(@Path("id") id: String): ApiEnvelope<Map<String, Any>>

    @GET("participants/{id}/pending-feedback")
    suspend fun pendingFeedback(@Path("id") id: String): ApiEnvelope<Map<String, Any>>

    @POST("participants/{id}/feedback")
    suspend fun recordFeedback(
        @Path("id") id: String,
        @Body body: Map<String, Any>,
    ): ApiEnvelope<Map<String, Any>>

    @GET("participants/{id}/export")
    suspend fun export(@Path("id") id: String): ApiEnvelope<Map<String, Any>>

    @GET("participants/{id}/doctor-summary")
    suspend fun doctorSummary(
        @Path("id") id: String,
        @Query("days") days: Int = 14,
    ): ApiEnvelope<Map<String, Any>>

    @GET("participants/{id}/weekly-report")
    suspend fun weeklyReport(
        @Path("id") id: String,
        @Query("days") days: Int = 7,
    ): ApiEnvelope<Map<String, Any>>

    @DELETE("participants/{id}/data")
    suspend fun deleteData(@Path("id") id: String): ApiEnvelope<Map<String, Any>>
}
