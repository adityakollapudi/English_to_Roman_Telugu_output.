# Phase 6 – Android keyboard

## 1. What it does

**TeluguConnect Keyboard** is an English keyboard with a **తె** key, and it works in WhatsApp or any other app:

1. Type your message in English, as usual.
2. Tap **తె**. The text in the current box goes to the TeluguConnect server, and two results appear above the keys:
   - **Telugu**, for example ఎక్కడికి వెళుతున్నావు?
   - **Roman Telugu**, for example Ekkadiki velutunnavu?
3. Tap a result to replace your English draft with it. Tap the other one to switch, or **Undo** to restore the English.
4. **You press Send.** The keyboard never sends anything itself.

The tone chip on the keyboard switches between **Casual · నువ్వు** and **Formal · మీరు**.

The app also adds **TeluguConnect** to Android's text-selection menu, which replaces the brief's "overlay" in a way that needs no extra permission. Select English text in any app, open the ⋮ menu and choose **TeluguConnect**. A dialog shows both results:
- **Replace** swaps them in for the selection, when the text is editable.
- **Copy** copies them, when the selection is read-only, such as a received message.

| Keyboard results | Selection menu |
|---|---|
| ![keyboard](images/android-keyboard-results.png) | ![selection](images/android-process-text.png) |

Requirements: Android 8.0 (API 26) or later. Tested on an Android 16 emulator.

## 2. Build and install

You need Android Studio, which provides the JDK (its bundled JBR) and the SDK.

```powershell
cd android
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
.\gradlew.bat assembleDebug
```

Expected result: `BUILD SUCCESSFUL`, and `app\build\outputs\apk\debug\app-debug.apk` (about 1 MB).

Install it on a phone with USB debugging turned on, or on an emulator:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install -r app\build\outputs\apk\debug\app-debug.apk
```

You can also open the `android` folder in Android Studio and press ▶ Run.

The debug build installs as `com.teluguconnect.keyboard.debug`, so it can sit next to a release build.

### Turn the keyboard on

1. Open **TeluguConnect** from the app list.
2. **1. Enable the keyboard** → *Open keyboard settings* → turn on **TeluguConnect Keyboard**. Android warns that any keyboard can collect what you type; section 4 explains what this one actually does.
3. **2. Choose it** → *Choose keyboard* → **TeluguConnect Keyboard**. Both steps should show **✓ Done**.

## 3. Connect to the server

| Where the app runs | Server URL |
|---|---|
| Emulator, with the backend on this PC | `http://10.0.2.2:8000` (the debug default) |
| Phone on the same Wi-Fi as this PC | `http://<PC's IP>:8000`, with the backend started using `--host 0.0.0.0` |
| Production | `https://your-server` (release builds accept https only) |

To reach the backend from a phone on your Wi-Fi:

```powershell
cd backend
.\.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
ipconfig   # use the IPv4 address of your Wi-Fi adapter
```

Windows Firewall will ask the first time; allow **Private networks** only.

Then, in the app, enter the URL and tap **Test & save**. Expected: "Connected (ok, API 0.1.0)". The app saves a URL only after a successful health check.

URL rules, the same as the other clients:
- https is required, except for localhost and private-network addresses (`10.x`, `192.168.x`, `172.16–31.x`, `*.local`).
- No user name or password, query string or fragment.
- Plain http is allowed only in **debug** builds. The release build's network security config blocks cleartext.

## 4. Privacy and security

| Rule from the brief | How the keyboard follows it |
|---|---|
| Don't collect or transmit keystrokes | Typing goes straight into the text box with `commitText`. Nothing is buffered, logged or stored. |
| Send only text explicitly submitted | The network is used only when you tap **తె** (and by **Test & save** on the setup screen). Unit test `PrivacyTest.networkOnlyFromTranslateTapAndSettingsTest` checks this. |
| Never send messages automatically | `performEditorAction` (which is what "Send" is) is called in exactly one place: your own tap on the Enter key. Inserting a result only replaces the draft. Test: `keyboardNeverSendsByItself`. |
| Sensitive fields | **తె** is turned off in password, PIN, number, phone, email and URL fields (`TextRules.translationAllowed`). |
| Don't overwrite what you typed | A result replaces the draft only if the box still contains the exact text that was translated. If you edited it in the meantime, nothing is overwritten. |
| No history by default | Nothing is stored except three settings: server URL, tone and highlighted result. Settings are excluded from backup and device transfer. |
| Logging without message content | The app has no logging at all (`noLoggingOfText`). |
| Minimal permissions | `INTERNET` only (`onlyInternetPermission`). No overlay, accessibility, contacts or storage permission. |
| No secrets in the client | The app holds no API key. Put authentication or rate limits on the server or a reverse proxy. |
| Secure communication | https is required for remote servers. The release build forbids cleartext, and redirects are not followed. |

Same behaviour as the other clients: a 15 s timeout, no automatic retries, strict response checks, and these error messages:
- invalid input: the server's own message
- 413: "Message too long"
- 429: "Wait N s"
- 503: "starting or unavailable"
- otherwise: "Can't reach the TeluguConnect server."

## 5. Tests

Unit tests run on the JVM, with no device needed:

