"""KubePilot — an AI Kubernetes SRE you run from the terminal.

Watches a cluster, detects incidents, diagnoses root cause, maps each to a
remediation *skill*, and auto-applies low-risk fixes while routing riskier ones
to a human for approval. Stdlib-only core; works offline and without a cluster
(``--sim``).
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
