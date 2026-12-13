package com.teluguconnect.keyboard.ime

import android.annotation.SuppressLint
import android.content.Context
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.text.TextUtils
import android.util.TypedValue
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.WindowInsets
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT
import android.widget.LinearLayout
import android.widget.TextView

/** Callbacks from the view to the service. */
interface KeyboardActions {
    fun onKey(key: Key)
    fun onToneToggle()
    fun onResultTap(which: String)  // "telugu" | "roman"
    fun onUndo()
    fun onDismissResults()
}

/**
 * The keyboard UI, built in code: a translate bar on top, key rows below.
 * The bar shows status, the tone toggle, and (after తె) the two results.
 */
@SuppressLint("ViewConstructor", "ClickableViewAccessibility")
class KeyboardView(context: Context, private val actions: KeyboardActions) : LinearLayout(context) {
    private val dark = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES
    private val bg = if (dark) 0xFF1B1F24.toInt() else 0xFFE8EAED.toInt()
    private val keyBg = if (dark) 0xFF3A4048.toInt() else 0xFFFFFFFF.toInt()
    private val keyBgSpecial = if (dark) 0xFF2A2F36.toInt() else 0xFFC9CDD3.toInt()
    private val keyPressed = if (dark) 0xFF555D68.toInt() else 0xFFB4B9C0.toInt()
    private val fg = if (dark) 0xFFE6EDF3.toInt() else 0xFF1F2328.toInt()
    private val muted = if (dark) 0xFF9198A1.toInt() else 0xFF59636E.toInt()
    private val accent = if (dark) 0xFF818CF8.toInt() else 0xFF4338CA.toInt()
    private val accentFg = if (dark) 0xFF11131A.toInt() else Color.WHITE
    private val cardBg = if (dark) 0xFF232930.toInt() else 0xFFF6F8FA.toInt()

    private val status: TextView
    private val toneChip: TextView
    private val results: LinearLayout
    private val resultTe: TextView
    private val resultRo: TextView
    private val undoBtn: TextView
    private val keys: LinearLayout
    private val repeat = Handler(Looper.getMainLooper())

