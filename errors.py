class PipelineError(Exception):
    """An error whose message is safe and useful to show directly to the user."""

    def __init__(self, message: str, code: str = "pipeline_error"):
        super().__init__(message)
        self.message = message
        self.code = code
