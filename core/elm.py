# core/elm.py
# Low-level ELM327 + UDS helper used by all brand scripts.

import time
import logging
from typing import Optional, List

import serial  # pyserial

from .utils import hex_clean, is_hex, log_line

logger = logging.getLogger(__name__)


class ELM327UDS:
    """Simple ELM327 + UDS helper usable by all brands."""

    def __init__(self, port: str, baudrate: int = 38400, timeout: float = 1.0):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.ser: Optional[serial.Serial] = None
        self.current_is_29bit: Optional[bool] = None

    # ------------------------------------------------------------------
    # Serial port management
    # ------------------------------------------------------------------

    def open(self) -> None:
        """Open the serial port."""
        self.ser = serial.Serial(self.port, self.baudrate, timeout=self.timeout)
        time.sleep(1.0)

    def close(self) -> None:
        """Close the serial port."""
        if self.ser and self.ser.is_open:
            self.ser.close()

    # ------------------------------------------------------------------
    # Low-level I/O
    # ------------------------------------------------------------------

    def _write(self, data: str) -> None:
        if not self.ser or not self.ser.is_open:
            raise RuntimeError("Serial port is not open")
        logger.debug(f"SER >> {data!r}")
        self.ser.write(data.encode("ascii"))

    def _read_until_prompt(self, overall_timeout: float = 5.0) -> List[str]:
        """
        Read ELM output until '>' prompt is seen or timeout.
        Returns a list of non-empty lines (without 'SEARCHING').
        """
        if not self.ser or not self.ser.is_open:
            raise RuntimeError("Serial port is not open")

        lines: List[str] = []
        start = time.time()
        buf = ""

        while True:
            if time.time() - start > overall_timeout:
                break

            chunk = self.ser.read(1024)
            if not chunk:
                continue

            text = chunk.decode(errors="ignore")
            buf += text

            if ">" in buf:
                before, _sep, _after = buf.partition(">")
                raw_lines = before.splitlines()
                for ln in raw_lines:
                    ln = ln.strip()
                    if ln and not ln.upper().startswith("SEARCHING"):
                        lines.append(ln)
                break

        for ln in lines:
            logger.debug(f"SER << {ln}")
        return lines

    def send_at(self, cmd: str, timeout: float = 2.0) -> List[str]:
        """Send an AT command (without the 'AT' prefix) and return lines."""
        full = f"AT{cmd}\r"
        self._write(full)
        return self._read_until_prompt(overall_timeout=timeout)

    # ------------------------------------------------------------------
    # Protocol / ISO-TP setup
    # ------------------------------------------------------------------

    def init_protocol(self, is_29bit: bool) -> None:
        """Initialize ELM for CAN ISO-15765 (11-bit or 29-bit)."""
        if self.current_is_29bit == is_29bit:
            return

        logger.info("Initializing ELM327...")
        self.send_at("Z")
        time.sleep(1.0)
        self.send_at("E0")   # echo off
        self.send_at("L0")   # linefeeds off
        self.send_at("S0")   # spaces off
        self.send_at("H1")   # headers on
        self.send_at("CAF1") # auto formatting

        if is_29bit:
            self.send_at("SP7")  # ISO 15765-4 CAN (29-bit, 500k)
        else:
            self.send_at("SP6")  # ISO 15765-4 CAN (11-bit, 500k)

        self.current_is_29bit = is_29bit

    def set_can_ids(self, req_id: int, res_id: int) -> None:
        """
        Configure the CAN request ID (header) and response filter (CRA).
        """
        is_29bit = req_id > 0x7FF
        self.init_protocol(is_29bit=is_29bit)

        if is_29bit:
            self.send_at(f"SH {req_id:08X}")
            self.send_at(f"CRA {res_id:08X}")
        else:
            self.send_at(f"SH {req_id:03X}")
            self.send_at(f"CRA {res_id:03X}")

    # ------------------------------------------------------------------
    # UDS / ISO-TP
    # ------------------------------------------------------------------

    def send_uds_raw(self, payload_hex: str, overall_timeout: float = 5.0) -> Optional[bytes]:
        """
        Send a raw UDS payload (hex string) and return reassembled ISO-TP data bytes,
        or None if no response.
        """
        payload_hex = hex_clean(payload_hex)
        if not is_hex(payload_hex):
            raise ValueError(f"Invalid HEX payload: {payload_hex}")

        cmd = payload_hex + "\r"
        self._write(cmd)
        lines = self._read_until_prompt(overall_timeout=overall_timeout)
        if not lines:
            return None

        all_bytes: List[int] = []

        for ln in lines:
            tokens = ln.split()
            if not tokens:
                continue

            # If headers are on, first token is CAN ID; else everything is data
            if len(tokens[0]) in (3, 8):
                data_tokens = tokens[1:]
            else:
                data_tokens = tokens[:]

            for t in data_tokens:
                t = t.strip()
                if not t:
                    continue
                t_up = t.upper()
                if any(c not in "0123456789ABCDEF" for c in t_up):
                    continue
                try:
                    all_bytes.append(int(t_up, 16))
                except ValueError:
                    continue

        if not all_bytes:
            return None

        # ISO-TP decode
        pci = all_bytes[0]
        if (pci & 0xF0) == 0x00:
            # Single frame
            length = pci & 0x0F
            data = bytes(all_bytes[1:1 + length])
        elif (pci & 0xF0) == 0x10:
            # First frame + consecutive frames
            total_len = ((pci & 0x0F) << 8) + all_bytes[1]
            data = bytes(all_bytes[2:2 + min(7, total_len)])
            pos = 2 + min(7, total_len)
            while len(data) < total_len and pos < len(all_bytes):
                frame_pci = all_bytes[pos]
                if (frame_pci & 0xF0) != 0x20:
                    break
                remaining = total_len - len(data)
                chunk = bytes(all_bytes[pos + 1:pos + 1 + min(7, remaining)])
                data += chunk
                pos += 1 + len(chunk)
        else:
            # Fallback: treat as data after first byte
            data = bytes(all_bytes[1:])

        logger.info(f"UDS RX data: {data.hex().upper()}")
        log_line(f"UDS RX RAW: {data.hex().upper()}")
        return data

    def uds_request(
        self,
        cmd: str,
        expected_prefix: Optional[str] = None,
        tries: int = 3,
        sleep_s: float = 0.5,
    ) -> Optional[str]:
        """
        High-level UDS request:
          - sends payload
          - handles response pending (7F .. 78)
          - checks expected positive response prefix if provided
        Returns hex string (without prefix, if expected_prefix given) or None.
        """
        cmd = hex_clean(cmd)

        for attempt in range(1, tries + 1):
            try:
                data = self.send_uds_raw(cmd, overall_timeout=5.0)
                if data is None or len(data) == 0:
                    logger.warning(f"No data for {cmd} (attempt {attempt}/{tries})")
                    time.sleep(sleep_s)
                    continue

                resp_hex = data.hex().upper()
                logger.info(f"TX: {cmd} | RX: {resp_hex}")
                log_line(f"CMD: {cmd} => RESP: {resp_hex}")

                # Negative response
                if resp_hex.startswith("7F"):
                    # Response pending
                    if len(resp_hex) >= 6 and resp_hex[4:6] == "78":
                        logger.info("Response pending (7F .. 78), retrying...")
                        time.sleep(sleep_s)
                        continue
                    logger.warning(f"Negative response: {resp_hex}")
                    return None

                if expected_prefix is None:
                    return resp_hex

                expected_prefix = hex_clean(expected_prefix)
                if resp_hex.startswith(expected_prefix):
                    return resp_hex[len(expected_prefix):]

                logger.warning(
                    f"Unexpected response {resp_hex} (expected prefix {expected_prefix})"
                )
                return None

            except Exception as e:
                logger.error(f"UDS request error on attempt {attempt}/{tries}: {e}")
                time.sleep(sleep_s)

        return None
