class InterviewError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class EngineError(Exception):
    """The interviewer could not produce the next step. Nothing was saved."""
