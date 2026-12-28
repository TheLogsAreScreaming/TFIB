"""LoRa time-on-air for MeshCore text packets, and text size limits."""

from __future__ import annotations

import math

# Firmware: MAX_TEXT_LEN = 10 * CIPHER_BLOCK_SIZE. On channels that has to hold
# "<node name>: <text>", and anything longer is cut off without an error.
MAX_TEXT_LEN = 160


def channel_text_limit(node_name: str) -> int:
    return MAX_TEXT_LEN - len(node_name.encode("utf-8")) - 2


def packet_len(text_bytes: int, dm: bool = False) -> int:
    """On-air bytes: header, path length, addressing, 2-byte MAC, AES blocks."""
    encrypted = math.ceil((5 + text_bytes) / 16) * 16
    return 2 + (2 if dm else 1) + 2 + encrypted


def time_on_air(length: int, sf: int, bw_khz: float, cr: int) -> float:
    """Seconds on air (Semtech formula). cr is 5-8, meaning 4/5 to 4/8."""
    symbol = (2 ** sf) / (bw_khz * 1000)
    low_rate = 1 if symbol >= 0.016 else 0
    preamble = 32 if sf <= 8 else 16  # as the MeshCore firmware sets it
    bits = 8 * length - 4 * sf + 28 + 16
    blocks = max(math.ceil(bits / (4 * (sf - 2 * low_rate))), 0)
    return (preamble + 4.25 + 8 + blocks * cr) * symbol
