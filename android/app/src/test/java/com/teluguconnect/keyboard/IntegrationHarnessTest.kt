package com.teluguconnect.keyboard

import com.teluguconnect.keyboard.api.ApiClient
import com.teluguconnect.keyboard.api.ApiException
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/**
 * Phase 7: runs the shared integration cases through the keyboard's real [ApiClient].
 * Skipped in normal unit-test runs; integration/run_all.py starts it with
 *   gradlew :app:testDebugUnitTest --tests "*IntegrationHarnessTest" --rerun -Ptc.cases=... -Ptc.out=...
 */
class IntegrationHarnessTest {
    @Test
    fun runSharedCases() {
        val casesPath = System.getProperty("tc.cases").orEmpty()
        val outPath = System.getProperty("tc.out").orEmpty()
        assumeTrue("integration run only", casesPath.isNotEmpty() && outPath.isNotEmpty())

        val cases = JSONArray(File(casesPath).readText(Charsets.UTF_8))
        val results = JSONArray()
        for (i in 0 until cases.length()) results.put(runCase(cases.getJSONObject(i)))
        File(outPath).writeText(JSONObject().put("client", "android").put("results", results).toString(1), Charsets.UTF_8)
    }

    private fun runCase(c: JSONObject): JSONObject {
        val client = ApiClient(c.getString("base_url"), c.optString("access_key"), readTimeoutMs = c.getInt("timeout_ms"))
        val out = JSONObject().put("id", c.getString("id"))
        val started = System.nanoTime()
        try {
            if (c.getString("op") == "health") {
                out.put("ok", true).put("status", client.health().getString("status"))
            } else {
                val t = client.translate(c.getString("text"), c.getString("tone"), c.getString("output_format"))
                out.put("ok", true).put("original", t.original)
                    .put("telugu", t.telugu ?: JSONObject.NULL)
                    .put("roman_telugu", t.romanTelugu ?: JSONObject.NULL)
            }
        } catch (e: ApiException) {
            val f = e.failure
            out.put("ok", false).put("kind", f.kind.name.lowercase()).put("message", f.message)
                .put("retryable", f.retryable).put("retry_after", f.retryAfterSeconds ?: JSONObject.NULL)
        }
        return out.put("ms", (System.nanoTime() - started) / 1_000_000)
    }
}
