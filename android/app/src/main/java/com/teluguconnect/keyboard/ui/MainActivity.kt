package com.teluguconnect.keyboard.ui

import android.app.Activity
import android.content.Intent
import android.graphics.Typeface
import android.os.Build
import android.os.Bundle
import android.provider.Settings as AndroidSettings
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.RadioGroup
import android.widget.TextView
import com.teluguconnect.keyboard.BuildConfig
import com.teluguconnect.keyboard.R
import com.teluguconnect.keyboard.api.ApiClient
import com.teluguconnect.keyboard.api.ApiException
import com.teluguconnect.keyboard.api.Failure
import com.teluguconnect.keyboard.api.FailureKind
import com.teluguconnect.keyboard.core.Settings
import com.teluguconnect.keyboard.core.TranslateRunner
import com.teluguconnect.keyboard.core.UrlRules

/** Setup: enable + choose the keyboard, set the server, defaults, privacy, a box to try it. */
class MainActivity : Activity() {
    private lateinit var settings: Settings
    private lateinit var runner: TranslateRunner
    private var testUrl: String = ""
    private var testKey: String = ""
    private var stopObserving: () -> Unit = {}

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        applySystemBarInsets(findViewById(R.id.root))
        settings = Settings(this)
        runner = TranslateRunner { ApiClient(testUrl, testKey) }

        findViewById<Button>(R.id.enableButton).setOnClickListener {
            startActivity(Intent(AndroidSettings.ACTION_INPUT_METHOD_SETTINGS))
        }
        findViewById<Button>(R.id.chooseButton).setOnClickListener {
            (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).showInputMethodPicker()
        }

        val url = findViewById<EditText>(R.id.urlInput)
        url.setText(settings.backendUrl)
        val key = findViewById<EditText>(R.id.keyInput)
        key.setText(settings.accessKey)
        key.typeface = Typeface.DEFAULT  // password fields default to monospace
        findViewById<TextView>(R.id.urlHint).text = getString(R.string.url_hint, BuildConfig.DEFAULT_BACKEND_URL)
        findViewById<Button>(R.id.testButton).setOnClickListener {
            // Close the keyboard so the result below the button is visible.
            (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(url.windowToken, 0)
            url.clearFocus()
            key.clearFocus()
            testAndSave(url.text.toString(), key.text.toString().trim())
        }

        refreshDefaults()
        stopObserving = settings.observe { refreshDefaults() }
        findViewById<RadioGroup>(R.id.toneGroup).setOnCheckedChangeListener { _, id ->
            settings.tone = if (id == R.id.toneFormal) "formal" else "casual"
        }
        findViewById<RadioGroup>(R.id.insertGroup).setOnCheckedChangeListener { _, id ->
            settings.insertChoice = if (id == R.id.insertRoman) "roman" else "telugu"
        }
    }

    override fun onResume() {
        super.onResume()
        refreshSteps()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        if (hasFocus) {
            refreshSteps()  // the keyboard picker is a dialog: no onResume after it
            refreshDefaults()  // the tone can also be changed from the keyboard's chip
        }
    }

    override fun onDestroy() {
        stopObserving()
        runner.shutdown()
        super.onDestroy()
    }

    private fun refreshDefaults() {
        val tone = if (settings.tone == "formal") R.id.toneFormal else R.id.toneCasual
        findViewById<RadioGroup>(R.id.toneGroup).let { if (it.checkedRadioButtonId != tone) it.check(tone) }
        val insert = if (settings.insertChoice == "roman") R.id.insertRoman else R.id.insertTelugu
        findViewById<RadioGroup>(R.id.insertGroup).let { if (it.checkedRadioButtonId != insert) it.check(insert) }
    }

    private fun refreshSteps() {
        val imm = getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager
        val enabled = imm.enabledInputMethodList.any { it.packageName == packageName }
        val selected = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            imm.currentInputMethodInfo?.packageName == packageName
        } else {
            AndroidSettings.Secure.getString(contentResolver, AndroidSettings.Secure.DEFAULT_INPUT_METHOD).orEmpty()
                .startsWith("$packageName/")
        }
        showState(findViewById(R.id.enableState), enabled)
        showState(findViewById(R.id.chooseState), selected)
        findViewById<Button>(R.id.chooseButton).isEnabled = enabled
        findViewById<View>(R.id.tryBox).visibility = if (selected) View.VISIBLE else View.GONE
    }

    private fun showState(view: TextView, done: Boolean) {
        view.text = getString(if (done) R.string.done else R.string.todo)
        view.setTextColor(getColor(if (done) R.color.ok else R.color.muted))
    }

    private fun testAndSave(raw: String, key: String) {
        val status = findViewById<TextView>(R.id.urlStatus)
        val button = findViewById<Button>(R.id.testButton)
        fun fail(message: String) {
            status.text = message
            status.setTextColor(getColor(R.color.error))
        }
        val normalized = UrlRules.normalize(raw)
        val url = normalized.getOrElse {
            fail(it.message ?: "")
            return
        }
        if (key.isNotEmpty() && !ApiClient.validAccessKey(key)) {
            fail(getString(R.string.key_bad))
            return
        }
        testUrl = url
        testKey = key
        button.isEnabled = false
        status.text = getString(R.string.testing)
        status.setTextColor(getColor(R.color.muted))
        val needsKey = getString(R.string.key_needed)
        runner.run({ client ->
            val body = client.health()
            if (body.optBoolean("auth_required") && key.isEmpty()) {
                throw ApiException(Failure(FailureKind.UNAUTHORIZED, needsKey, false))
            }
            if (key.isNotEmpty()) client.maxTextLength()  // needs the key when the server requires one
            body
        }, { body ->
            button.isEnabled = true
            if (!settings.setAccessKey(key)) {
                fail(getString(R.string.not_saved, getString(R.string.key_not_stored)))
                return@run
            }
            settings.backendUrl = url
            findViewById<EditText>(R.id.urlInput).setText(url)
            val note = if (url.startsWith("http://")) getString(R.string.http_note) else ""
            val keyNote = if (key.isNotEmpty() && body.optBoolean("auth_required")) getString(R.string.key_accepted) else ""
            status.text = getString(R.string.connected, body.optString("status"), body.optString("version")) + keyNote + note
            status.setTextColor(getColor(if (body.optString("status") == "ok") R.color.ok else R.color.warn))
        }, { failure ->
            button.isEnabled = true
            fail(getString(R.string.not_saved, failure.message))
        })
    }
}
