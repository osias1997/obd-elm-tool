# brands/vag/__init__.py
# Self-contained VAG brand support for the GUI

from typing import Dict, Any, Optional, Callable
import logging

from core.elm import ELM327UDS
from core.utils import decode_ascii_from_hex, log_line

logger = logging.getLogger(__name__)

VIN_DID = "F190"
DEFAULT_CODING_DID = "F1A2"

ECUS: Dict[str, Dict[str, int]] = {
    "01_ECM":                   {"req": 0x07E0,     "res": 0x07E8},
    "001_ECM":                  {"req": 0x17FC0076, "res": 0x17FE0076},
    "51_E_Drivetrain":          {"req": 0x17FC007C, "res": 0x17FE007C},
    "03_ABS_ESP":               {"req": 0x0713,     "res": 0x077D},
    "6C_Rear_Camera":           {"req": 0x0769,     "res": 0x07D3},
    "C6_EV_OBC":                {"req": 0x0744,     "res": 0x07AE},
    "23_BKV":                   {"req": 0x073B,     "res": 0x07A5},
    "D6_Headlight_Left":        {"req": 0x17FC0096, "res": 0x17FE0096},
    "D7_Headlight_Right":       {"req": 0x17FC0097, "res": 0x17FE0097},
    "16_Steering_Wheel":        {"req": 0x070C,     "res": 0x0776},
    "15_SRS_Airbag":            {"req": 0x0715,     "res": 0x077F},
    "75_SOS_MODULE":            {"req": 0x0767,     "res": 0x07D1},
    "44_EPS":                   {"req": 0x0712,     "res": 0x077C},
    "69_AHF_Trailer":           {"req": 0x0741,     "res": 0x07B1},
    "AC_SCR":                   {"req": 0x0794,     "res": 0x072A},
    "8C_BECM":                  {"req": 0x07ED,     "res": 0x07E5},
    "55_AFS_Light":             {"req": 0x0754,     "res": 0x07BE},
    "42_Driver_Door_Module":    {"req": 0x074A,     "res": 0x07B4},
    "52_Pass_Door_Module":      {"req": 0x074B,     "res": 0x07B5},
    "02_TCM":                   {"req": 0x07E1,     "res": 0x07E9},
    "17_IPC":                   {"req": 0x0714,     "res": 0x077E},
    "19_Gateway":               {"req": 0x0710,     "res": 0x077A},
    "09_BCM":                   {"req": 0x070E,     "res": 0x0778},
    "13_ACC":                   {"req": 0x0757,     "res": 0x07C1},
    "A5_Front_Sensors":         {"req": 0x074F,     "res": 0x07B9},
}


def _log_wrapper(msg: str, log_func: Optional[Callable[[str], None]] = None) -> None:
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
    VAG ECU info flow:
      - set CAN IDs
      - send 1003 (extended session)
      - read VIN (F190), PN (F187), SW (F191)
      - read coding (F1A2)
    Returns a dict used by the GUI.
    """
    if ecu_name not in ECUS:
        raise ValueError(f"Unknown ECU '{ecu_name}'")

    meta = ECUS[ecu_name]
    req_id = meta["req"]
    res_id = meta["res"]

    _log_wrapper(f"[VAG] ECU Info on {ecu_name} (Req=0x{req_id:X}, Res=0x{res_id:X})", log_func)

    # Configure CAN IDs
    elm.set_can_ids(req_id, res_id)

    # 1003 – extended diagnostic session
    _log_wrapper("Sending 1003 (extended session)...", log_func)
    resp_1003 = elm.uds_request("1003")
    if resp_1003 is None:
        _log_wrapper("No positive response to 1003.", log_func)
    else:
        _log_wrapper(f"1003 response: {resp_1003}", log_func)

    # Read VIN, PN, SW
    vin_hex = elm.uds_request(f"22{VIN_DID}", expected_prefix=f"62{VIN_DID}")
    pn_hex = elm.uds_request("22F187", expected_prefix="62F187")
    sw_hex = elm.uds_request("22F191", expected_prefix="62F191")

    vin = decode_ascii_from_hex(vin_hex)
    part = decode_ascii_from_hex(pn_hex)
    swv = decode_ascii_from_hex(sw_hex)

    _log_wrapper(f"VIN: {vin}", log_func)
    _log_wrapper(f"Part: {part}", log_func)
    _log_wrapper(f"SW:   {swv}", log_func)

    # Coding
    coding_hex = elm.uds_request(
        "22" + DEFAULT_CODING_DID,
        expected_prefix="62" + DEFAULT_CODING_DID,
    )
    if coding_hex is None:
        coding_txt = "(n/a)"
        _log_wrapper("Coding DID not available or no response.", log_func)
    else:
        coding_txt = decode_ascii_from_hex(coding_hex)
        _log_wrapper(f"Coding: {coding_hex} (text: {coding_txt})", log_func)

    return {
        "ecu_name": ecu_name,
        "vin": vin,
        "part": part,
        "swv": swv,
        "coding_hex": coding_hex or "(n/a)",
        "coding_txt": coding_txt,
    }


__all__ = [
    "ECUS",
    "DEFAULT_CODING_DID",
    "VIN_DID",
    "run_ecu_info",
]
