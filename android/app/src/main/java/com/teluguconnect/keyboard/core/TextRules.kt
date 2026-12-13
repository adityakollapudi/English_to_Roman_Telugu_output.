package com.teluguconnect.keyboard.core

import android.text.InputType

/** Pure rules used by the keyboard; unit-tested on the JVM. */
object TextRules {
    const val DEFAULT_MAX_LENGTH = 2000

    /**
     * Fields where translation is switched off: passwords, PINs and numeric/phone/date
     * fields. In those the keyboard only types locally and the తె key is disabled.
     */
    fun translationAllowed(inputType: Int): Boolean {
        val cls = inputType and InputType.TYPE_MASK_CLASS
        val variation = inputType and InputType.TYPE_MASK_VARIATION
        if (cls != InputType.TYPE_CLASS_TEXT) return false
        return variation !in setOf(
            InputType.TYPE_TEXT_VARIATION_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_URI,
            InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS,
            InputType.TYPE_TEXT_VARIATION_WEB_EMAIL_ADDRESS,
        )
    }

    fun isPasswordField(inputType: Int): Boolean {
        val cls = inputType and InputType.TYPE_MASK_CLASS
        val variation = inputType and InputType.TYPE_MASK_VARIATION
        return (cls == InputType.TYPE_CLASS_TEXT && variation in setOf(
            InputType.TYPE_TEXT_VARIATION_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD,
            InputType.TYPE_TEXT_VARIATION_WEB_PASSWORD,
        )) || (cls == InputType.TYPE_CLASS_NUMBER && variation == InputType.TYPE_NUMBER_VARIATION_PASSWORD)
    }

    sealed interface DraftCheck {
        data class Ok(val text: String) : DraftCheck
        data class Problem(val message: String) : DraftCheck
    }

    fun checkDraft(raw: CharSequence?, maxLength: Int): DraftCheck {
        val text = raw?.toString()?.trim().orEmpty()
        return when {
            text.isEmpty() -> DraftCheck.Problem("Type your message in English first, then tap తె.")
            text.length > maxLength -> DraftCheck.Problem("Message too long (${text.length}/$maxLength).")
            text.none { it.isLetterOrDigit() } -> DraftCheck.Problem("Nothing to translate.")
            text.all { it.code in 0x0C00..0x0C7F || !it.isLetter() } -> DraftCheck.Problem("This is already Telugu.")
            else -> DraftCheck.Ok(text)
        }
    }

    /** Label for the Enter key from EditorInfo.imeOptions (action) and whether the field is multi-line. */
    fun enterLabel(action: Int, noEnterAction: Boolean, multiLine: Boolean): String =
        if (noEnterAction || multiLine) "⏎" else when (action) {
            android.view.inputmethod.EditorInfo.IME_ACTION_SEND -> "Send"
            android.view.inputmethod.EditorInfo.IME_ACTION_GO -> "Go"
            android.view.inputmethod.EditorInfo.IME_ACTION_SEARCH -> "Search"
            android.view.inputmethod.EditorInfo.IME_ACTION_NEXT -> "Next"
            android.view.inputmethod.EditorInfo.IME_ACTION_DONE -> "Done"
            else -> "⏎"
        }
}
