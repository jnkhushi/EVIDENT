class EvidentError(Exception):
    pass


class IngestionError(EvidentError):
    pass


class QueryPolicyError(EvidentError):
    pass


class GenerationError(EvidentError):
    pass


class TransientGenerationError(GenerationError):
    """A generation failure that may succeed on a bounded retry."""


class CoverageError(EvidentError):
    pass


class VerificationError(EvidentError):
    pass


class ConfigurationError(EvidentError):
    """Raised when configuration is unsafe or invalid at startup."""


class CapacityError(EvidentError):
    """Raised when a bounded resource (job queue) is exhausted."""


class ExecutionCancelled(EvidentError):
    """Raised when an execution observes a cooperative cancellation request.

    Distinct from ``QueryPolicyError`` so tool loops cannot swallow it as an
    ordinary rejected query.
    """
