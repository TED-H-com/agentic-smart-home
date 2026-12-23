import asyncio
import unittest

from prototypes.readonly_consent import FixtureConsent, Reading

SELECTED = "sensor.preview_temperature"
CANARY = "sensor.preview_canary"


class ConsentPrototypeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []

    async def spy(self, key):
        self.calls.append(key)
        return 23

    async def test_empty_default_and_unselected_canary_never_reach_source(self):
        app = FixtureConsent(self.spy)
        self.assertEqual(await app.read(SELECTED), Reading("not_selected"))
        self.assertEqual(await app.read(None), Reading("not_selected"))
        app.select(SELECTED)
        self.assertEqual(await app.read(CANARY), Reading("not_selected"))
        self.assertEqual(await app.read(SELECTED), Reading("ok", 23))
        self.assertEqual(self.calls, [SELECTED])

    async def test_unknown_selection_does_not_change_permission(self):
        app = FixtureConsent(self.spy)
        with self.assertRaises(ValueError):
            app.select("sensor.real_home")
        self.assertEqual(await app.read(SELECTED), Reading("not_selected"))
        self.assertEqual(self.calls, [])

    async def test_revoke_and_reconnect_never_restore_or_expand_scope(self):
        app = FixtureConsent(self.spy)
        app.select(SELECTED)
        app.revoke()
        self.assertEqual(await app.read(SELECTED), Reading("not_selected"))
        app.select(SELECTED)
        app.disconnect()
        self.assertEqual(await app.read(SELECTED), Reading("disconnected"))
        with self.assertRaises(ValueError):
            app.select(CANARY)
        app.reconnect()
        self.assertEqual(await app.read(SELECTED), Reading("not_selected"))
        self.assertEqual(await app.read(CANARY), Reading("not_selected"))
        self.assertEqual(self.calls, [])

    async def test_revoke_settles_request_before_cancel_resistant_reader_finishes(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()
        release = asyncio.Event()
        finished = asyncio.Event()

        async def slow(key):
            self.calls.append(key)
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
            finally:
                finished.set()
            return 23

        app = FixtureConsent(slow)
        app.select(SELECTED)
        request = asyncio.create_task(app.read(SELECTED))
        try:
            await asyncio.wait_for(started.wait(), timeout=10)
            app.revoke()
            self.assertEqual(
                await asyncio.wait_for(asyncio.shield(request), timeout=10), Reading("revoked")
            )
            await asyncio.wait_for(cancelled.wait(), timeout=10)
            self.assertFalse(finished.is_set())
            self.assertEqual(await app.read(SELECTED), Reading("not_selected"))
            self.assertEqual(await app.read(CANARY), Reading("not_selected"))
            self.assertEqual(self.calls, [SELECTED])
        finally:
            release.set()
            await asyncio.wait_for(finished.wait(), timeout=10)
            await asyncio.wait_for(asyncio.shield(request), timeout=10)
        self.assertEqual(request.result(), Reading("revoked"))

    async def test_caller_cancellation_propagates_without_waiting_for_reader(self):
        started = asyncio.Event()
        cancelled = asyncio.Event()
        release = asyncio.Event()
        finished = asyncio.Event()

        async def slow(key):
            self.calls.append(key)
            started.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                await release.wait()
            finally:
                finished.set()
            return 23

        app = FixtureConsent(slow)
        app.select(SELECTED)
        request = asyncio.create_task(app.read(SELECTED))
        try:
            await asyncio.wait_for(started.wait(), timeout=10)
            request.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(request), timeout=10)
            await asyncio.wait_for(cancelled.wait(), timeout=10)
            self.assertFalse(finished.is_set())
        finally:
            release.set()
            await asyncio.wait_for(finished.wait(), timeout=10)
        self.assertTrue(request.cancelled())
        self.assertEqual(self.calls, [SELECTED])

    async def test_source_error_stays_unavailable_without_another_lookup(self):
        async def unavailable(key):
            self.calls.append(key)
            raise OSError("not available")

        app = FixtureConsent(unavailable)
        app.select(SELECTED)
        self.assertEqual(await app.read(SELECTED), Reading("unavailable"))
        self.assertEqual(self.calls, [SELECTED])

    async def test_reselection_while_read_pending_does_not_return_old_entity(self):
        started = asyncio.Event()

        async def slow(key):
            self.calls.append(key)
            if key == SELECTED:
                started.set()
                await asyncio.Future()
            return 42

        app = FixtureConsent(slow)
        app.select(SELECTED)
        request = asyncio.create_task(app.read(SELECTED))
        await asyncio.wait_for(started.wait(), timeout=10)
        app.select(CANARY)
        self.assertEqual(await asyncio.wait_for(request, timeout=10), Reading("revoked"))
        self.assertEqual(await app.read(SELECTED), Reading("not_selected"))
        self.assertEqual(await app.read(CANARY), Reading("ok", 42))
        self.assertEqual(self.calls, [SELECTED, CANARY])
