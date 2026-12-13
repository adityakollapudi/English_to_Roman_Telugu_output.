package com.teluguconnect.keyboard.ui

import android.app.Activity
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.TextView
import com.teluguconnect.keyboard.R
import com.teluguconnect.keyboard.api.ApiClient
import com.teluguconnect.keyboard.api.Translation
import com.teluguconnect.keyboard.core.Settings
import com.teluguconnect.keyboard.core.TextRules
import com.teluguconnect.keyboard.core.TranslateRunner

/**
 * "TeluguConnect" in the text-selection menu of any app (Android PROCESS_TEXT).
 * Choosing it is the explicit request: only the selected text is translated.
 * If the text was editable, "Replace" puts the translation back in place; otherwise "Copy".
 * No permissions needed (this replaces a "draw over other apps" overlay).
 */
class ProcessTextActivity : Activity() {
    private lateinit var settings: Settings
    private lateinit var runner: TranslateRunner
    private var source: String = ""
    private var readOnly = true
    private var result: Translation? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_process_text)
        settings = Settings(this)
        runner = TranslateRunner { ApiClient(settings.backendUrl, settings.accessKey) }
        source = intent.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT)?.toString().orEmpty()
        readOnly = intent.getBooleanExtra(Intent.EXTRA_PROCESS_TEXT_READONLY, true)

        findViewById<TextView>(R.id.source).text = source
        findViewById<Button>(R.id.toneButton).setOnClickListener {
            settings.tone = if (settings.tone == "casual") "formal" else "casual"
            translate()
        }
        findViewById<Button>(R.id.retryButton).setOnClickListener { translate() }
        findViewById<Button>(R.id.closeButton).setOnClickListener { finish() }
        for ((id, which) in listOf(R.id.useTelugu to "telugu", R.id.useRoman to "roman")) {
            findViewById<Button>(id).apply {
                text = getString(if (readOnly) R.string.copy else R.string.replace)
                setOnClickListener { use(which) }
            }
        }
        translate()
    }

    override fun onDestroy() {
        runner.shutdown()
        super.onDestroy()
    }

    private fun translate() {
        val status = findViewById<TextView>(R.id.status)
        findViewById<Button>(R.id.toneButton).text =
            getString(if (settings.tone == "formal") R.string.tone_formal else R.string.tone_casual)
        findViewById<View>(R.id.results).visibility = View.GONE
        findViewById<View>(R.id.retryButton).visibility = View.GONE
        when (val check = TextRules.checkDraft(source, TextRules.DEFAULT_MAX_LENGTH)) {
            is TextRules.DraftCheck.Problem -> {
                status.text = check.message.replace(", then tap తె", "")
                return
            }
            is TextRules.DraftCheck.Ok -> {
                status.text = getString(R.string.translating)
                runner.run({ it.translate(check.text, tone = settings.tone) }, { t ->
                    result = t
                    status.text = ""
                    findViewById<TextView>(R.id.telugu).text = t.telugu
                    findViewById<TextView>(R.id.roman).text = t.romanTelugu
                    findViewById<View>(R.id.results).visibility = View.VISIBLE
                }, { f ->
                    status.text = f.message
                    findViewById<View>(R.id.retryButton).visibility = if (f.retryable) View.VISIBLE else View.GONE
                })
            }
        }
    }

    private fun use(which: String) {
        val t = result ?: return
        val text = (if (which == "telugu") t.telugu else t.romanTelugu) ?: return
        settings.insertChoice = which
        if (readOnly) {
            (getSystemService(CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Telugu", text))
            finish()
        } else {
            setResult(RESULT_OK, Intent().putExtra(Intent.EXTRA_PROCESS_TEXT, text))
            finish()
        }
    }
}
