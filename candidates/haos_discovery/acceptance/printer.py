"""Read-only IPP endpoint for the isolated Core acceptance network."""
import asyncio

from aiohttp import ClientSession, web
from pyipp import IPP
from pyipp.enums import IppStatus, IppTag
from pyipp.serializer import construct_attribute, encode_dict

UUID = "61a6e682-3b4c-4c1b-a216-42126d7ad8b6"
PORT = 8631
PATH = "/ipp/print"


async def attributes(request: web.Request) -> web.Response:
    """Respond only to Get-Printer-Attributes, echoing the IPP request ID."""
    body = await request.read()
    if len(body) < 9 or body[2:4] != b"\x00\x0b":
        raise web.HTTPBadRequest()
    response = encode_dict({
        "version": tuple(body[:2]), "operation": IppStatus.OK,
        "request-id": int.from_bytes(body[4:8], "big", signed=True),
        "operation-attributes-tag": {"attributes-charset": "utf-8", "attributes-natural-language": "en"},
        "printer-attributes-tag": {"printer-state": 3, "printer-state-reasons": "none"},
    })
    # Insert the optional identity fields before the end-of-attributes tag.
    identity = (
        construct_attribute("printer-name", "Lab Printer", IppTag.NAME)
        + construct_attribute("printer-make-and-model", "Example Lab Printer", IppTag.TEXT)
        + construct_attribute("printer-uuid", "urn:uuid:" + UUID, IppTag.URI)
    )
    return web.Response(body=response[:-1] + identity + response[-1:], content_type="application/ipp")


async def self_test() -> None:
    app = web.Application(client_max_size=65536)
    app.router.add_post(PATH, attributes)
    runner = web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", PORT).start()
        async with IPP("127.0.0.1", port=PORT) as client:
            printer = await client.printer()
            assert printer.info.uuid == UUID and printer.state.printer_state == "idle"
        job = b"\x02\x00\x00\x02" + bytes(5)
        async with (
            ClientSession() as http,
            http.post(f"http://127.0.0.1:{PORT}{PATH}", data=job) as result,
        ):
            assert result.status == 400
        print("PASS: IPP client read printer identity and state, print jobs rejected")
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(self_test())
