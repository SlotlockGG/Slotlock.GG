from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..bridge_support.files import atomic_write_json
from ..Data import (
    normalize_runtime_token,
    resolve_item_display_name,
    resolve_item_runtime_flag_name,
    resolve_item_runtime_token,
    resolve_runtime_flag_names,
    resolve_runtime_token_display_name,
)

PROBE_ACTION_KIND = "runtime_grant_probe"
PROBE_INDEX_BASE = 900000
PROBE_REQUEST_FILE = "runtime_item_grant.manual.json"
PROBE_RESULT_FILE = "runtime_item_grant.manual_result.json"
DIRECT_PLAYER_BAD_STATUS_RUNTIME_TOKENS = {
    "stun": "ETresBadStatusType::TRES_BADSTAT_STUN",
    "freeze": "ETresBadStatusType::TRES_BADSTAT_FREEZE",
    "burn": "ETresBadStatusType::TRES_BADSTAT_BURN",
    "sneeze": "ETresBadStatusType::TRES_BADSTAT_SNEEZE",
}


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")


def _resolve_probe_item(item_name_or_token: str) -> tuple[str, str]:
    runtime_token = resolve_item_runtime_token(item_name_or_token) or normalize_runtime_token(item_name_or_token)
    item_name = resolve_runtime_token_display_name(runtime_token) or resolve_item_display_name(item_name_or_token)
    return item_name, runtime_token


def _default_runtime_flag_name(item_name_or_token: str, runtime_token: str, runtime_flag_name: str | None) -> str | None:
    if runtime_flag_name:
        return runtime_flag_name
    return resolve_item_runtime_flag_name(item_name_or_token) or (resolve_runtime_flag_names(runtime_token) or [None])[0]


def _queue_probe(
    bridge_dir: str | Path,
    *,
    idea: str,
    item_name_or_token: str,
    grant_method: str,
    runtime_token: str | None = None,
    runtime_flag_name: str | None = None,
    show_info: bool = True,
    request_filename: str = PROBE_REQUEST_FILE,
    result_filename: str | None = PROBE_RESULT_FILE,
) -> dict[str, Any]:
    bridge_path = Path(bridge_dir)
    item_name, resolved_runtime_token = _resolve_probe_item(item_name_or_token)
    token = normalize_runtime_token(runtime_token or resolved_runtime_token)
    flag_name = _default_runtime_flag_name(item_name_or_token, token, runtime_flag_name)
    request_id = f"probe-{idea}-{_utc_stamp()}"
    payload: dict[str, Any] = {
        "protocol_name": "kh3_ap_file_bridge",
        "protocol_version": 1,
        "request_id": request_id,
        "action_kind": PROBE_ACTION_KIND,
        "index": PROBE_INDEX_BASE,
        "item_name": f"Probe: {idea} - {item_name}",
        "from_player_name": "Runtime Grant Probe",
        "location_name": "Manual Runtime Grant Probe",
        "kh3_grant_method": grant_method,
        "kh3_runtime_token": token,
        "show_info": show_info,
    }
    if flag_name:
        payload["kh3_runtime_flag_name"] = flag_name
    if result_filename:
        (bridge_path / result_filename).unlink(missing_ok=True)
    atomic_write_json(bridge_path / request_filename, payload)
    return payload


def _queue_direct_player_bad_status_request(
    bridge_dir: str | Path,
    bad_status: str,
    *,
    grant_method: str,
    idea_prefix: str,
    active_runtime: bool = False,
    priority_runtime: bool = False,
) -> dict[str, Any]:
    normalized_status = str(bad_status).strip().lower()
    try:
        runtime_token = DIRECT_PLAYER_BAD_STATUS_RUNTIME_TOKENS[normalized_status]
    except KeyError as error:
        supported = ", ".join(sorted(DIRECT_PLAYER_BAD_STATUS_RUNTIME_TOKENS))
        raise ValueError(
            f"Unsupported direct KH3 player bad status '{bad_status}'; expected one of: {supported}"
        ) from error
    if active_runtime and priority_runtime:
        raise ValueError("KH3 direct bad-status probe can use only one active runtime lane")
    request_filename = (
        "runtime_item_grant.priority.json"
        if priority_runtime
        else "runtime_item_grant.json"
        if active_runtime
        else PROBE_REQUEST_FILE
    )
    return _queue_probe(
        bridge_dir,
        idea=f"{idea_prefix}_{normalized_status}",
        item_name_or_token=f"{normalized_status.title()} Trap",
        grant_method=grant_method,
        runtime_token=runtime_token,
        show_info=False,
        request_filename=request_filename,
        result_filename=None if active_runtime or priority_runtime else PROBE_RESULT_FILE,
    )


def queue_direct_player_bad_status(
    bridge_dir: str | Path,
    bad_status: str,
    *,
    active_runtime: bool = False,
    priority_runtime: bool = False,
) -> dict[str, Any]:
    return _queue_direct_player_bad_status_request(
        bridge_dir,
        bad_status,
        grant_method="direct_player_bad_status",
        idea_prefix="direct_player",
        active_runtime=active_runtime,
        priority_runtime=priority_runtime,
    )


def queue_sora_normal_form_barrier_inject(bridge_dir: str | Path) -> dict[str, Any]:
    """Inject Guardian Form's Barrier text abilities into Sora's normal-form data."""
    return _queue_probe(
        bridge_dir,
        idea="sora_normal_form_barrier_inject",
        item_name_or_token="Barrier",
        grant_method="probe_sora_normal_form_barrier_inject",
        runtime_token="KH3AP_SORA_NORMAL_FORM_BARRIER",
        show_info=False,
    )


def queue_sora_normal_form_barrier_remove(bridge_dir: str | Path) -> dict[str, Any]:
    """Restore the exact normal form-ability map captured before injection."""
    return _queue_probe(
        bridge_dir,
        idea="sora_normal_form_barrier_remove",
        item_name_or_token="Barrier",
        grant_method="probe_sora_normal_form_barrier_remove",
        runtime_token="KH3AP_SORA_NORMAL_FORM_BARRIER",
        show_info=False,
    )
