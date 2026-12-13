package com.teluguconnect.keyboard.api

enum class FailureKind { VALIDATION, UNAUTHORIZED, TOO_LARGE, RATE_LIMITED, UNAVAILABLE, SERVER, INVALID_RESPONSE, TIMEOUT, NETWORK }

/** Everything that can go wrong, already mapped to what the user should see. */
data class Failure(
    val kind: FailureKind,
    val message: String,
    val retryable: Boolean,
    val retryAfterSeconds: Int? = null,
)

class ApiException(val failure: Failure) : Exception(failure.message)

data class Translation(
    val original: String,
    val telugu: String?,
    val romanTelugu: String?,
    val tone: String,
)
