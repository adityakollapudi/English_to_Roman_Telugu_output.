package com.teluguconnect.keyboard.core

import android.content.Context
import android.content.SharedPreferences
import com.teluguconnect.keyboard.BuildConfig
import java.net.URI
import java.net.URISyntaxException

/** Preferences only. Never message text or translation history. */
class Settings(context: Context) {
    private val prefs = context.applicationContext.getSharedPreferences("settings", Context.MODE_PRIVATE)

    var backendUrl: String
        get() = prefs.getString(KEY_URL, null)?.let { UrlRules.normalize(it).getOrNull() } ?: BuildConfig.DEFAULT_BACKEND_URL
        set(value) = prefs.edit().putString(KEY_URL, value).apply()

    var tone: String
        get() = prefs.getString(KEY_TONE, "casual").takeIf { it == "casual" || it == "formal" } ?: "casual"
        set(value) = prefs.edit().putString(KEY_TONE, value).apply()

    var insertChoice: String
        get() = prefs.getString(KEY_INSERT, "telugu").takeIf { it == "telugu" || it == "roman" } ?: "telugu"
        set(value) = prefs.edit().putString(KEY_INSERT, value).apply()

    /** Optional access key, Keystore-encrypted at rest. Setting "" removes it. Returns false if it couldn't be stored. */
    fun setAccessKey(value: String): Boolean {
        if (value.isEmpty()) {
            prefs.edit().remove(KEY_ACCESS).apply()
            return true
        }
        val enc = KeyVault.encrypt(value) ?: return false
        prefs.edit().putString(KEY_ACCESS, enc).apply()
        return true
    }

    val accessKey: String
        get() = prefs.getString(KEY_ACCESS, null)?.let { KeyVault.decrypt(it) } ?: ""

    /** Calls [onChange] when any setting changes (e.g. the keyboard's tone chip). Returns the unsubscribe call. */
    fun observe(onChange: () -> Unit): () -> Unit {
        val listener = SharedPreferences.OnSharedPreferenceChangeListener { _, _ -> onChange() }
        prefs.registerOnSharedPreferenceChangeListener(listener)
        return { prefs.unregisterOnSharedPreferenceChangeListener(listener) }
    }

    companion object {
        private const val KEY_URL = "backend_url"
        private const val KEY_TONE = "tone"
        private const val KEY_INSERT = "insert_choice"
        private const val KEY_ACCESS = "access_key_enc"
    }
}

/** Server URL rules shared with the other clients: https, except local/LAN development servers. */
object UrlRules {
    private val PRIVATE_V4 = Regex("""^(127\.\d+\.\d+\.\d+|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)$""")

    fun isLocal(host: String): Boolean =
        host.equals("localhost", true) || host.endsWith(".local", true) || PRIVATE_V4.matches(host) || host == "[::1]" || host == "::1"

    /** Success(normalized URL) or Failure(message for the user). Never resolves DNS. */
    fun normalize(raw: String): Result<String> {
        val uri = try {
            URI(raw.trim())
        } catch (e: URISyntaxException) {
            return Result.failure(IllegalArgumentException("Enter a full URL, e.g. https://api.example.com"))
        }
        val scheme = uri.scheme?.lowercase()
        val host = uri.host
        if (scheme == null || host == null) {
            return Result.failure(IllegalArgumentException(
                if (scheme == null) "Enter a full URL, e.g. https://api.example.com" else "The URL must start with https://"))
        }
        if (scheme != "http" && scheme != "https") return Result.failure(IllegalArgumentException("The URL must start with https://"))
        if (uri.rawUserInfo != null || uri.rawQuery != null || uri.rawFragment != null) {
            return Result.failure(IllegalArgumentException("Remove credentials, ? or # from the URL."))
        }
        if (scheme == "http" && !isLocal(host)) {
            return Result.failure(IllegalArgumentException("Use https:// (plain http is only allowed for local development servers)."))
        }
        val port = if (uri.port != -1) ":${uri.port}" else ""
        return Result.success("$scheme://$host$port${uri.rawPath ?: ""}".trimEnd('/'))
    }
}
