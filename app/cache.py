"""In-memory cache keyed by (organization id, dataset). Entries live 10 minutes at most."""

from __future__ import annotations

import threading
import time

TTL_SECONDS = 600


class TTLCache:
    def __init__(self, ttl: float = TTL_SECONDS, clock=time.time):
        self.ttl = ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._items: dict[tuple[str, str], tuple[float, object]] = {}

    def get(self, org_id: str, dataset: str):
        """Return (value, stored_at), or (None, None) when missing or expired."""
        key = (str(org_id), dataset)
        with self._lock:
            entry = self._items.get(key)
            if entry is None:
                return None, None
            stored_at, value = entry
            if self._clock() - stored_at > self.ttl:
                del self._items[key]
                return None, None
            return value, stored_at

    def put(self, org_id: str, dataset: str, value) -> None:
        with self._lock:
            self._items[(str(org_id), dataset)] = (self._clock(), value)

    def get_or_fetch(self, org_id: str, dataset: str, fetch):
        """Return (value, from_cache)."""
        value, _ = self.get(org_id, dataset)
        if value is not None:
            return value, True
        value = fetch()
        self.put(org_id, dataset, value)
        return value, False

    def clear(self, org_id: str | None = None, datasets: list[str] | None = None) -> int:
        with self._lock:
            keys = [
                key
                for key in self._items
                if (org_id is None or key[0] == str(org_id))
                and (datasets is None or key[1] in datasets)
            ]
            for key in keys:
                del self._items[key]
            return len(keys)


cache = TTLCache()
