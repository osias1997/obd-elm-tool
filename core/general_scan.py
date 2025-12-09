# core/general_scan.py
# Generic ECU detector script usable for any brand with an ELM327.

import logging
from typing import Dict, List, Callable, Optional

from .elm import ELM327UDS
from .utils import log_line

logger = logging.getLogger(__name__)


def scan_ecus_generic(
    elm: ELM327UDS,
    start_id: int = 0x700,
    end_id: int = 0x7FF,
    cmd: str = "3E00",
    log_func: Optional[Callable[[str], None]] = None,
    is_29bit: bool = False,
) -> Dict[int, List[int]]:
    """
    Generic ECU detector using ELM327.

    It:
      - Loops request IDs in [start_id, end_id]
      - For each ReqID:
          * sets SH to that ReqID (11-bit or 29-bit)
          * sends the given UDS payload (e.g. 3E00 – TesterPresent)
          * listens for any responses
      - Collects a mapping:
          { response_id: [req_ids_that_triggered_response] }

    Args:
        elm:        ELM327UDS instance (already created, but not necessarily init'd).
        start_id:   First request ID to try.
        end_id:     Last  request ID to try.
        cmd:        UDS payload HEX (no spaces), default "3E00".
        log_func:   Optional callback to send log strings to (e.g. GUI log).
        is_29bit:   If True, uses 29-bit CAN (ATSP7 + 8-hex-digit headers).
                    If False, uses 11-bit CAN (ATSP6 + 3-hex-digit headers).

    Returns:
        Dict[int, List[int]]: mapping of responder CAN ID → list of request IDs that got a response.
    """

    def _log(msg: str):
        logger.info(msg)
        log_line(msg)
        if log_func:
            log_func(msg)

    proto_str = "29-bit" if is_29bit else "11-bit"
    _log(f"Starting generic ECU scan ({proto_str}) from 0x{start_id:X} to 0x{end_id:X} with cmd {cmd}...")

    # Init protocol and accept all responses (no AR filter)
    elm.init_protocol(is_29bit=is_29bit)
    elm.send_at("AR")  # clear any previous response address filter

    found: Dict[int, List[int]] = {}

    for req_id in range(start_id, end_id + 1):
        try:
            if (req_id - start_id) % 0x10 == 0:
                _log(f"Scanning Req ID 0x{req_id:X} ...")

            # Set header to this request ID
            if is_29bit:
                elm.send_at(f"SH {req_id:08X}")
            else:
                elm.send_at(f"SH {req_id:03X}")

            # Send the TesterPresent (or configured cmd)
            elm._write(cmd + "\r")

            # Short read timeout per ID – you can tweak this
            lines = elm._read_until_prompt(overall_timeout=0.15)
        except Exception as e:
            _log(f"Error on Req ID 0x{req_id:X}: {e}")
            continue

        if not lines:
            continue

        for ln in lines:
            tokens = ln.split()
            if not tokens:
                continue

            first = tokens[0].strip()
            # Header is 3 chars (11-bit) or 8 chars (29-bit) in ELM
            if len(first) not in (3, 8):
                continue
            if any(c not in "0123456789ABCDEFabcdef" for c in first):
                continue

            try:
                res_id = int(first, 16)
            except ValueError:
                continue

            if res_id not in found:
                found[res_id] = []
            if req_id not in found[res_id]:
                found[res_id].append(req_id)

            _log(f"✅ Response from 0x{res_id:X} when sending to Req 0x{req_id:X}: {ln}")
            # Only need first valid response for this Req ID
            break

    if not found:
        _log("No ECUs responded in this range.")
    else:
        _log(f"Scan finished. {len(found)} unique responder IDs found.")

    return found
