"""pruefschwarm: small deterministic checks, run in parallel, without any LLM."""

from .core import Job, Outcome, Result, run_jobs

__version__ = "0.1.0"
__all__ = ["Job", "Outcome", "Result", "run_jobs"]
