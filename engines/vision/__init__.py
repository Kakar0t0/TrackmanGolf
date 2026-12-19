"""Local optical launch measurement."""


class VisionError(ValueError):
    """A capture cannot be interpreted reliably."""


class AnalysisCancelled(VisionError):
    """The caller cancelled a running analysis."""
