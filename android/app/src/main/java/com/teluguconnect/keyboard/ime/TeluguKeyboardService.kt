package com.teluguconnect.keyboard.ime

import android.inputmethodservice.InputMethodService
import android.os.Build
import android.text.InputType
import android.view.KeyEvent
import android.view.View
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import com.teluguconnect.keyboard.api.ApiClient
import com.teluguconnect.keyboard.api.Translation
import com.teluguconnect.keyboard.core.Settings
import com.teluguconnect.keyboard.core.TextRules
import com.teluguconnect.keyboard.core.TranslateRunner

/**
 * TeluguConnect keyboard.
 *
 * Privacy (project rule: the keyboard must not collect or transmit keystrokes):
 *  - Typing goes straight into the app's text field. Keystrokes are not stored, logged or sent.
 *  - The network is used ONLY when the user taps తె: the current draft of the focused
 *    field is read once and sent for translation.
 *  - తె is disabled in password, number, phone, email and URL fields.
 *  - The keyboard never sends a message: translation only replaces the draft. The
 *    only "send"/editor action happens when the user presses the Enter key themselves.
 */
class TeluguKeyboardService : InputMethodService(), KeyboardActions {
    private lateinit var settings: Settings
    private var client: ApiClient? = null
    private lateinit var runner: TranslateRunner
    private var view: KeyboardView? = null

    private var symbols = false
    private var shifted = false
    private var capsLock = false
    private var lastShiftTap = 0L
    private var maxLength = TextRules.DEFAULT_MAX_LENGTH

    // Translation state for the current field only.
    private var draft: String? = null           // English that was sent
    private var result: Translation? = null
    private var inserted: String? = null        // what we put in the field (for Undo)

    override fun onCreate() {
        super.onCreate()
        settings = Settings(this)
        runner = TranslateRunner { clientFor(settings.backendUrl, settings.accessKey) }
    }

    override fun onDestroy() {
        runner.shutdown()
        super.onDestroy()
    }

    private fun clientFor(url: String, key: String): ApiClient =
        client?.takeIf { it.baseUrl == url && it.accessKey == key.ifEmpty { null } } ?: ApiClient(url, key).also { client = it }

    override fun onCreateInputView(): View = KeyboardView(this, this).also { view = it }

    override fun onStartInputView(info: EditorInfo, restarting: Boolean) {
        super.onStartInputView(info, restarting)
        if (!restarting) clearTranslation()
        symbols = when (info.inputType and InputType.TYPE_MASK_CLASS) {
            InputType.TYPE_CLASS_NUMBER, InputType.TYPE_CLASS_PHONE, InputType.TYPE_CLASS_DATETIME -> true
            else -> false
        }
        capsLock = false
        view?.setTone(settings.tone)
        view?.setStatus(
            if (TextRules.translationAllowed(info.inputType)) "Type in English, then tap తె to translate."
            else "Translation is off in this field.",
        )
        updateShift()
        render()
    }

    override fun onFinishInputView(finishingInput: Boolean) {
        runner.cancelPending()
        super.onFinishInputView(finishingInput)
    }

    private fun translateAllowed(): Boolean = TextRules.translationAllowed(currentInputEditorInfo?.inputType ?: 0)

    private fun render() {
        val info = currentInputEditorInfo
        val action = (info?.imeOptions ?: 0) and EditorInfo.IME_MASK_ACTION
        val noEnter = ((info?.imeOptions ?: 0) and EditorInfo.IME_FLAG_NO_ENTER_ACTION) != 0
        val multiLine = ((info?.inputType ?: 0) and InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0
        val enter = TextRules.enterLabel(action, noEnter, multiLine)
        // Android 8.x: no 🌐 key; users switch with the system keyboard button.
        val showSwitch = Build.VERSION.SDK_INT >= Build.VERSION_CODES.P && shouldOfferSwitchingToNextInputMethod()
        val rows = if (symbols) KeyLayouts.symbols(showSwitch, enter)
        else KeyLayouts.letters(shifted || capsLock, capsLock, showSwitch, enter)
        view?.setKeys(rows, translateAllowed())
    }

    // ------------------------------------------------------------------ typing
    override fun onKey(key: Key) {
        val ic = currentInputConnection ?: return
        when (key) {
            is Key.Text -> {
                ic.commitText(key.text, 1)
                if (shifted && !capsLock) {
                    shifted = false
                    render()
                }
                if (key.text == "." || key.text == "?" || key.text == "!") updateShiftLater()
            }
            Key.Space -> {
                ic.commitText(" ", 1)
                updateShiftLater()
            }
            Key.Backspace -> {
                val selected = ic.getSelectedText(0)
                if (!selected.isNullOrEmpty()) ic.commitText("", 1) else sendDownUpKeyEvents(KeyEvent.KEYCODE_DEL)
                updateShiftLater()
            }
            Key.Enter -> handleEnter(ic)
            Key.Shift -> {
                val now = System.currentTimeMillis()
                if (now - lastShiftTap < 350) { capsLock = true; shifted = true }
                else if (capsLock) { capsLock = false; shifted = false }
                else shifted = !shifted
                lastShiftTap = now
                render()
            }
            Key.Symbols -> { symbols = true; render() }
            Key.Letters -> { symbols = false; updateShift(); render() }
            Key.Translate -> translateDraft(ic)
            Key.SwitchKeyboard -> if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) switchToNextInputMethod(false)
            Key.Spacer -> Unit
        }
    }

