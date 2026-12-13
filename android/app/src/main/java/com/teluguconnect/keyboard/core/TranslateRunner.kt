package com.teluguconnect.keyboard.core

import android.os.Handler
import android.os.Looper
import com.teluguconnect.keyboard.api.ApiClient
import com.teluguconnect.keyboard.api.ApiException
import com.teluguconnect.keyboard.api.Failure
import com.teluguconnect.keyboard.api.FailureKind
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/**
 * Runs API calls on one background thread and delivers results on the main thread.
 * Only the newest request's result is delivered (older ones are dropped).
 * Nothing is logged and nothing is stored.
 */
class TranslateRunner(private val clientProvider: () -> ApiClient) {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor { r -> Thread(r, "tc-api").apply { isDaemon = true } }
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var latest = 0

    fun <T> run(call: (ApiClient) -> T, onOk: (T) -> Unit, onError: (Failure) -> Unit): Int {
        val id = ++latest
        executor.execute {
            val outcome: Result<T> = try {
                Result.success(call(clientProvider()))
            } catch (e: ApiException) {
                Result.failure(e)
            } catch (e: Exception) {
                Result.failure(ApiException(Failure(FailureKind.SERVER, "Something went wrong.", true)))
            }
            main.post {
                if (id != latest) return@post  // superseded
                outcome.fold(onOk) { onError((it as ApiException).failure) }
            }
        }
        return id
    }

    /** Drop any pending result (e.g. the keyboard moved to another field). */
    fun cancelPending() {
        latest++
    }

    fun shutdown() {
        executor.shutdownNow()
    }
}
