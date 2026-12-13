import java.net.URI
import java.util.Properties

plugins {
    id("com.android.application")
}

// Release settings (Phase 8), never committed:
//   -PbackendUrl=https://api.example.com          default server baked into the release build
//   android/keystore.properties                    storeFile, storePassword, keyAlias, keyPassword
val releaseBackendUrl = (project.findProperty("backendUrl") as String?)?.trim()?.trimEnd('/').orEmpty()
val keystoreProps = rootProject.file("keystore.properties").takeIf { it.isFile }?.let { f ->
    Properties().apply { f.inputStream().use { load(it) } }
}

android {
    namespace = "com.teluguconnect.keyboard"
    compileSdk {
        version = release(36)
    }

    defaultConfig {
        applicationId = "com.teluguconnect.keyboard"
        minSdk = 26
        targetSdk = 36
        versionCode = 1
        versionName = "0.1.0"
    }

    signingConfigs {
        if (keystoreProps != null) {
            create("release") {
                storeFile = rootProject.file(keystoreProps.getProperty("storeFile"))
                storePassword = keystoreProps.getProperty("storePassword")
                keyAlias = keystoreProps.getProperty("keyAlias")
                keyPassword = keystoreProps.getProperty("keyPassword")
            }
        }
    }

    buildTypes {
        debug {
            // Emulator: 10.0.2.2 is the PC's localhost. A real phone needs the PC's LAN IP (set in the app).
            buildConfigField("String", "DEFAULT_BACKEND_URL", "\"http://10.0.2.2:8000\"")
            applicationIdSuffix = ".debug"
        }
        release {
            buildConfigField("String", "DEFAULT_BACKEND_URL", "\"${releaseBackendUrl.ifEmpty { "https://api.example.com" }}\"")
            signingConfig = signingConfigs.findByName("release")  // unsigned if keystore.properties is missing
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }
    buildFeatures {
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    testOptions {
        unitTests.isReturnDefaultValues = true
    }
}

// A release build must point at a real https server.
tasks.matching { it.name == "preReleaseBuild" }.configureEach {
    doFirst {
        val uri = runCatching { URI(releaseBackendUrl) }.getOrNull()
        require(uri != null && uri.scheme == "https" && !uri.host.isNullOrEmpty() && uri.rawQuery == null && uri.rawUserInfo == null) {
            "Release builds need -PbackendUrl=https://your-server (got '$releaseBackendUrl')"
        }
    }
}

tasks.withType<Test>().configureEach {
    // Shared fixtures used by every client (Chrome, Windows, Android).
    systemProperty("fixtures.dir", rootProject.file("../shared/test-data/api-fixtures").absolutePath)
    systemProperty("src.dir", project.file("src/main").absolutePath)
    // Phase 7 cross-client run (integration/run_all.py); empty in normal runs, so the harness is skipped.
    systemProperty("tc.cases", (project.findProperty("tc.cases") as String?).orEmpty())
    systemProperty("tc.out", (project.findProperty("tc.out") as String?).orEmpty())
}

dependencies {
    // No third-party runtime libraries: HTTP via HttpURLConnection, JSON via the platform's org.json.
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20250517")  // real org.json for JVM unit tests (Android's is stubbed)
}
