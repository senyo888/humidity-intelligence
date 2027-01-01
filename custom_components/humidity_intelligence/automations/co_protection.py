"""Persist only evidence of an active HI emergency, never readings or elapsed time."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from time import monotonic

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from ..const import DOMAIN

_LOGGER = logging.getLogger(__name__)
_RETRY_SECONDS = 30
_CLEAR_TIMEOUT = 1.0


class COProtection:
    """One writer per loaded entry. Unload drains it before allowing replacement."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self._saved = False
        self._pending: asyncio.Task | None = None
        self._retry_at = 0.0
        self.fault = False

    def _store(self) -> Store:
        return Store(
            self.hass, 1, f"{DOMAIN}.{self.entry_id}.co_protection",
            private=True, atomic_writes=True,
        )

    async def async_restore(self) -> bool:
        """Only an explicit, correctly bound HI record can establish protection."""
        try:
            record = await self._store().async_load()
            if record is None:
                return False
            if (not isinstance(record, dict) or record.get("entry_id") != self.entry_id
                    or record.get("active") is not True):
                raise ValueError("Invalid CO protection record")
        except Exception as err:
            self.fault = True
            _LOGGER.error("HI cannot verify earlier CO protection (%s)", type(err).__name__)
            return False
        self._saved = True
        return True

    def protect(self) -> None:
        """Start persistence without delaying the emergency output request."""
        if self._saved or monotonic() < self._retry_at:
            return
        if self._pending is None or self._pending.done():
            self._pending = self.hass.async_create_task(self._save())

    async def _save(self) -> None:
        record = {"entry_id": self.entry_id, "active": True}
        try:
            await self._store().async_save(record)
            # Some Core versions log a failed write without raising. Pending
            # data on the writing Store is not proof of durable storage.
            if not await self.async_restore():
                raise OSError("CO protection write unconfirmed")
        except Exception as err:
            self._failed("save", err)
        else:
            self.fault = False
            self._retry_at = 0.0

    def _failed(self, operation: str, err: Exception) -> None:
        self.fault = True
        self._retry_at = monotonic() + _RETRY_SECONDS
        _LOGGER.error(
            "HI cannot verify CO protection %s (%s). Protection remains active "
            "in memory. Check storage before restarting.", operation, type(err).__name__,
        )

    async def async_drain(self) -> None:
        if self._pending is not None:
            await asyncio.shield(self._pending)

    async def async_clear(self, still_ready: Callable[[], bool], commit: Callable[[], None]) -> None:
        """Keep the writer alive through cancellation and drain it on unload."""
        if (not self._saved or self.hass.is_stopping or monotonic() < self._retry_at
                or (self._pending is not None and not self._pending.done())):
            return
        # The evaluation owns permission to clear. Storage can outlive this
        # bounded wait, but can then only restore the marker, never clear it.
        admitted = True

        def current() -> bool:
            return admitted and still_ready()

        self._pending = self.hass.async_create_task(self._remove_if_ready(current, commit))
        try:
            async with asyncio.timeout(_CLEAR_TIMEOUT):
                await self.async_drain()
        except TimeoutError as err:
            self._failed("clear", err)
        finally:
            admitted = False

    async def _remove_if_ready(
        self, still_ready: Callable[[], bool], commit: Callable[[], None],
    ) -> None:
        if self.hass.is_stopping or not still_ready():
            return
        failure = None
        try:
            await self._store().async_remove()
            if await self._store().async_load() is not None:
                raise OSError("CO protection removal unconfirmed")
        except Exception as err:
            failure = err
        else:
            self._saved = False
            if not self.hass.is_stopping and still_ready():
                self.fault = False
                # No suspension between final evidence check and memory change.
                commit()
                return
        # A high or interrupted hold can arrive during the unlink. Repair a
        # possibly absent marker before this writer relinquishes ownership.
        self._saved = False
        await self._save()
        if failure is not None:
            self._failed("clear", failure)

    async def async_remove_entry(self) -> None:
        """Only explicit entry removal discards an uncleared protection record."""
        await self._store().async_remove()
