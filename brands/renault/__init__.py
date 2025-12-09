# brands/renault/__init__.py
# Renault UDS ECU Info Support via ELM327

from typing import Dict, Any, Optional, Callable
import logging

from core.elm import ELM327UDS
from core.utils import decode_ascii_from_hex, log_line

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# ECU List + CAN IDs
# --------------------------------------------------------------------------

ECUS: Dict[str, Dict[str, int]] = {
    "120_ECM":      {"req": 0x07E0, "res": 0x07E8},
    "2157_UREUM":   {"req": 0x07E6, "res": 0x07EE},
    "1094_ABS":     {"req": 0x0740, "res": 0x0760},
    "247_IPC":      {"req": 0x0743, "res": 0x0763},
    "756_SRS":      {"req": 0x0752, "res": 0x0772},
    "186_SERVO":    {"req": 0x0742, "res": 0x0762},
    "645_STEERING": {"req": 0x0745, "res": 0x0765},
    "0001PREM":     {"req": 0x0755, "res": 0x0775},
}


# --------------------------------------------------------------------------
# Renault DID Definitions
# --------------------------------------------------------------------------

REN_DIDs = {
    "VIN": "F190",
    "ECU ID 1": "F187",
    "ECU ID 2": "F191",
    "Software ID": "F18C",
    "Spare Part": "F194",
    "Variant": "F195",
    "Supplier": "F012",
}


# --------------------------------------------------------------------------
# Logging helper
# --------------------------------------------------------------------------

def _log(msg: str, log_func: Optional[Callable[[str], None]] = None):
    logger.info(msg)
    log_line(msg)
    if log_func:
        log_func(msg)


# --------------------------------------------------------------------------
# Main Renault ECU Info Function
# --------------------------------------------------------------------------

def run_ecu_info(
    elm: ELM327UDS,
    ecu_name: str,
    log_func: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:

    if ecu_name not in ECUS:
        raise ValueError(f"Unknown Renault ECU '{ecu_name}'")

    req = ECUS[ecu_name]["req"]
    res = ECUS[ecu_name]["res"]

    _log(f"[Renault] Connecting to {ecu_name} (Req=0x{req:X}, Res=0x{res:X})", log_func)

    elm.set_can_ids(req, res)

    # 1003 – Extended Diagnostic Session
    response = elm.uds_request("1003")
    _log(f"1003 response: {response}", log_func)

    # Read all Renault DIDs
    results = {}

    for label, did in REN_DIDs.items():
        req_cmd = f"22{did}"
        expected = f"62{did}"

        resp = elm.uds_request(req_cmd, expected_prefix=expected)
        decoded = decode_ascii_from_hex(resp)

        _log(f"{label}: {decoded}", log_func)

        results[label] = decoded

    # Prepare GUI output
    return {
        "ecu_name": ecu_name,
        "vin": results.get("VIN", ""),
        "part": results.get("Spare Part", ""),
        "swv": results.get("Software ID", ""),
        "coding_hex": "(n/a)",
        "coding_txt": "(n/a)",
        "all_data": results,
    }


__all__ = ["ECUS", "REN_DIDs", "run_ecu_info"]
