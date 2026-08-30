"""
SOP router — selects the correct SOP for a given incident context.

In production agentic systems, an agent may have many SOPs:
  - incident-triage.sop.md
  - deployment-validation.sop.md
  - rollback-procedure.sop.md

The router matches an incoming context (incident type, keywords, metadata)
to the right SOP. No action is taken without routing first.
"""

from __future__ import annotations

from typing import Optional

from .sop import SOPDefinition, SOPParser


class NoSOPFound(Exception):
    """Raised when no registered SOP matches the incident context."""


class SOPRegistry:
    """
    Registry of all available SOPs.

    Usage:
        registry = SOPRegistry()
        registry.register(triage_sop)
        registry.register(rollback_sop)

        sop = registry.route("deployment_failure")
        runner = SOPRunner(sop)
    """

    def __init__(self) -> None:
        self._sops: dict[str, SOPDefinition] = {}

    def register(self, sop: SOPDefinition) -> None:
        """Register a SOP by name."""
        self._sops[sop.name] = sop

    def load_file(self, path: str) -> SOPDefinition:
        """Parse a .sop.md file and register it."""
        parser = SOPParser()
        sop = parser.parse_file(path)
        self.register(sop)
        return sop

    def route(self, trigger: str) -> SOPDefinition:
        """
        Find the SOP whose trigger matches the incident context.

        Matching order:
          1. Exact trigger match
          2. Trigger contains match (substring)
          3. NoSOPFound

        Args:
            trigger: Incident type or context keyword (e.g. "deployment_failure")
        """
        # Exact match
        for sop in self._sops.values():
            if sop.trigger == trigger:
                return sop

        # Substring match
        trigger_lower = trigger.lower()
        for sop in self._sops.values():
            if sop.trigger.lower() in trigger_lower or trigger_lower in sop.trigger.lower():
                return sop

        raise NoSOPFound(
            f"No SOP registered for trigger {trigger!r}. "
            f"Available triggers: {[s.trigger for s in self._sops.values()]}"
        )

    def list_sops(self) -> list[SOPDefinition]:
        return list(self._sops.values())

    def __len__(self) -> int:
        return len(self._sops)
