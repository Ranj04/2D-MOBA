import os


NEON_API_BASE = "https://console.neon.tech/api/v2"


def get_cors_origins() -> list[str]:
    """Return configured origins, never including the unsafe wildcard."""
    return [
        origin
        for entry in os.getenv("CORS_ORIGINS", "").split(",")
        if (origin := entry.strip()) and origin != "*"
    ]


def get_admin_token() -> str:
    return os.getenv("ADMIN_TOKEN", "")


def get_neon_api_base() -> str:
    return os.getenv("NEON_API_BASE", NEON_API_BASE)


def get_neon_api_key() -> str:
    return os.getenv("NEON_API_KEY", "")


def get_neon_org_id() -> str:
    return os.getenv("NEON_ORG_ID", "")


def get_neon_project_id() -> str:
    return os.getenv("NEON_PROJECT_ID", "")


def get_neon_limit_cu_hours() -> float:
    return float(os.getenv("NEON_LIMIT_CU_HOURS", "50"))


def get_neon_limit_storage_gb() -> float:
    return float(os.getenv("NEON_LIMIT_STORAGE_GB", "0.5"))


def get_usage_cache_seconds() -> float:
    return float(os.getenv("USAGE_CACHE_SECONDS", "60"))
