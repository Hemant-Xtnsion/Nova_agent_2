

from typing import Any, Dict, List, Optional, Tuple

from data import NOVA_SITE_SERVICES, SERVICES


def get_service_groups() -> List[Dict[str, str]]:
    """
    Return a list of top-level service groups suitable for driving UI buttons.
    Each item contains: id, label, description.
    """
    groups: List[Dict[str, str]] = []
    for group_id, group_data in NOVA_SITE_SERVICES.items():
        groups.append(
            {
                "id": group_id,
                "label": group_data.get("label", group_id),
                "description": group_data.get("description", ""),
            }
        )
    return groups


def get_services_for_group(group_id: str) -> List[Dict[str, Any]]:
    """
    Return the list of marketing-facing services for a given group.
    Each service dict includes: id, label, short_description, primary_booking_codes.
    """
    group = NOVA_SITE_SERVICES.get(group_id)
    if not group:
        return []
    services = group.get("services", [])
    # ensure structure is predictable
    normalized: List[Dict[str, Any]] = []
    for svc in services:
        normalized.append(
            {
                "id": svc.get("id"),
                "label": svc.get("label", ""),
                "short_description": svc.get("short_description", ""),
                "primary_booking_codes": svc.get("primary_booking_codes", []),
            }
        )
    return normalized


def get_site_service(group_id: str, service_id: str) -> Optional[Dict[str, Any]]:
    """
    Look up a single marketing-facing service by group id and service id.
    Returns the full service dict or None.
    """
    group = NOVA_SITE_SERVICES.get(group_id)
    if not group:
        return None
    for svc in group.get("services", []):
        if svc.get("id") == service_id:
            return svc
    return None


def find_site_service(service_id: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """
    Look up a marketing-facing service by its id across all groups.
    Returns a (group_id, service_dict) tuple or None.
    Useful when the UI only passes a single service_id.
    """
    for group_id, group in NOVA_SITE_SERVICES.items():
        for svc in group.get("services", []):
            if svc.get("id") == service_id:
                return group_id, svc
    return None


def get_booking_codes_for_service(group_id: str, service_id: str) -> List[str]:
    """
    Resolve the internal booking codes for a given marketing-facing service.
    These codes should match keys in SERVICES and can be used to drive
    doctor selection and availability logic.
    """
    svc = get_site_service(group_id, service_id)
    if not svc:
        return []
    codes: List[str] = svc.get("primary_booking_codes", [])
    # Filter only to codes that actually exist in SERVICES to avoid runtime errors.
    return [code for code in codes if code in SERVICES]


def get_booking_codes_for_service_id(service_id: str) -> List[str]:
    """
    Convenience wrapper when only the marketing service_id is known (no group id).
    """
    found = find_site_service(service_id)
    if not found:
        return []
    _group_id, svc = found
    codes: List[str] = svc.get("primary_booking_codes", [])
    return [code for code in codes if code in SERVICES]


def describe_service_for_ui(group_id: str, service_id: str) -> Optional[Dict[str, Any]]:
    """
    High-level helper to build a UI-ready payload for a selected service.
    This can be returned directly from a graph node to the chat frontend.
    """
    svc = get_site_service(group_id, service_id)
    if not svc:
        return None

    booking_codes = [
        code for code in svc.get("primary_booking_codes", []) if code in SERVICES
    ]
    # Optionally enrich with internal service metadata if needed.
    internal_services: List[Dict[str, Any]] = []
    for code in booking_codes:
        internal = SERVICES.get(code)
        if internal:
            internal_services.append({"code": code, **internal})

    return {
        "id": svc.get("id"),
        "label": svc.get("label"),
        "short_description": svc.get("short_description", ""),
        "primary_booking_codes": booking_codes,
        "internal_services": internal_services,
    }