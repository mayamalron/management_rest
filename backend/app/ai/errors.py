class AIError(Exception):
    """``code`` is stored on the invoice and translated by the app."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


NOT_CONFIGURED = "ai_not_configured"
AUTH_FAILED = "ai_auth_failed"
UNAVAILABLE = "ai_unavailable"
BAD_OUTPUT = "ai_bad_output"
NOT_AN_INVOICE = "not_an_invoice"
