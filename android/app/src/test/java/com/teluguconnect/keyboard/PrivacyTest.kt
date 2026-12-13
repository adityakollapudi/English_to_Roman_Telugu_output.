package com.teluguconnect.keyboard

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Static guards for the privacy rules. They fail if code is added that logs or stores
 * typed text, sends messages, or asks for more permissions.
 */
class PrivacyTest {
    private val src = File(System.getProperty("src.dir")!!)
    private val kotlin = src.walkTopDown().filter { it.extension == "kt" }.associate { it.name to it.readText() }
    private val manifest = File(src, "AndroidManifest.xml").readText()

    @Test fun onlyInternetPermission() {
        val perms = Regex("""uses-permission[^>]*android:name="([^"]+)"""").findAll(manifest).map { it.groupValues[1] }.toList()
        assertEquals(listOf("android.permission.INTERNET"), perms)
        assertTrue(manifest.contains("""android:allowBackup="false""""))
    }

    @Test fun releaseIsHttpsOnly() {
        val config = File(src, "res/xml/network_security_config.xml").readText()
        assertTrue(config.contains("""cleartextTrafficPermitted="false""""))
    }

    @Test fun noLoggingOfText() {
        kotlin.forEach { (name, code) ->
            assertFalse(name, Regex("""\bLog\.[vdiwe]\(|println\(|printStackTrace""").containsMatchIn(code))
        }
    }

    @Test fun nothingStoredButSettings() {
        kotlin.filterKeys { it != "Settings.kt" }.forEach { (name, code) ->
            assertFalse(name, Regex("""getSharedPreferences|openFileOutput|SQLite|Room|DataStore|FileWriter|writeText""").containsMatchIn(code))
        }
        val settings = kotlin.getValue("Settings.kt")
        assertEquals(setOf("backend_url", "tone", "insert_choice", "access_key_enc"),
            Regex("""const val KEY_\w+ = "([^"]+)"""").findAll(settings).map { it.groupValues[1] }.toSet())
    }

    @Test fun accessKeyOnlyStoredEncrypted() {
        val settings = kotlin.getValue("Settings.kt")
        // The only write of the key goes through KeyVault.encrypt; plain text is never put in prefs.
        assertTrue(Regex("""KeyVault\.encrypt\(value\)""").containsMatchIn(settings))
        assertFalse(Regex("""putString\(KEY_ACCESS, value""").containsMatchIn(settings))
        val vault = kotlin.getValue("KeyVault.kt")
        assertTrue(vault.contains("AndroidKeyStore") && vault.contains("AES/GCM/NoPadding"))
    }

    @Test fun keyboardNeverSendsByItself() {
        val ime = kotlin.getValue("TeluguKeyboardService.kt")
        // performEditorAction (e.g. Send) appears exactly once: inside handleEnter, i.e. the user's Enter key.
        assertEquals(1, Regex("""performEditorAction\(""").findAll(ime).count())
        val enterFn = ime.substringAfter("private fun handleEnter").substringBefore("\n    private fun ")
        assertTrue(enterFn.contains("performEditorAction("))
        assertFalse(Regex("""KEYCODE_ENTER|sendKeyChar\('\\n'\)""").containsMatchIn(ime))
        kotlin.filterKeys { it != "TeluguKeyboardService.kt" }.forEach { (name, code) ->
            assertFalse(name, code.contains("performEditorAction"))
        }
    }

    @Test fun networkOnlyFromTranslateTapAndSettingsTest() {
        val ime = kotlin.getValue("TeluguKeyboardService.kt")
        // The keyboard calls the runner in one place: translateDraft (the తె key).
        assertEquals(1, Regex("""runner\.run\(""").findAll(ime).count())
        val translateFn = ime.substringAfter("private fun translateDraft").substringBefore("\n    private fun ")
        assertTrue(translateFn.contains("runner.run("))
        // Typing handlers never touch the network.
        val onKey = ime.substringAfter("override fun onKey").substringBefore("\n    /**")
        assertFalse(onKey.contains("runner") || onKey.contains("ApiClient"))
    }

    @Test fun noClipboardReading() {
        kotlin.forEach { (name, code) -> assertFalse(name, code.contains("primaryClip") && !code.contains("setPrimaryClip")) }
    }
}
