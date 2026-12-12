class AppError(Exception):
    """Base domain error."""

    def __init__(self, message: str, status_code: int = 400, code: str = "app_error") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class AuthenticationError(AppError):
    def __init__(self, message: str = "Authentication failed.") -> None:
        super().__init__(message, status_code=401, code="authentication_error")


class AuthorizationError(AppError):
    def __init__(self, message: str = "You do not have permission to perform this action.") -> None:
        super().__init__(message, status_code=403, code="authorization_error")


class NotFoundError(AppError):
    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(message, status_code=404, code="not_found")


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict.") -> None:
        super().__init__(message, status_code=409, code="conflict")


class SecurityError(AppError):
    def __init__(self, message: str = "Security policy violation.") -> None:
        super().__init__(message, status_code=403, code="security_violation")


class SSHConnectionError(AppError):
    def __init__(self, message: str = "SSH connection failed.") -> None:
        super().__init__(message, status_code=502, code="ssh_connection_error")


class ProviderError(AppError):
    def __init__(self, message: str = "AI provider request failed.") -> None:
        super().__init__(message, status_code=502, code="ai_provider_error")