    init {
        orientation = VERTICAL
        setBackgroundColor(bg)
        setPadding(dp(4), dp(4), dp(4), dp(6))

        // ---- translate bar
        val bar = LinearLayout(context).apply {
            orientation = HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(6), 0, dp(2), 0)
        }
        status = TextView(context).apply {
            setTextColor(muted)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
            maxLines = 2
            ellipsize = TextUtils.TruncateAt.END
        }
        bar.addView(status, LayoutParams(0, dp(40), 1f).apply { gravity = Gravity.CENTER_VERTICAL })
        status.gravity = Gravity.CENTER_VERTICAL
        toneChip = pill("Casual", special = true).apply {
            contentDescription = "Tone"
            setOnClickListener { actions.onToneToggle() }
        }
        bar.addView(toneChip, LayoutParams(WRAP_CONTENT, dp(34)))
        addView(bar, LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        // ---- results (hidden until a translation arrives)
        results = LinearLayout(context).apply { orientation = VERTICAL; visibility = GONE }
        resultTe = resultCard("TELUGU", "telugu")
        resultRo = resultCard("ROMAN TELUGU", "roman")
        val resultActions = LinearLayout(context).apply { orientation = HORIZONTAL; gravity = Gravity.END }
        undoBtn = pill("Undo", special = true).apply {
            visibility = GONE
            setOnClickListener { actions.onUndo() }
        }
        val closeBtn = pill("✕", special = true).apply {
            contentDescription = "Close results"
            setOnClickListener { actions.onDismissResults() }
        }
        resultActions.addView(undoBtn, LayoutParams(WRAP_CONTENT, dp(34)).apply { marginEnd = dp(6) })
        resultActions.addView(closeBtn, LayoutParams(WRAP_CONTENT, dp(34)))
        results.addView(resultActions, LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { bottomMargin = dp(4) })
        addView(results, LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        keys = LinearLayout(context).apply { orientation = VERTICAL }
        addView(keys, LayoutParams(MATCH_PARENT, WRAP_CONTENT))

        // Android 15+ draws the keyboard under the navigation bar: keep the bottom row clear of it.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            setOnApplyWindowInsetsListener { v, insets ->
                val nav = insets.getInsets(WindowInsets.Type.navigationBars())
                v.setPadding(dp(4) + nav.left, dp(4), dp(4) + nav.right, dp(6) + nav.bottom)
                insets
            }
        }
    }

    // ------------------------------------------------------------- state
    fun setStatus(text: String, isError: Boolean = false) {
        status.text = text
        status.setTextColor(if (isError) (if (dark) 0xFFFF8A80.toInt() else 0xFFB42318.toInt()) else muted)
    }

    fun setTone(tone: String) {
        toneChip.text = if (tone == "formal") "Formal · మీరు" else "Casual · నువ్వు"
    }

    fun showResults(telugu: String?, roman: String?, primary: String) {
        resultTe.text = telugu.orEmpty()
        (resultTe.parent as View).visibility = if (telugu.isNullOrBlank()) GONE else VISIBLE
        resultRo.text = roman.orEmpty()
        (resultRo.parent as View).visibility = if (roman.isNullOrBlank()) GONE else VISIBLE
        highlight(resultTe.parent as View, primary == "telugu")
        highlight(resultRo.parent as View, primary == "roman")
        undoBtn.visibility = GONE
        results.visibility = VISIBLE
    }

    fun showUndo(visible: Boolean) {
        undoBtn.visibility = if (visible) VISIBLE else GONE
    }

    fun hideResults() {
        results.visibility = GONE
    }

    fun setKeys(rows: List<List<KeySpec>>, translateEnabled: Boolean) {
        repeat.removeCallbacksAndMessages(null)
        keys.removeAllViews()
        for (row in rows) {
            val line = LinearLayout(context).apply { orientation = HORIZONTAL }
            for (spec in row) {
                val view = keyView(spec, translateEnabled)
                line.addView(view, LayoutParams(0, dp(50), spec.weight).apply { setMargins(dp(3), dp(4), dp(3), dp(4)) })
            }
            keys.addView(line, LayoutParams(MATCH_PARENT, WRAP_CONTENT))
        }
    }

    // ------------------------------------------------------------- views
    private fun keyView(spec: KeySpec, translateEnabled: Boolean): View {
        if (spec.key == Key.Spacer) return View(context)
        val special = spec.key !is Key.Text || spec.key == Key.Space
        val isTranslate = spec.key == Key.Translate
        val enabled = !isTranslate || translateEnabled
        val normal = when {
            isTranslate -> if (enabled) accent else keyBgSpecial
            spec.key == Key.Space -> keyBg
            special -> keyBgSpecial
            else -> keyBg
        }
        return TextView(context).apply {
            text = spec.label
            contentDescription = spec.description
            gravity = Gravity.CENTER
            isAllCaps = false
            setTextColor(if (isTranslate && enabled) accentFg else if (spec.key == Key.Space) muted else fg)
            alpha = if (enabled) 1f else 0.45f
            val size = when {
                spec.key == Key.Space -> 13f
                spec.label.length > 2 -> 14f
                isTranslate -> 19f
                else -> 21f
            }
            setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
            if (isTranslate) typeface = Typeface.DEFAULT_BOLD
            background = rounded(normal)
            setOnTouchListener { v, e -> handleTouch(v, e, spec.key, normal) }
        }
    }

    private fun handleTouch(v: View, e: MotionEvent, key: Key, normal: Int): Boolean {
        when (e.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                v.background = rounded(keyPressed)
                v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP)
                if (key == Key.Backspace) {
                    actions.onKey(key)
                    repeat.postDelayed(object : Runnable {
                        override fun run() {
                            actions.onKey(Key.Backspace)
                            repeat.postDelayed(this, 60)
                        }
                    }, 400)
                }
            }
            MotionEvent.ACTION_UP -> {
                v.background = rounded(normal)
                repeat.removeCallbacksAndMessages(null)
                if (key != Key.Backspace) {
                    v.performClick()
                    actions.onKey(key)
                }
            }
            MotionEvent.ACTION_CANCEL -> {
                v.background = rounded(normal)
                repeat.removeCallbacksAndMessages(null)
            }
        }
        return true
    }

    private fun resultCard(title: String, which: String): TextView {
        val card = LinearLayout(context).apply {
            orientation = VERTICAL
            setPadding(dp(12), dp(6), dp(12), dp(8))
            background = rounded(cardBg)
            isClickable = true
            contentDescription = "Insert $title"
            setOnClickListener { actions.onResultTap(which) }
        }
        card.addView(TextView(context).apply {
            text = "$title  ·  tap to insert"
            setTextColor(muted)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f)
            typeface = Typeface.DEFAULT_BOLD
        })
        val text = TextView(context).apply {
            setTextColor(fg)
            setTextSize(TypedValue.COMPLEX_UNIT_SP, if (which == "telugu") 18f else 16f)
            maxLines = 3
            ellipsize = TextUtils.TruncateAt.END
        }
        card.addView(text)
        results.addView(card, LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply { setMargins(dp(2), dp(2), dp(2), dp(4)) })
        return text
    }

    private fun highlight(card: View, primary: Boolean) {
        card.background = rounded(cardBg, stroke = if (primary) accent else null)
    }

    private fun pill(label: String, special: Boolean) = TextView(context).apply {
        text = label
        gravity = Gravity.CENTER
        setPadding(dp(12), 0, dp(12), 0)
        setTextColor(fg)
        setTextSize(TypedValue.COMPLEX_UNIT_SP, 13f)
        background = rounded(if (special) keyBgSpecial else keyBg, radius = 17f)
        minimumWidth = dp(48)
    }

    private fun rounded(color: Int, radius: Float = 7f, stroke: Int? = null) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radius.toInt()).toFloat()
        if (stroke != null) setStroke(dp(2), stroke)
    }

    private fun dp(v: Int): Int = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v.toFloat(), resources.displayMetrics).toInt()
}
