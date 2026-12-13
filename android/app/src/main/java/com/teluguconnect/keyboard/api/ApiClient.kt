package com.teluguconnect.keyboard.api

import org.json.JSONException
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.SocketTimeoutException
import java.net.URL

/**
 * HTTP client for the TeluguConnect backend. Same rules as the Chrome and Windows clients
 * (shared/test-data/api-fixtures/README.md): 15 s timeout, no automatic retries, a response
 * is accepted only if it is usable, every failure becomes a user-facing [Failure].
 *
 * Blocking: call from a background thread ([TranslateRunner]).
 */
class ApiClient(
    baseUrl: String,
    accessKey: String? = null,
    private val readTimeoutMs: Int = 15_000,
    private val connectTimeoutMs: Int = 5_000,
) {
    val baseUrl: String = baseUrl.trimEnd('/')
    /** Sent as "Authorization: Bearer <key>" when set (Phase 8). Typed by the user, never built in. */
    val accessKey: String? = accessKey?.trim()?.takeIf { it.isNotEmpty() }

    fun translate(text: String, tone: String = "casual", outputFormat: String = "both"): Translation {
        val payload = JSONObject()
            .put("text", text)
            .put("target_language", "te")
            .put("output_format", outputFormat)
            .put("tone", tone)
        val body = request("POST", "/api/v1/translate", payload.toString())
        if (!validTranslation(body, outputFormat)) throw invalid()
        return Translation(
            original = body.getString("original"),
            telugu = body.optStringOrNull("telugu"),
            romanTelugu = body.optStringOrNull("roman_telugu"),
            tone = body.optString("tone", tone),
        )
    }

    fun health(): JSONObject {
        val body = request("GET", "/health", null, readTimeoutMs = 5_000)
        val status = body.optString("status")
        if ((status != "ok" && status != "degraded") || body.optJSONObject("engines") == null) {
            throw ApiException(Failure(FailureKind.INVALID_RESPONSE, "This URL is not a TeluguConnect server.", false))
        }
        return body
    }

    fun maxTextLength(): Int {
        val body = request("GET", "/api/v1/settings", null, readTimeoutMs = 5_000)
        val limits = body.optJSONObject("limits") ?: throw invalid(false)
        return limits.optInt("max_text_length", -1).takeIf { it > 0 } ?: throw invalid(false)
    }

    private fun request(method: String, path: String, json: String?, readTimeoutMs: Int = this.readTimeoutMs): JSONObject {
        if (accessKey != null && !validAccessKey(accessKey)) throw unauthorized()
        val conn = try {
            URL(baseUrl + path).openConnection() as HttpURLConnection
        } catch (e: IOException) {
            throw network()
        }
        try {
            conn.requestMethod = method
            conn.connectTimeout = connectTimeoutMs
            conn.readTimeout = readTimeoutMs
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.setRequestProperty("Accept", "application/json")
            conn.setRequestProperty("User-Agent", "TeluguConnect-Android/0.1.0")
            if (accessKey != null) conn.setRequestProperty("Authorization", "Bearer $accessKey")
            if (json != null) {
                conn.doOutput = true
                conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
                conn.outputStream.use { it.write(json.toByteArray(Charsets.UTF_8)) }
            }
            val status = conn.responseCode
            val stream = if (status >= 400) conn.errorStream else conn.inputStream
            val text = stream?.use { it.readBytes().toString(Charsets.UTF_8) } ?: ""
            val isJson = conn.contentType?.contains("application/json") == true
            val body: JSONObject? = if (isJson && text.isNotBlank()) {
                try { JSONObject(text) } catch (e: JSONException) { null }
            } else null
            return mapResponse(status, body, conn.getHeaderField("Retry-After"))
        } catch (e: SocketTimeoutException) {
            throw ApiException(Failure(FailureKind.TIMEOUT, "Translation timed out. Please try again.", true))
        } catch (e: IOException) {
            throw network()
        } finally {
            conn.disconnect()
        }
    }

    companion object {
        internal fun mapResponse(status: Int, body: JSONObject?, retryAfter: String?): JSONObject {
            if (status in 200..299) return body ?: throw invalid()
            val error = body?.optJSONObject("error")
            when {
                status == 422 -> {
                    val detail = error?.optJSONArray("details")?.optJSONObject(0)?.optString("message")
                        ?.removePrefix("Value error, ")?.trim()
                    val text = detail?.takeIf { it.isNotEmpty() } ?: error?.optString("message")?.takeIf { it.isNotEmpty() }
                        ?: "Please check your text."
                    throw ApiException(Failure(FailureKind.VALIDATION, text.replaceFirstChar { it.uppercaseChar() }, false))
                }
                status == 401 -> throw unauthorized()
                status == 413 -> throw ApiException(Failure(FailureKind.TOO_LARGE, "Message too long.", false))
                status == 429 -> {
                    val after = retryAfter?.trim()?.toIntOrNull()?.takeIf { it > 0 }
                    val msg = if (after != null) "Too many requests. Wait $after s." else "Too many requests. Wait a moment."
                    throw ApiException(Failure(FailureKind.RATE_LIMITED, msg, true, after))
                }
                status == 503 -> throw ApiException(
                    Failure(FailureKind.UNAVAILABLE, "Translator is starting or unavailable. Try again shortly.", true))
                status >= 500 && body == null -> throw network()  // proxy error page etc.
                status >= 500 -> throw ApiException(Failure(FailureKind.SERVER, "Something went wrong on the server.", true))
                else -> throw ApiException(Failure(FailureKind.SERVER, "Unexpected response ($status).", false))
            }
        }

        fun validTranslation(body: JSONObject, outputFormat: String): Boolean {
            if (body.opt("original") !is String) return false
            val te = body.opt("telugu")
            val ro = body.opt("roman_telugu")
            if (!(te == null || te == JSONObject.NULL || te is String)) return false
            if (!(ro == null || ro == JSONObject.NULL || ro is String)) return false
            if (outputFormat != "roman" && (te as? String).isNullOrBlank()) return false
            if (outputFormat != "telugu" && (ro as? String).isNullOrBlank()) return false
            return true
        }

        private val KEY_RE = Regex("[A-Za-z0-9._~+/=-]{8,200}")

        /** Access keys are plain tokens; spaces or line breaks are refused before anything is sent. */
        fun validAccessKey(key: String): Boolean = KEY_RE.matches(key)

        const val UNAUTHORIZED_MESSAGE = "Access key missing or wrong. Check Settings."

        private fun unauthorized() = ApiException(Failure(FailureKind.UNAUTHORIZED, UNAUTHORIZED_MESSAGE, false))

        private fun invalid(retryable: Boolean = true) =
            ApiException(Failure(FailureKind.INVALID_RESPONSE, "The server sent an invalid response.", retryable))

        private fun network() = ApiException(Failure(FailureKind.NETWORK, "Can't reach the TeluguConnect server.", true))
    }
}

private fun JSONObject.optStringOrNull(key: String): String? =
    if (isNull(key)) null else (opt(key) as? String)
