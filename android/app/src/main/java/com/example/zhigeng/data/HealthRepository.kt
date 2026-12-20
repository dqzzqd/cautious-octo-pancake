package com.example.zhigeng.data

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import java.time.Duration
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import kotlin.math.roundToInt

data class HealthImport(
    val payload: Map<String, Any>,
    val sourceType: String,
    val sourceName: String,
)

class HealthRepository(private val context: Context) {
    private val client: HealthConnectClient? by lazy {
        try {
            HealthConnectClient.getOrCreate(context)
        } catch (e: Exception) {
            null
        }
    }

    val permissions: Set<String> = setOf(
        HealthPermission.getReadPermission(SleepSessionRecord::class),
        HealthPermission.getReadPermission(HeartRateRecord::class),
        HealthPermission.getReadPermission(StepsRecord::class),
        HealthPermission.getReadPermission(ActiveCaloriesBurnedRecord::class),
    )

    fun isAvailable(): Boolean = client != null

    suspend fun hasPermissions(): Boolean {
        val c = client ?: return false
        return try {
            c.permissionController.getGrantedPermissions().containsAll(permissions)
        } catch (e: Exception) {
            false
        }
    }

    suspend fun readToday(): HealthImport? {
        val c = client ?: return null
        if (!hasPermissions()) return null

        val zone = ZoneId.systemDefault()
        val start = LocalDate.now(zone).atStartOfDay(zone).toInstant()
        val end = Instant.now()
        val filter = TimeRangeFilter.between(start, end)
        var device = false

        val sleep = c.readRecords(ReadRecordsRequest(SleepSessionRecord::class, filter)).records
        val sleepMinutes = sleep.sumOf { Duration.between(it.startTime, it.endTime).toMinutes() }
        device = device || sleep.any { it.metadata.dataOrigin.packageName == MI_PACKAGE }

        val steps = c.readRecords(ReadRecordsRequest(StepsRecord::class, filter)).records
        val stepCount = steps.sumOf { it.count }
        device = device || steps.any { it.metadata.dataOrigin.packageName == MI_PACKAGE }

        val heart = c.readRecords(ReadRecordsRequest(HeartRateRecord::class, filter)).records
        val heartValues = heart.flatMap { it.samples }.map { it.beatsPerMinute }
        val avgHeart = if (heartValues.isEmpty()) null else heartValues.average().roundToInt()
        device = device || heart.any { it.metadata.dataOrigin.packageName == MI_PACKAGE }

        val calories = c.readRecords(ReadRecordsRequest(ActiveCaloriesBurnedRecord::class, filter)).records
        val kcal = calories.sumOf { it.energy.inKilocalories }

        val payload = mutableMapOf<String, Any>()
        if (sleepMinutes > 0) {
            payload["sleep_hours"] = (sleepMinutes / 60.0 * 10).roundToInt() / 10.0
        }
        if (stepCount > 0) payload["steps"] = stepCount
        avgHeart?.let { payload["resting_hr"] = it }
        if (kcal > 0) payload["active_kcal"] = kcal.roundToInt()
        if (payload.isEmpty()) return null

        return HealthImport(
            payload = payload,
            sourceType = if (device) "device_measurement" else "phone_estimate",
            sourceName = if (device) "小米运动健康" else "手机",
        )
    }

    companion object {
        private const val MI_PACKAGE = "com.mi.health"
    }
}
