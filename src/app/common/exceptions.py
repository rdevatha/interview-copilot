class AppError(Exception):
    def __init__(self, message: str = "An error occurred"):
        self.message = message
        super().__init__(self.message)


class NotFoundError(AppError):
    def __init__(self, resource: str = "Resource", identifier: str = ""):
        msg = f"{resource} not found"
        if identifier:
            msg = f"{resource} '{identifier}' not found"
        super().__init__(msg)


class AuthorizationError(AppError):
    def __init__(self, message: str = "Not authorized"):
        super().__init__(message)


class ValidationError(AppError):
    def __init__(self, message: str = "Validation error"):
        super().__init__(message)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource already exists"):
        super().__init__(message)
