# brands/psa/__init__.py
# Simple PSA brand support using ELM327 + UDS (VIN/PN/SW).

from typing import Dict, Any, Optional, Callable
import logging

from core.elm import ELM327UDS
from core.utils import decode_ascii_from_hex, log_line

logger = logging.getLogger(__name__)

VIN_DID = "F190"

# ⚠️ These IDs are *templates* – adjust them to your real PSA logs if needed.
ECUS: Dict[str, Dict[str, int]] = {
    "01_Engine":   {"req": 0x7E0, "res": 0x7E8},  # typical powertrain pair
    "03_ABS/ESP":  {"req": 0x7D1, "res": 0x7D9},  # example
    "07_BSI":      {"req": 0x746, "res": 0x74E},  # example
}


def _log(msg: str, log_func: Optional[Callable[[str], None]] = None) -> None:
    logger.info(msg)
    log_line(msg)
    if log_func:
        log_func(msg)


def run_ecu_info(
    elm: ELM327UDS,
    ecu_name: str,
    log_func: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    PSA ECU info flow:
      - set CAN IDs
      - send 1003 (extended session)
      - read VIN (F190), PN (F187), SW (F191)
    Returns a dict used by the GUI.
    """
    if ecu_name not in ECUS:
        raise ValueError(f"Unknown PSA ECU '{ecu_name}'")

    meta = ECUS[ecu_name]
    req_id = meta["req"]
    res_id = meta["res"]

    _log(f"[PSA] ECU Info on {ecu_name} (Req=0x{req_id:X}, Res=0x{res_id:X})", log_func)

    # Configure CAN IDs
    elm.set_can_ids(req_id, res_id)

    # 1003 – extended diagnostic session
    _log("Sending 1003 (extended session)...", log_func)
    resp_1003 = elm.uds_request("1003")
    if resp_1003 is None:
        _log("No positive response to 1003.", log_func)
    else:
        _log(f"1003 response: {resp_1003}", log_func)

    # Read VIN, PN, SW
    vin_hex = elm.uds_request(f"22{VIN_DID}", expected_prefix=f"62{VIN_DID}")
    pn_hex = elm.uds_request("22F187", expected_prefix="62F187")
    sw_hex = elm.uds_request("22F191", expected_prefix="62F191")

    vin = decode_ascii_from_hex(vin_hex)
    part = decode_ascii_from_hex(pn_hex)
    swv = decode_ascii_from_hex(sw_hex)

    _log(f"VIN:  {vin}", log_func)
    _log(f"Part: {part}", log_func)
    _log(f"SW:   {swv}", log_func)

    # For now we skip coding for PSA
    coding_hex = None
    coding_txt = "(n/a)"

    return {
        "ecu_name": ecu_name,
        "vin": vin,
        "part": part,
        "swv": swv,
        "coding_hex": coding_hex or "(n/a)",
        "coding_txt": coding_txt,
    }


__all__ = ["ECUS", "VIN_DID", "run_ecu_info"]
