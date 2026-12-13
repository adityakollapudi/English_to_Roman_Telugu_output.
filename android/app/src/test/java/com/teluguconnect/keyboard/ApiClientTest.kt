package com.teluguconnect.keyboard

import com.sun.net.httpserver.HttpServer
import com.teluguconnect.keyboard.api.ApiClient
import com.teluguconnect.keyboard.api.ApiException
import com.teluguconnect.keyboard.api.FailureKind
import org.json.JSONObject
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File
import java.net.InetSocketAddress
import java.net.ServerSocket

/** The API client against the shared fixtures, served by a real local HTTP server. */
class ApiClientTest {
    private val fixturesDir = File(System.getProperty("fixtures.dir")!!)
    private var server: HttpServer? = null
    private val requests = mutableListOf<Pair<String, String>>()  // path, body
    private val authHeaders = mutableListOf<String?>()

    @After
    fun stop() {
        server?.stop(0)
    }

    private fun serve(fixture: String, delayMs: Long = 0): String {
        val f = JSONObject(File(fixturesDir, "$fixture.json").readText())
        val s = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        s.createContext("/") { ex ->
            requests += ex.requestURI.path to ex.requestBody.readBytes().toString(Charsets.UTF_8)
            authHeaders += ex.requestHeaders.getFirst("Authorization")
            if (delayMs > 0) Thread.sleep(delayMs)
            val body = if (f.has("raw_body")) f.getString("raw_body") else f.get("body").toString()
            val bytes = body.toByteArray(Charsets.UTF_8)
            ex.responseHeaders.add("Content-Type", "application/json")
            f.optJSONObject("headers")?.let { h -> h.keys().forEach { k -> ex.responseHeaders.set(k, h.getString(k)) } }
            ex.sendResponseHeaders(f.getInt("status"), if (bytes.isEmpty()) -1 else bytes.size.toLong())
            if (bytes.isNotEmpty()) ex.responseBody.use { it.write(bytes) } else ex.close()
        }
        s.start()
        server = s
        return "http://127.0.0.1:${s.address.port}"
    }

    private fun expectFailure(kind: FailureKind, retryable: Boolean, contains: String, block: () -> Unit) {
        try {
            block()
            fail("expected $kind")
        } catch (e: ApiException) {
            assertEquals(kind, e.failure.kind)
            assertEquals(retryable, e.failure.retryable)
            assertTrue(e.failure.message, e.failure.message.lowercase().contains(contains.lowercase()))
        }
    }

    @Test fun allFixturesPresent() = assertTrue(fixturesDir.listFiles()!!.count { it.extension == "json" } >= 13)

    @Test fun validBoth() {
        val t = ApiClient(serve("translate_200_both")).translate("Where are you going?")
        assertEquals("ఎక్కడికి వెళుతున్నావు?", t.telugu)
        assertEquals("Ekkadiki velutunnavu?", t.romanTelugu)
    }

    @Test fun romanOnlyAcceptedOnlyWhenRequested() {
        val url = serve("translate_200_roman_only")
        assertEquals("Dhanyavaadaalu", ApiClient(url).translate("Thank you", outputFormat = "roman").romanTelugu)
        expectFailure(FailureKind.INVALID_RESPONSE, true, "invalid response") { ApiClient(url).translate("Thank you") }
    }

    @Test fun multilineEmojiUntouched() =
        assertEquals("హాయ్!\nగొప్ప పని!! 🎉", ApiClient(serve("translate_200_multiline_emoji")).translate("x").telugu)

    @Test fun errors() {
        val cases = listOf(
            Triple("error_422_validation", FailureKind.VALIDATION, false) to "Text must not be empty",
            Triple("error_413_too_large", FailureKind.TOO_LARGE, false) to "Message too long",
            Triple("error_429_rate_limited", FailureKind.RATE_LIMITED, true) to "Wait 10 s",
            Triple("error_503_engine_unavailable", FailureKind.UNAVAILABLE, true) to "starting or unavailable",
            Triple("error_503_busy", FailureKind.UNAVAILABLE, true) to "starting or unavailable",
            Triple("error_401_unauthorized", FailureKind.UNAUTHORIZED, false) to "Access key missing or wrong",
            Triple("error_500_internal", FailureKind.SERVER, true) to "went wrong",
            Triple("invalid_502_html_proxy", FailureKind.NETWORK, true) to "Can't reach",
            Triple("invalid_200_malformed_json", FailureKind.INVALID_RESPONSE, true) to "invalid response",
            Triple("invalid_200_missing_fields", FailureKind.INVALID_RESPONSE, true) to "invalid response",
            Triple("invalid_200_wrong_types", FailureKind.INVALID_RESPONSE, true) to "invalid response",
            Triple("invalid_200_empty_body", FailureKind.INVALID_RESPONSE, true) to "invalid response",
        )
        for ((c, text) in cases) {
            val url = serve(c.first)
            expectFailure(c.second, c.third, text) { ApiClient(url).translate("Hi") }
            server?.stop(0)
        }
    }

    @Test fun timeoutAndNoRetry() {
        val url = serve("translate_200_both", delayMs = 1500)
        expectFailure(FailureKind.TIMEOUT, true, "timed out") { ApiClient(url, readTimeoutMs = 300).translate("Hi") }
        assertEquals(1, requests.size)
    }

    @Test fun connectionRefused() {
        val port = ServerSocket(0).use { it.localPort }  // free port, nothing listening
        expectFailure(FailureKind.NETWORK, true, "Can't reach") { ApiClient("http://127.0.0.1:$port").translate("Hi") }
    }

    @Test fun requestShapeSendsOnlyTheText() {
        val url = serve("translate_200_both")
        ApiClient("$url/").translate("Where are you going?", tone = "formal")
        assertEquals("/api/v1/translate", requests.single().first)
        val sent = JSONObject(requests.single().second)
        assertEquals(setOf("text", "target_language", "output_format", "tone"), sent.keys().asSequence().toSet())
        assertEquals("Where are you going?", sent.getString("text"))
        assertEquals("formal", sent.getString("tone"))
    }

    @Test fun healthRejectsOtherServers() {
        val url = serve("translate_200_both")  // valid JSON but not a health response
        expectFailure(FailureKind.INVALID_RESPONSE, false, "not a TeluguConnect server") { ApiClient(url).health() }
    }

    @Test fun validTranslationRules() {
        assertTrue(ApiClient.validTranslation(JSONObject("""{"original":"a","telugu":"అ","roman_telugu":"a"}"""), "both"))
        assertFalse(ApiClient.validTranslation(JSONObject("""{"original":"a","telugu":" ","roman_telugu":"a"}"""), "both"))
        assertTrue(ApiClient.validTranslation(JSONObject("""{"original":"a","telugu":null,"roman_telugu":"a"}"""), "roman"))
    }

    // ---------------------------------------------------------------- access key (Phase 8)
    @Test fun accessKeySentAsBearer() {
        val url = serve("translate_200_both")
        ApiClient(url, " tc_abcdefgh12345678 ").translate("Hi")
        assertEquals("Bearer tc_abcdefgh12345678", authHeaders.single())
    }

    @Test fun noAuthorizationWithoutKey() {
        val url = serve("translate_200_both")
        ApiClient(url, "").translate("Hi")
        assertEquals(null, authHeaders.single())
    }

    @Test fun malformedKeyRefusedWithoutRequest() {
        val url = serve("translate_200_both")
        expectFailure(FailureKind.UNAUTHORIZED, false, "Access key") { ApiClient(url, "bad key\r\nX-Evil: 1").translate("Hi") }
        assertTrue(requests.isEmpty())
    }
}
