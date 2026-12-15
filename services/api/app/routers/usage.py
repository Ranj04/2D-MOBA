import hmac
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from ..settings import (
    get_admin_token,
    get_neon_api_base,
    get_neon_api_key,
    get_neon_limit_cu_hours,
    get_neon_limit_storage_gb,
    get_neon_org_id,
    get_neon_project_id,
    get_usage_cache_seconds,
)

router = APIRouter(tags=["billing"])

class UsageOut(BaseModel):
    from_iso: str
    to_iso: str
    source: str
    cu_hours: float
    storage_gb: Optional[float] = None
    limits: Dict[str, float]
    percent: Dict[str, float]
    near_limit: Dict[str, bool]
    note: Optional[str] = None


_cache: dict[str, object] = {}


def clear_cache() -> None:
    _cache.clear()


def require_admin(authorization: Optional[str] = Header(default=None)) -> None:
    admin_token = get_admin_token()
    if not admin_token:
        raise HTTPException(
            503,
            "billing usage endpoint is disabled: ADMIN_TOKEN is not set",
        )

    prefix = "Bearer "
    supplied_token = (
        authorization[len(prefix) :]
        if authorization is not None and authorization.startswith(prefix)
        else ""
    )
    # Compare bytes: compare_digest raises TypeError on non-ASCII str values.
    if not supplied_token or not hmac.compare_digest(
        supplied_token.encode("utf-8"), admin_token.encode("utf-8")
    ):
        raise HTTPException(
            401,
            "Invalid or missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _iso_month_bounds() -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start.isoformat(), now.isoformat()

async def _fetch(
    client: httpx.AsyncClient,
    url: str,
    params: dict,
    api_key: str,
) -> dict:
    response = await client.get(
        url,
        params=params,
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    if response.status_code == 429:
        raise HTTPException(429, "Neon API rate limited")
    if response.status_code >= 400:
        return {
            "__error__": True,
            "status": response.status_code,
            "detail": response.text,
        }
    return response.json()


def _sum_metric_periods(
    periods: List[dict], key: str
) -> tuple[float, Optional[float]]:
    total = 0.0
    latest_storage = None
    for period in periods or []:
        for consumption in period.get("consumption", []):
            total += float(consumption.get(key, 0) or 0)
            if "synthetic_storage_size_bytes" in consumption:
                latest_storage = consumption["synthetic_storage_size_bytes"]
    storage_gb = (
        None if latest_storage is None else float(latest_storage) / (1024**3)
    )
    return total, storage_gb


@router.get(
    "/billing/usage",
    response_model=UsageOut,
    dependencies=[Depends(require_admin)],
)
async def billing_usage() -> UsageOut:
    api_key = get_neon_api_key()
    org_id = get_neon_org_id()
    if not (api_key and org_id):
        raise HTTPException(500, "NEON_API_KEY and NEON_ORG_ID must be set")

    cache_seconds = get_usage_cache_seconds()
    cached_result = _cache.get("result")
    cached_at = _cache.get("created_at")
    if (
        cache_seconds > 0
        and isinstance(cached_result, UsageOut)
        and isinstance(cached_at, (int, float))
        and time.monotonic() - cached_at < cache_seconds
    ):
        return cached_result

    start_iso, now_iso = _iso_month_bounds()
    params = {
        "from": start_iso,
        "to": now_iso,
        "granularity": "daily",
        "org_id": org_id,
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            account = await _fetch(
                client,
                f"{get_neon_api_base()}/consumption_history/account",
                params,
                api_key,
            )
            source = "account"
            note = None

            if "__error__" in account:
                project_params = dict(params)
                project_id = get_neon_project_id()
                if project_id:
                    project_params["project_ids"] = project_id
                projects = await _fetch(
                    client,
                    f"{get_neon_api_base()}/consumption_history/projects",
                    project_params,
                    api_key,
                )
                if "__error__" in projects:
                    raise HTTPException(
                        502,
                        "Neon consumption metrics unavailable: "
                        f"account={account.get('status')} "
                        f"project={projects.get('status')}",
                    )
                source = "projects"
                total_compute = 0.0
                latest_storage_gb = None
                for project_entry in projects.get("projects", []):
                    compute, storage_gb = _sum_metric_periods(
                        project_entry.get("periods", []), "compute_time_seconds"
                    )
                    total_compute += compute
                    if storage_gb is not None:
                        latest_storage_gb = (
                            storage_gb
                            if latest_storage_gb is None
                            else max(latest_storage_gb, storage_gb)
                        )
            else:
                total_compute, latest_storage_gb = _sum_metric_periods(
                    account.get("periods", []), "compute_time_seconds"
                )
    except httpx.HTTPError:
        raise HTTPException(502, "Neon API request failed") from None

    cu_hours = total_compute / 3600.0
    storage_gb = latest_storage_gb

    limit_cu_hours = get_neon_limit_cu_hours()
    limit_storage_gb = get_neon_limit_storage_gb()

    pct_cu = (cu_hours / limit_cu_hours * 100.0) if limit_cu_hours > 0 else 0.0
    pct_storage = (
        storage_gb / limit_storage_gb * 100.0
        if storage_gb is not None and limit_storage_gb > 0
        else 0.0
    )
    near_cu = pct_cu >= 80.0
    near_storage = pct_storage >= 80.0 if storage_gb is not None else False

    if source == "projects":
        note = "Using project-level aggregation; account-level metrics not available for this plan."

    result = UsageOut(
        from_iso=start_iso,
        to_iso=now_iso,
        source=source,
        cu_hours=round(cu_hours, 3),
        storage_gb=None if storage_gb is None else round(storage_gb, 3),
        limits={"cu_hours": limit_cu_hours, "storage_gb": limit_storage_gb},
        percent={
            "cu_hours": round(pct_cu, 1),
            "storage_gb": round(pct_storage, 1) if storage_gb is not None else 0.0,
        },
        near_limit={"cu_hours": near_cu, "storage_gb": near_storage},
        note=note,
    )
    if cache_seconds > 0:
        _cache.update(result=result, created_at=time.monotonic())
    else:
        clear_cache()
    return result
