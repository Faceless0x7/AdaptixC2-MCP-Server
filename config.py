"""
AdaptixC2 MCP Server — Configuration
Loads settings from environment variables or .env file.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from the package directory
_env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=_env_path)

_TRUTHY = {"true", "1", "yes", "on"}
_FALSY = {"false", "0", "no", "off", ""}

# Neutral default instructions for the LLM operator. Override entirely via
# the MCP_INSTRUCTIONS env var (see README) — never hardcode engagement-
# specific claims into the server itself.
_DEFAULT_INSTRUCTIONS = (
    "You are an operator of an AdaptixC2 teamserver via MCP tools, acting "
    "only on systems you are authorized to test.\n"
    "Each bof_* tool is a GROUP containing many subcommands — always read "
    "the tool's full description before deciding what to run.\n"
    "Operational logic — never skip recon:\n"
    "1. Establish current context (who you are, network position, system details)\n"
    "2. Determine whether the host is domain-joined from system information\n"
    "3. If the host is domain-joined: perform domain-aware enumeration where relevant\n"
    "4. If the host is NOT domain-joined: completely ignore domain-related actions\n"
    "5. Identify privilege escalation vectors through local enumeration\n"
    "6. Escalate privileges → continue enumeration\n"
    "All argument values must come from prior recon, never guesses. If a task "
    "times out, check list_task_history before re-issuing it."
)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in _TRUTHY


class Config:
    # ── TeamServer connection ──────────────────────────────────────────────
    HOST: str = os.getenv("ADAPTIX_HOST", "127.0.0.1")
    PORT: int = int(os.getenv("ADAPTIX_PORT", "4321"))   # teamserver default
    ENDPOINT: str = os.getenv("ADAPTIX_ENDPOINT", "/endpoint")   # e.g. "" or "/api"
    USE_TLS: bool = _env_bool("ADAPTIX_USE_TLS", True)

    # ── Credentials ───────────────────────────────────────────────────────
    USERNAME: str = os.getenv("ADAPTIX_USERNAME", "admin")
    PASSWORD: str = os.getenv("ADAPTIX_PASSWORD", "changeme")

    # ── Derived URLs ──────────────────────────────────────────────────────
    @classmethod
    def base_url(cls) -> str:
        scheme = "https" if cls.USE_TLS else "http"
        return f"{scheme}://{cls.HOST}:{cls.PORT}{cls.ENDPOINT}"

    @classmethod
    def ws_url(cls) -> str:
        scheme = "wss" if cls.USE_TLS else "ws"
        return f"{scheme}://{cls.HOST}:{cls.PORT}{cls.ENDPOINT}"

    # ── TLS ────────────────────────────────────────────────────────────────
    # ADAPTIX_VERIFY_SSL accepts: true | false | /path/to/ca-bundle.pem
    _VERIFY_SSL_RAW: str = os.getenv("ADAPTIX_VERIFY_SSL", "false").strip()

    @classmethod
    def verify_ssl(cls) -> bool | str:
        """TLS verification mode: True, False, or a CA-bundle path."""
        raw = cls._VERIFY_SSL_RAW
        if raw.lower() in _TRUTHY:
            return True
        if raw.lower() in _FALSY:
            return False
        return raw  # anything else is treated as a CA-bundle path

    # Kept for backwards compatibility with older integrations
    VERIFY_SSL: bool = _env_bool("ADAPTIX_VERIFY_SSL", False)

    # ── Timing ────────────────────────────────────────────────────────────
    # How long to poll for a task result (seconds)
    TASK_POLL_TIMEOUT: int = int(os.getenv("ADAPTIX_TASK_TIMEOUT", "120"))
    TASK_POLL_INTERVAL: float = float(os.getenv("ADAPTIX_POLL_INTERVAL", "2.0"))

    # Access token refresh margin (seconds before expiry)
    TOKEN_REFRESH_MARGIN: int = int(os.getenv("ADAPTIX_TOKEN_REFRESH_MARGIN", "60"))

    # ── MCP Server ────────────────────────────────────────────────────────
    MCP_SERVER_NAME: str = os.getenv("MCP_SERVER_NAME", "AdaptixC2")
    MCP_LOG_LEVEL: str = os.getenv("MCP_LOG_LEVEL", "INFO")
    MCP_INSTRUCTIONS: str = os.getenv("MCP_INSTRUCTIONS", _DEFAULT_INSTRUCTIONS)

    # ── Safety net ──────────────────────────────────────────────────────────
    @classmethod
    def security_warnings(cls) -> list[str]:
        """Configuration smells worth surfacing at startup (stderr)."""
        warnings: list[str] = []
        if cls.PASSWORD == "changeme":
            warnings.append(
                "ADAPTIX_PASSWORD is left at its default 'changeme' — set a "
                "real operator password in .env."
            )
        if cls.USE_TLS and cls.verify_ssl() is False:
            warnings.append(
                "ADAPTIX_VERIFY_SSL=false disables TLS certificate "
                "validation between this MCP server and the teamserver "
                "(MITM risk). Use 'true' or a CA-bundle path for anything "
                "beyond a local lab."
            )
        return warnings
