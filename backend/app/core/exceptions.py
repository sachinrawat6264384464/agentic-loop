"""Custom application exceptions."""


class ResearchAgentError(Exception):
    """Base exception for research agent domain errors."""


class SecurityViolationError(ResearchAgentError):
    """Raised when SSRF, unsafe upload, or access control checks fail."""


class ToolExecutionError(ResearchAgentError):
    """Raised when a tool invocation fails or times out."""


class LLMUnavailableError(ResearchAgentError):
    """Raised when the configured LLM provider cannot be reached."""
