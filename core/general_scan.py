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
    should_stop: Optional[Callable[[], bool]] = None,
    progress_cb: Optional[Callable[[int, int], None]] = None,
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
        elm:        ELM327UDS instance.
        start_id:   First request ID to try.
        end_id:     Last  request ID to try.
        cmd:        UDS payload HEX (no spaces), default "3E00".
        log_func:   Callback for log strings (e.g. GUI log).
        is_29bit:   False -> 11-bit, True -> 29-bit.
        should_stop: Optional callback that returns True to abort scan.
        progress_cb: Optional callback taking (current_index, total).

    Returns:
        Dict[int, List[int]]: mapping of responder CAN ID → list of request IDs.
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

    total = max(1, end_id - start_id + 1)

    for idx, req_id in enumerate(range(start_id, end_id + 1), start=1):
        if should_stop and should_stop():
            _log("Scan cancelled by user.", log_func)
            break

        if progress_cb:
            progress_cb(idx, total)

        try:
            if (req_id - start_id) % 0x10 == 0:
                _log(f"Scanning Req ID 0x{req_id:X} ...", log_func)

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
            _log(f"Error on Req ID 0x{req_id:X}: {e}", log_func)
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
                found[req_id] = found.get(req_id, [])  # just to be safe
            if req_id not in found[res_id]:
                found[res_id].append(req_id)

            _log(f"✅ Response from 0x{res_id:X} when sending to Req 0x{req_id:X}: {ln}", log_func)
            # Only need first valid response for this Req ID
            break

    if not found:
        _log("No ECUs responded in this range.", log_func)
    else:
        _log(f"Scan finished. {len(found)} unique responder IDs found.", log_func)

    return found
