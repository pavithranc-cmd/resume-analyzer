"""Every error the API returns on purpose: status code, short code, message."""


class ApiError(Exception):
    def __init__(self, status, code, message, retry_after=None):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.retry_after = retry_after      # seconds, sent as a Retry-After header


class LLMError(ApiError):
    """A failed LLM call. retryable = trying again may help."""
    def __init__(self, status, code, message, retryable=False, retry_after=None):
        super().__init__(status, code, message, retry_after)
        self.retryable = retryable


def llm_timeout(seconds, retryable=True):
    return LLMError(503, "llm_timeout",
                    f"The AI model did not answer within {seconds:g} seconds. "
                    "Please try again in a minute.", retryable, retry_after=60)


def llm_rate_limited(retry_after=None):
    return LLMError(503, "llm_rate_limited",
                    "The AI service is busy right now. Please try again in a minute.",
                    True, retry_after=retry_after or 60)


def llm_unreachable():
    return LLMError(503, "llm_unavailable",
                    "The AI service cannot be reached right now. Please try again in a minute.",
                    True, retry_after=60)


def llm_bad_gateway():
    return LLMError(502, "llm_error",
                    "The AI service returned an error. Please try again later.", True)


def llm_misconfigured():
    return LLMError(502, "llm_rejected",
                    "The AI service rejected our request. This is a problem on our side; "
                    "please contact the administrator.")


def llm_invalid_output(attempts):
    return LLMError(502, "llm_invalid_output",
                    f"The AI model gave an unusable answer {attempts} times. Please try "
                    "again, or have a person review this resume.")
