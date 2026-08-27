"""
registry/bof_registry.py — Default-deny allowlist for BOF extension commands.

The server only exposes BOF tools that are explicitly enabled in bofs.yaml,
and every command line executed through an enabled tool must match one of
the allowed command prefixes for its group. Anything not explicitly allowed
is denied — an empty or fully commented-out bofs.yaml loads NO BOF tools.

bofs.yaml format:
    AD-BOF:                 # tool group (see tools/extensions.py BOF_GROUPS)
      - dcsync single       # allow only this command (prefix match)
      - readlaps
    ADCS-BOF: all           # allow every command in this group
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from utils.logging import get_logger

log = get_logger("bof_registry")

# Values that enable every command within a group
_ALLOW_ALL = {"all", "*"}

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "bofs.yaml"


@dataclass(frozen=True)
class BofRegistry:
    """Immutable allowlist parsed from bofs.yaml.

    Maps a BOF group name (e.g. "AD-BOF") to the set of allowed command
    prefixes. An empty registry denies everything.
    """

    _allowed: dict[str, frozenset[str]]

    @classmethod
    def load(cls, path: Path | str | None = None) -> "BofRegistry":
        """Parse bofs.yaml. Missing or empty file → empty registry (deny all)."""
        cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
        if not cfg_path.exists():
            log.warning("bof_registry.config_missing", path=str(cfg_path))
            return cls(_allowed={})

        try:
            raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            log.error("bof_registry.config_invalid", error=str(exc))
            raise SystemExit(
                f"bofs.yaml is not valid YAML — fix it before starting the "
                f"server (deny-all would be safer, but a typo is likely "
                f"unintended): {exc}"
            ) from exc

        if not raw:  # empty or fully commented out → default-deny
            return cls(_allowed={})
        if not isinstance(raw, dict):
            raise SystemExit(
                f"bofs.yaml must be a mapping of group → command list, "
                f"got {type(raw).__name__}"
            )

        allowed: dict[str, frozenset[str]] = {}
        for group, value in raw.items():
            group = str(group).strip()
            if value is None:
                entries: frozenset[str] = frozenset()
            elif isinstance(value, str) and value.strip().lower() in _ALLOW_ALL:
                entries = frozenset(_ALLOW_ALL)
            elif isinstance(value, list):
                entries = frozenset(
                    str(v).strip() for v in value if str(v).strip()
                )
            else:
                raise SystemExit(
                    f"bofs.yaml: group '{group}' must be a list of commands "
                    f"or 'all', got {value!r}"
                )
            allowed[group] = entries

        registry = cls(_allowed=allowed)
        enabled = {g: len(v) for g, v in allowed.items() if v}
        log.info("bof_registry.loaded", groups=enabled)
        return registry

    # ── Queries ────────────────────────────────────────────────────────────

    def group_names(self) -> list[str]:
        """Groups with at least one allowed command."""
        return sorted(g for g, entries in self._allowed.items() if entries)

    def tool_allowed(self, group: str) -> bool:
        """True when the tool for this group should be registered."""
        return bool(self._allowed.get(group))

    def command_allowed(self, group: str, cmdline: str) -> bool:
        """True when `cmdline` matches an allowed prefix for the group.

        Matching is token-prefix based: an allowlist entry "dcsync single"
        permits "dcsync single jane.doe -dc dc01" but denies "dcsync all".
        """
        entries = self._allowed.get(group, frozenset())
        if not entries:
            return False
        if _ALLOW_ALL & entries:
            return True
        tokens = cmdline.split()
        for entry in entries:
            entry_tokens = entry.split()
            if tokens[: len(entry_tokens)] == entry_tokens:
                return True
        return False

    def allowed_commands(self, group: str) -> list[str]:
        """Human-readable list of allowed commands (for denial messages)."""
        entries = self._allowed.get(group, frozenset())
        if _ALLOW_ALL & entries:
            return ["all"]
        return sorted(entries)
