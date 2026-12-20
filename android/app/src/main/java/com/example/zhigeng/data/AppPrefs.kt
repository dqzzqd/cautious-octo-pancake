package com.example.zhigeng.data

import android.content.Context
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.first

private val Context.dataStore by preferencesDataStore(name = "zhigeng_prefs")

class AppPrefs(private val context: Context) {
    private val participantKey = stringPreferencesKey("participant_id")
    private val sessionKey = stringPreferencesKey("session_id")
    private val apiKey = stringPreferencesKey("api_base")
    private val agreedKey = booleanPreferencesKey("agreed")
    private val promptKey = booleanPreferencesKey("feedback_prompt_enabled")
    private val dismissedKey = stringPreferencesKey("feedback_prompt_dismissed")

    suspend fun participantId(): String? = context.dataStore.data.first()[participantKey]
    suspend fun sessionId(): String? = context.dataStore.data.first()[sessionKey]
    suspend fun apiBase(): String? = context.dataStore.data.first()[apiKey]
    suspend fun agreed(): Boolean = context.dataStore.data.first()[agreedKey] == true
    suspend fun promptEnabled(): Boolean = context.dataStore.data.first()[promptKey] ?: true
    suspend fun dismissedDate(): String? = context.dataStore.data.first()[dismissedKey]

    suspend fun setParticipantId(value: String) {
        context.dataStore.edit { it[participantKey] = value }
    }

    suspend fun setSessionId(value: String) {
        context.dataStore.edit { it[sessionKey] = value }
    }

    suspend fun setApiBase(value: String) {
        context.dataStore.edit { it[apiKey] = value }
    }

    suspend fun setAgreed() {
        context.dataStore.edit { it[agreedKey] = true }
    }

    suspend fun setPromptEnabled(value: Boolean) {
        context.dataStore.edit { it[promptKey] = value }
    }

    suspend fun setDismissedDate(value: String) {
        context.dataStore.edit { it[dismissedKey] = value }
    }

    suspend fun clear() {
        context.dataStore.edit { it.clear() }
    }
}