    /** The ONLY place an editor action (e.g. Send) can happen: the user pressed Enter. */
    private fun handleEnter(ic: InputConnection) {
        val info = currentInputEditorInfo
        val action = (info?.imeOptions ?: 0) and EditorInfo.IME_MASK_ACTION
        val noEnter = ((info?.imeOptions ?: 0) and EditorInfo.IME_FLAG_NO_ENTER_ACTION) != 0
        val multiLine = ((info?.inputType ?: 0) and InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0
        if (noEnter || multiLine || action == EditorInfo.IME_ACTION_NONE || action == EditorInfo.IME_ACTION_UNSPECIFIED) {
            ic.commitText("\n", 1)
        } else {
            ic.performEditorAction(action)
        }
    }

    private fun updateShiftLater() = view?.post { updateShift(); render() }

    private fun updateShift() {
        if (capsLock || symbols) return
        val info = currentInputEditorInfo ?: return
        val caps = currentInputConnection?.getCursorCapsMode(info.inputType) ?: 0
        shifted = caps != 0
    }

    // ------------------------------------------------------------- translation
    private fun fieldText(ic: InputConnection, limit: Int): FieldText {
        val before = ic.getTextBeforeCursor(limit + 1, 0)?.toString().orEmpty()
        val selected = ic.getSelectedText(0)?.toString().orEmpty()
        val after = ic.getTextAfterCursor(limit + 1, 0)?.toString().orEmpty()
        return FieldText(before, selected, after)
    }

    private fun translateDraft(ic: InputConnection) {
        val v = view ?: return
        if (!translateAllowed()) {
            v.setStatus("Translation is off in this field (passwords, numbers, emails, links).", isError = true)
            return
        }
        val field = fieldText(ic, maxLength)
        when (val check = TextRules.checkDraft(field.whole, maxLength)) {
            is TextRules.DraftCheck.Problem -> v.setStatus(check.message, isError = true)
            is TextRules.DraftCheck.Ok -> {
                draft = check.text
                result = null
                inserted = null
                v.hideResults()
                v.setStatus("Translating…")
                val tone = settings.tone
                runner.run(
                    { it.translate(check.text, tone = tone) },
                    { t -> onTranslated(t) },
                    { f -> v.setStatus(f.message + if (f.retryable) "  Tap తె to retry." else "", isError = true) },
                )
            }
        }
    }

    private fun onTranslated(t: Translation) {
        result = t
        view?.setStatus("Tap a result to replace your English draft. You send it.")
        view?.showResults(t.telugu, t.romanTelugu, settings.insertChoice)
    }

    override fun onResultTap(which: String) {
        val t = result ?: return
        val english = draft ?: return
        val replacement = (if (which == "telugu") t.telugu else t.romanTelugu) ?: return
        val current = inserted ?: english  // allow switching Telugu <-> Roman after inserting
        if (replaceField(current, replacement)) {
            inserted = replacement
            settings.insertChoice = which
            view?.showResults(t.telugu, t.romanTelugu, which)
            view?.showUndo(true)
            view?.setStatus("Inserted. Check it, then press WhatsApp's send button.")
        } else {
            view?.setStatus("The message changed since you tapped తె. Tap తె again.", isError = true)
        }
    }

    override fun onUndo() {
        val english = draft ?: return
        val current = inserted ?: return
        if (replaceField(current, english)) {
            inserted = null
            view?.showUndo(false)
            view?.setStatus("Restored your English text.")
        } else {
            view?.setStatus("The message changed; nothing to undo.", isError = true)
        }
    }

    override fun onDismissResults() {
        clearTranslation()
        view?.setStatus("Type in English, then tap తె to translate.")
    }

    override fun onToneToggle() {
        settings.tone = if (settings.tone == "casual") "formal" else "casual"
        view?.setTone(settings.tone)
        if (result != null && inserted == null) {
            clearTranslation()
            view?.setStatus("Tone changed. Tap తె to translate again.")
        }
    }

    private fun clearTranslation() {
        runner.cancelPending()
        draft = null
        result = null
        inserted = null
        view?.hideResults()
    }

    /** Replace the whole field with [replacement], only if it still contains [expected]. */
    private fun replaceField(expected: String, replacement: String): Boolean {
        val ic = currentInputConnection ?: return false
        val field = fieldText(ic, maxLength * 2)
        if (field.whole.trim() != expected.trim()) return false
        ic.beginBatchEdit()
        try {
            ic.finishComposingText()
            if (field.selected.isNotEmpty()) ic.commitText("", 1)
            ic.deleteSurroundingText(field.before.length, field.after.length)
            ic.commitText(replacement, 1)
        } finally {
            ic.endBatchEdit()
        }
        return true
    }

    private data class FieldText(val before: String, val selected: String, val after: String) {
        val whole: String get() = before + selected + after
    }
}
