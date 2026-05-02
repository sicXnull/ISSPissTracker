"""
telemetry_labels.py
Map raw UPA processor state codes to human-readable strings.
Extend this dict with any additional codes you observe in the telemetry.
"""

# Known UPA processor state codes -> display label
_UPA_STATES: dict[str, str] = {
    "0":  "STANDBY",
    "1":  "INITIALIZING",
    "2":  "PROCESSING",
    "3":  "FLUSHING",
    "4":  "SHUTDOWN",
    "5":  "FAULT",
    "6":  "WAITING",
    "7":  "STANDBY/DONE",
    "8":  "MAINT REQD",
    "9":  "RECYCLE DONE",
    "10": "PROCESS DONE",
    "11": "PAUSE",
    "12": "N/A",
}


def format_upa_processor_state(raw: str) -> str | None:
    """
    Convert a raw telemetry value (numeric string or already-text) to a
    display-friendly label. Returns None if the value is unrecognised so
    the caller can fall back to displaying the raw string.
    """
    stripped = raw.strip()
    if stripped in _UPA_STATES:
        return _UPA_STATES[stripped]
    # Maybe it's already a text label from a newer firmware
    if stripped and not stripped.lstrip("-").isdigit():
        return stripped.upper()
    return None
