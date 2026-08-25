from __future__ import annotations

import socket
from typing import Final

BOOTSTRAP_ORDER: Final = "aliases_before_sentinel"
CAPTURED_CONNECT = socket.socket.connect
