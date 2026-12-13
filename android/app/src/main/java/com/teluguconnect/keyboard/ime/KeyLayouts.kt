package com.teluguconnect.keyboard.ime

sealed interface Key {
    data class Text(val text: String) : Key
    data object Shift : Key
    data object Backspace : Key
    data object Space : Key
    data object Enter : Key
    data object Symbols : Key
    data object Letters : Key
    data object Translate : Key
    data object SwitchKeyboard : Key
    data object Spacer : Key
}

data class KeySpec(val key: Key, val label: String, val weight: Float = 1f, val description: String = label)

/** Key rows for the English keyboard. Pure data so it can be unit-tested. */
object KeyLayouts {
    private fun chars(s: String, shifted: Boolean) = s.map {
        val t = if (shifted) it.uppercase() else it.toString()
        KeySpec(Key.Text(t), t)
    }

    private fun bottomRow(modeKey: KeySpec, showSwitch: Boolean, enterLabel: String): List<KeySpec> = buildList {
        add(modeKey)
        if (showSwitch) add(KeySpec(Key.SwitchKeyboard, "🌐", 1f, "Switch keyboard"))
        add(KeySpec(Key.Text(","), ","))
        add(KeySpec(Key.Translate, "తె", 1.2f, "Translate draft to Telugu"))
        add(KeySpec(Key.Space, "English", if (showSwitch) 3.3f else 4.3f, "Space"))
        add(KeySpec(Key.Text("."), "."))
        add(KeySpec(Key.Enter, enterLabel, 1.5f, if (enterLabel == "⏎") "Enter" else enterLabel))
    }

    fun letters(shifted: Boolean, capsLock: Boolean, showSwitch: Boolean, enterLabel: String): List<List<KeySpec>> = listOf(
        chars("qwertyuiop", shifted),
        listOf(KeySpec(Key.Spacer, "", 0.5f)) + chars("asdfghjkl", shifted) + KeySpec(Key.Spacer, "", 0.5f),
        listOf(KeySpec(Key.Shift, if (capsLock) "⇪" else "⇧", 1.5f, if (capsLock) "Caps lock on" else "Shift")) +
            chars("zxcvbnm", shifted) + KeySpec(Key.Backspace, "⌫", 1.5f, "Delete"),
        bottomRow(KeySpec(Key.Symbols, "?123", 1.5f, "Symbols"), showSwitch, enterLabel),
    )

    fun symbols(showSwitch: Boolean, enterLabel: String): List<List<KeySpec>> = listOf(
        chars("1234567890", false),
        chars("@#₹_&-+()/", false),
        chars("%*\"':;!?=", false) + KeySpec(Key.Backspace, "⌫", 1f, "Delete"),
        bottomRow(KeySpec(Key.Letters, "ABC", 1.5f, "Letters"), showSwitch, enterLabel),
    )
}
