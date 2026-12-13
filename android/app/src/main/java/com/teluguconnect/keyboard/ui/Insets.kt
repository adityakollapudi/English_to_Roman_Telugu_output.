package com.teluguconnect.keyboard.ui

import android.os.Build
import android.view.View
import android.view.WindowInsets

/**
 * Android 15+ draws apps edge-to-edge: keep content clear of the status/navigation bars and the
 * keyboard. The padding goes on the root's parent so the root (a ScrollView) really shrinks when
 * the keyboard opens; a ScrollView that shrinks scrolls the focused field into view by itself
 * (its own padding would not: ScrollView ignores padding when deciding what is visible).
 */
fun applySystemBarInsets(root: View) {
    if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return  // older versions resize the window themselves
    val host = root.parent as? View ?: root
    root.setOnApplyWindowInsetsListener { _, insets ->
        val bars = insets.getInsets(WindowInsets.Type.systemBars() or WindowInsets.Type.ime() or WindowInsets.Type.displayCutout())
        host.setPadding(bars.left, bars.top, bars.right, bars.bottom)
        insets
    }
    root.requestApplyInsets()
}
