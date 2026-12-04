class OpticalError(ValueError):
    code = "DOMAIN"
    exit_code = 3
    def __init__(self, message, path=""):
        super().__init__(message)
        self.path = path

class SchemaError(OpticalError):
    code = "SCHEMA"
    exit_code = 2

class DomainError(OpticalError):
    pass

class SamplingError(OpticalError):
    code = "SAMPLING"

class ResourceLimitError(OpticalError):
    code = "RESOURCE_LIMIT"

class CapabilityUnavailable(OpticalError):
    code = "CAPABILITY"
    exit_code = 5

class Cancelled(OpticalError):
    code = "CANCELLED"
    exit_code = 130

class ExportError(OpticalError):
    code = "EXPORT"
    exit_code = 4
