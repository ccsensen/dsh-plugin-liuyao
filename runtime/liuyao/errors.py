class QueryError(ValueError):
    def __init__(self, message, *, code="INVALID_INPUT", status=422):
        super().__init__(message)
        self.code = code
        self.status = status
