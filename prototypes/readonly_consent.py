"""Synthetic-only prototype. Not shipped or wired to HAOS, a model, or a network."""
import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

State = int | str
Reader = Callable[[str], Awaitable[State]]
FIXTURE_CATALOG = frozenset({"sensor.preview_temperature", "sensor.preview_canary"})


@dataclass(frozen=True)
class Reading:
    status: Literal["ok", "not_selected", "disconnected", "revoked", "unavailable"]
    value: State | None = None


class FixtureConsent:
    """Single-event-loop demo of ensuring consent precedes each source read."""

    def __init__(self, reader: Reader) -> None:
        self._reader = reader
        self._connected = True
        self._selected: str | None = None
        self._generation = 0
        self._waiters: dict[asyncio.Future[None], asyncio.Task[State | None]] = {}
        self._readers: set[asyncio.Task[State | None]] = set()

    def select(self, entity_id: str) -> None:
        if not self._connected or entity_id not in FIXTURE_CATALOG:
            raise ValueError("fixture selection unavailable")
        if self._selected != entity_id:
            self._invalidate()
            self._selected = entity_id

    def _invalidate(self) -> None:
        self._generation += 1
        self._selected = None
        for revoked, reader in self._waiters.items():
            if not revoked.done():
                revoked.set_result(None)
                reader.cancel()

    def revoke(self) -> None:
        self._invalidate()

    def disconnect(self) -> None:
        self._connected = False
        self._invalidate()

    def reconnect(self) -> None:
        self._connected = True

    def _reader_done(self, reader: asyncio.Task[State | None]) -> None:
        self._readers.discard(reader)
        if not reader.cancelled():
            # Observe errors even when the request already returned on revocation.
            reader.exception()

    async def read(self, entity_id: str | None) -> Reading:
        if not self._connected:
            return Reading("disconnected")
        if entity_id is None or entity_id != self._selected:
            return Reading("not_selected")
        generation = self._generation

        async def read_if_current() -> State | None:
            if generation != self._generation:
                return None
            return await self._reader(entity_id)

        revoked = asyncio.get_running_loop().create_future()
        reader = asyncio.create_task(read_if_current())
        self._readers.add(reader)
        reader.add_done_callback(self._reader_done)
        self._waiters[revoked] = reader
        try:
            # Consent changes wake the caller independently of reader cancellation.
            await asyncio.wait((reader, revoked), return_when=asyncio.FIRST_COMPLETED)
            if generation != self._generation:
                return Reading("revoked")
            try:
                value = reader.result()
            except OSError:
                return Reading("unavailable")
            return Reading("unavailable") if value is None else Reading("ok", value)
        finally:
            self._waiters.pop(revoked)
            if not revoked.done():
                revoked.cancel()
                if not reader.done():
                    reader.cancel()
