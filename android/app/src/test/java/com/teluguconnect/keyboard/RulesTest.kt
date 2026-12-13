package com.teluguconnect.keyboard

import android.text.InputType
import android.view.inputmethod.EditorInfo
import com.teluguconnect.keyboard.core.TextRules
import com.teluguconnect.keyboard.core.UrlRules
import com.teluguconnect.keyboard.ime.Key
import com.teluguconnect.keyboard.ime.KeyLayouts
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UrlRulesTest {
    @Test fun accepted() {
        mapOf(
            "http://10.0.2.2:8000" to "http://10.0.2.2:8000",
            "http://127.0.0.1:8000/" to "http://127.0.0.1:8000",
            "http://192.168.1.20:8000" to "http://192.168.1.20:8000",
            "http://172.20.0.5:8000" to "http://172.20.0.5:8000",
            "https://api.example.com/" to "https://api.example.com",
            "  https://api.example.com/tc  " to "https://api.example.com/tc",
        ).forEach { (raw, url) -> assertEquals(raw, url, UrlRules.normalize(raw).getOrThrow()) }
    }

    @Test fun rejected() {
        mapOf(
            "api.example.com" to "full URL",
            "http://api.example.com" to "https",
            "http://172.40.0.5:8000" to "https",
            "ftp://example.com" to "https",
            "https://user:pw@api.example.com" to "credentials",
            "https://api.example.com/?key=1" to "credentials",
        ).forEach { (raw, reason) ->
            val r = UrlRules.normalize(raw)
            assertTrue(raw, r.isFailure && r.exceptionOrNull()!!.message!!.contains(reason))
        }
    }
}

class TextRulesTest {
    private val text = InputType.TYPE_CLASS_TEXT

    @Test fun translationOnlyInOrdinaryTextFields() {
        assertTrue(TextRules.translationAllowed(text or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES))
        assertTrue(TextRules.translationAllowed(text or InputType.TYPE_TEXT_VARIATION_SHORT_MESSAGE))
        for (t in listOf(
            text or InputType.TYPE_TEXT_VARIATION_PASSWORD,
            text or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD,
            text or InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD,
            text or InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS,
            text or InputType.TYPE_TEXT_VARIATION_URI,
            InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD,
            InputType.TYPE_CLASS_PHONE,
            0,
        )) assertFalse("inputType=$t", TextRules.translationAllowed(t))
        assertTrue(TextRules.isPasswordField(InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_VARIATION_PASSWORD))
    }

    @Test fun draftChecks() {
        assertEquals(TextRules.DraftCheck.Ok("Hi there"), TextRules.checkDraft("  Hi there \n", 2000))
        assertTrue(TextRules.checkDraft("", 2000) is TextRules.DraftCheck.Problem)
        assertTrue(TextRules.checkDraft("👍", 2000) is TextRules.DraftCheck.Problem)
        assertTrue(TextRules.checkDraft("నేను వస్తాను", 2000) is TextRules.DraftCheck.Problem)
        assertTrue(TextRules.checkDraft("a".repeat(2001), 2000) is TextRules.DraftCheck.Problem)
        assertEquals(TextRules.DraftCheck.Ok("అమ్మ said hi"), TextRules.checkDraft("అమ్మ said hi", 2000))
    }

    @Test fun enterKeyLabel() {
        assertEquals("Send", TextRules.enterLabel(EditorInfo.IME_ACTION_SEND, noEnterAction = false, multiLine = false))
        assertEquals("⏎", TextRules.enterLabel(EditorInfo.IME_ACTION_SEND, noEnterAction = false, multiLine = true))
        assertEquals("⏎", TextRules.enterLabel(EditorInfo.IME_ACTION_SEND, noEnterAction = true, multiLine = false))
    }
}

class KeyLayoutsTest {
    @Test fun lettersHaveAllKeysAndTranslate() {
        val rows = KeyLayouts.letters(shifted = false, capsLock = false, showSwitch = true, enterLabel = "⏎")
        val letters = rows.flatten().mapNotNull { (it.key as? Key.Text)?.text }.filter { it.single().isLetter() }
        assertEquals(('a'..'z').map { it.toString() }.toSet(), letters.toSet())
        val all = rows.flatten().map { it.key }
        listOf(Key.Shift, Key.Backspace, Key.Space, Key.Enter, Key.Symbols, Key.Translate, Key.SwitchKeyboard)
            .forEach { assertTrue("$it", it in all) }
        assertTrue(rows.flatten().all { it.description.isNotEmpty() || it.key == Key.Spacer })  // TalkBack labels
    }

    @Test fun shiftedAndSymbols() {
        val upper = KeyLayouts.letters(shifted = true, capsLock = false, showSwitch = false, enterLabel = "Send")
        assertTrue(upper.flatten().any { it.key == Key.Text("Q") })
        assertFalse(upper.flatten().any { it.key == Key.SwitchKeyboard })
        val sym = KeyLayouts.symbols(showSwitch = false, enterLabel = "⏎").flatten().map { it.key }
        assertTrue(Key.Text("₹") in sym && Key.Text("7") in sym && Key.Letters in sym && Key.Translate in sym)
    }
}
