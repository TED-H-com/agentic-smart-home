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
        self._pending: set[asyncio.Task[State | None]] = set()

    def select(self, entity_id: str) -> None:
        if not self._connected or entity_id not in FIXTURE_CATALOG:
            raise ValueError("fixture selection unavailable")
        if self._selected != entity_id:
            self._invalidate()
            self._selected = entity_id

    def _invalidate(self) -> None:
        self._generation += 1
        self._selected = None
        for pending in tuple(self._pending):
            pending.cancel()

    def revoke(self) -> None:
        self._invalidate()

    def disconnect(self) -> None:
        self._connected = False
        self._invalidate()

    def reconnect(self) -> None:
        self._connected = True

    async def read(self, entity_id: str) -> Reading:
        if not self._connected:
            return Reading("disconnected")
        if self._selected is None or entity_id != self._selected:
            return Reading("not_selected")
        generation = self._generation

        async def read_if_current() -> State | None:
            if generation != self._generation:
                return None
            return await self._reader(entity_id)

        pending = asyncio.create_task(read_if_current())
        self._pending.add(pending)
        try:
            value = await pending
        except asyncio.CancelledError:
            # A caller's own cancellation still propagates.
            caller = asyncio.current_task()
            if (caller is not None and caller.cancelling()) or generation == self._generation:
                raise
            return Reading("revoked")
        except OSError:
            return Reading("revoked" if generation != self._generation else "unavailable")
        finally:
            self._pending.discard(pending)
        if generation != self._generation:
            return Reading("revoked")
        return Reading("unavailable") if value is None else Reading("ok", value)
