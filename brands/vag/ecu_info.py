# brands/vag/ecu_info.py

from typing import Dict, Any, Callable, Optional
import logging

from core.elm import ELM327UDS
from core.utils import decode_ascii_from_hex, log_line
from .config import VIN_DID, DEFAULT_CODING_DID, ECUS

logger = logging.getLogger(__name__)


def read_ecu_info(elm: ELM327UDS) -> Dict[str, Any]:
    """VAG: read VIN, part number, SW version."""
    info: Dict[str, Any] = {}

    info["vin_hex"] = elm.uds_request(
        f"22{VIN_DID}",
        expected_prefix=f"62{VIN_DID}",
    )
    info["part_hex"] = elm.uds_request(
        "22F187",
        expected_prefix="62F187",
    )
    info["swv_hex"] = elm.uds_request(
        "22F191",
        expected_prefix="62F191",
    )

    info["vin"] = decode_ascii_from_hex(info["vin_hex"])
    info["part"] = decode_ascii_from_hex(info["part_hex"])
    info["swv"] = decode_ascii_from_hex(info["swv_hex"])
    return info


def run_ecu_info(
    elm: ELM327UDS,
    ecu_name: str,
    log_func: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """
    High-level VAG ECU info script:
      - set CAN IDs
      - send 1003 (extended session)
      - read VIN/PN/SW
      - read coding DID F1A2
    Returns dict with info + coding.
    """

    def _log(msg: str):
        logger.info(msg)
        log_line(msg)
        if log_func:
            log_func(msg)

    meta = ECUS.get(ecu_name)
    if not meta:
        raise ValueError(f"Unknown ECU '{ecu_name}'")

    req_id = meta["req"]
    res_id = meta["res"]

    _log(f"VAG ECU Info: ECU={ecu_name}, Req=0x{req_id:X}, Res=0x{res_id:X}")

    # Configure CAN IDs on ELM + wake ECU
    elm.set_can_ids(req_id, res_id)
    _log("Sending 1003 (extended session)...")
    resp_1003 = elm.uds_request("1003")
    if resp_1003 is None:
        _log("No positive response to 1003.")
    else:
        _log(f"1003 response: {resp_1003}")

    # Read basic identifiers
    info = read_ecu_info(elm)

    # Read coding
    coding_hex = elm.uds_request(
        "22" + DEFAULT_CODING_DID,
        expected_prefix="62" + DEFAULT_CODING_DID,
    )

    if coding_hex is None:
        coding_txt = "(n/a)"
        _log("Coding DID not available or no response.")
    else:
        coding_txt = decode_ascii_from_hex(coding_hex)
        _log(f"Coding read OK: {coding_hex} (text: {coding_txt})")

    result = {
        "ecu_name": ecu_name,
        "vin": info.get("vin", ""),
        "part": info.get("part", ""),
        "swv": info.get("swv", ""),
        "coding_hex": coding_hex or "(n/a)",
        "coding_txt": coding_txt,
    }

    return result
