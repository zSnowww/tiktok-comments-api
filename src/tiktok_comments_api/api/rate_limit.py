"""Bounded, per-process admission limit for extraction requests."""
from __future__ import annotations

import asyncio
import ipaddress
import math
import time
from collections import OrderedDict, deque

from fastapi import Request


class ExtractionRateLimiter:
    def __init__(self, per_minute: int, global_per_minute: int, *, trust_cf_ip: bool):
        self.per_minute = per_minute
        self.global_per_minute = global_per_minute
        self.trust_cf_ip = trust_cf_ip
        self._lock = asyncio.Lock()
        self._global: deque[float] = deque()
        self._clients: OrderedDict[str, deque[float]] = OrderedDict()

    def _client_ip(self, request: Request) -> str:
        peer = request.client.host if request.client else "unknown"
        if self.trust_cf_ip:
            forwarded = request.headers.get("CF-Connecting-IP", "")
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
        return peer

    async def allow(self, request: Request) -> int:
        """Return 0 when admitted, otherwise the Retry-After delay in seconds."""
        now = time.monotonic()
        ip = self._client_ip(request)
        async with self._lock:
            while self._global and self._global[0] <= now - 60:
                self._global.popleft()
            if len(self._global) >= self.global_per_minute:
                return max(1, math.ceil(self._global[0] + 60 - now))

            hits = self._clients.setdefault(ip, deque())
            self._clients.move_to_end(ip)
            while hits and hits[0] <= now - 60:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return max(1, math.ceil(hits[0] + 60 - now))

            hits.append(now)
            self._global.append(now)
            # Evict only idle clients; active clients retain their limits.
            if len(self._clients) > 4096:
                for key in list(self._clients):
                    if key != ip and (not self._clients[key] or self._clients[key][-1] <= now - 60):
                        del self._clients[key]
                    if len(self._clients) <= 4096:
                        break
            return 0