```powershell
cd android
.\gradlew.bat testDebugUnitTest lintDebug
```

Expected result: 24 tests passed, and lint reports 0 errors.

| Test class | Covers |
|---|---|
| `ApiClientTest` | All 13 shared fixtures (`shared/test-data/api-fixtures`) from a real local HTTP server; timeout with no retry; connection refused; the request carries only text, language, format and tone; the health check rejects servers that aren't TeluguConnect |
| `UrlRulesTest` | Accepted and rejected server URLs |
| `TextRulesTest` | Field types where translation is allowed or blocked; draft checks (empty, too long, emoji-only, already Telugu); Enter-key label |
| `KeyLayoutsTest` | All letters present, special keys, TalkBack labels, symbols page |
| `PrivacyTest` | Static guards: INTERNET only, https-only release, no logging, nothing stored but settings, no auto-send, network calls only from తె, no clipboard reading |

End-to-end check on an emulator or phone, with the backend running:

```powershell
python android\scripts\emulator_check.py --shots android\build\shots
```

The script installs the APK, enables and selects the keyboard, saves the server URL, types "Where are you going?" using the keyboard's own keys, taps తె, inserts Telugu, switches to Roman, undoes, confirms an edited draft is not overwritten, and tests the selection menu.

Expected: `ALL PASSED` (17 checks).

On an emulator, start it with a cold boot (`-no-snapshot`) if the keyboard won't register. The script also turns on "show on-screen keyboard with a hardware keyboard", because emulators report a hardware keyboard.

## 6. Manual checklist (real phone + WhatsApp)

1. Install the APK, enable and choose the keyboard, then set the server URL and **Test & save** until it says Connected.
2. In WhatsApp, open a chat and type `Where are you going?`, then tap **తె**. Telugu and Roman results should appear in about 1–3 s.
3. Tap **Telugu**. The draft becomes ఎక్కడికి వెళుతున్నావు? and **nothing is sent**.
4. Tap **Roman Telugu**. The draft switches. Then tap **Undo** to get the English back.
5. Switch the tone chip to **Formal** and tap **తె** again. The result should use మీరు forms.
6. Type a new draft, tap **తె**, then edit the draft *before* tapping a result. The draft must not be overwritten.
7. Long-press a received English message → ⋮ → **TeluguConnect**. You should get a dialog with **Copy** buttons.
8. Go to a password field, for example a login screen. **తె** must be greyed out and say translation is off.
9. Turn the server off and tap **తె**. You should see "Can't reach the TeluguConnect server.", and the draft stays unchanged.
10. Press **Send** yourself, and check that the Telugu message arrives intact.

## 7. Common errors

| Problem | Fix |
|---|---|
| *TeluguConnect Keyboard* missing from the keyboard list | Reinstall, then reopen the app. On an emulator, cold-boot it (`emulator -avd <name> -no-snapshot`). |
| The keyboard switches back to Gboard | Android does this when the app is updated or force-stopped. Choose it again with step 2 in the app. |
| No keyboard appears on the emulator | Settings → System → Keyboard → *On-screen keyboard* → turn on "Use on-screen keyboard" (or `adb shell settings put secure show_ime_with_hard_keyboard 1`). |
| "Can't reach the TeluguConnect server." | Emulator: use `10.0.2.2`, not `127.0.0.1`. Phone: start the backend with `--host 0.0.0.0`, use the PC's Wi-Fi IP, allow it through the firewall, and keep both on the same network. |
| "https is required for this server" | Remote servers need https. Plain http works only for local or private addresses, in debug builds. |
| Translation is off in this field | Expected in password, number, phone, email and URL fields. |
| The tone chip and setup screen disagree | They share one setting; reopen the setup screen and it will match. |
| `SDK location not found` while building | Create `android/local.properties` with `sdk.dir=C\:\\Users\\<you>\\AppData\\Local\\Android\\Sdk`. |
| `JAVA_HOME is not set` | Use Android Studio's JBR, as shown in section 2. |

## 8. Release build

`.\gradlew.bat assembleRelease` produces an R8-minified, unsigned APK of about 130 KB.

Before publishing:
1. Set `DEFAULT_BACKEND_URL` for the release build in `app/build.gradle.kts`. It's currently the placeholder `https://api.example.com`.
2. Sign the APK with your own key (Android Studio → *Build → Generate Signed App Bundle/APK*). Never commit the keystore.
3. Play Store: declare the keyboard in the Data safety form as "text sent to your server only when the user taps translate; not stored".

## Phase 8: access key and release build

- **Access key:** the setup screen has an *Access key* field under the server URL. Test & save checks it
  with the server, then stores it **encrypted with the Android Keystore** (AES-GCM). Only the ciphertext is
  in the app's private settings, which are excluded from backups.
- **Release:** `.\gradlew.bat assembleRelease -PbackendUrl=https://your-server`. The build refuses to run
  without an https URL. It signs with `android\keystore.properties` (git-ignored; see
  [deployment.md](deployment.md) §5 for creating the signing key).
- **Emulator check with a key:** `$env:TC_ACCESS_KEY='tc_…'; py android\scripts\emulator_check.py --url http://10.0.2.2:<port>` adds 2 checks (19 in total). It confirms the key is accepted and stored only encrypted.
