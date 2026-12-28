import asyncio
import json

from conftest import TEST, make_config, until

from unhinged.brain import POST_KINDS
from unhinged.web import Panel


async def http(panel, method, path, body=None, token=None):
    reader, writer = await asyncio.open_connection("127.0.0.1", panel.port)
    data = json.dumps(body).encode() if body is not None else b""
    writer.write(f"{method} {path} HTTP/1.1\r\nHost: x\r\nX-Token: {token or ''}\r\n"
                 f"Content-Length: {len(data)}\r\n\r\n".encode() + data)
    head, _, content = (await reader.read()).partition(b"\r\n\r\n")
    writer.close()
    return int(head.split()[1]), content


async def test_panel(rig):
    cfg = make_config()
    cfg.panel.port = 0
    async with rig(cfg) as (bot, node):
        panel = Panel(bot)
        await panel.start()

        async def act(action, **args):
            status, body = await http(panel, "POST", "/api/action", {"action": action, **args}, panel.token)
            return status, json.loads(body)

        status, page = await http(panel, "GET", "/")
        assert status == 200 and panel.token.encode() not in page
        assert (await http(panel, "GET", "/api/state"))[0] == 401
        assert (await http(panel, "POST", "/api/action", {"action": "kill"}, "wrong"))[0] == 401
        assert not bot.settings.halted

        status, body = await http(panel, "GET", "/api/state", token=panel.token)
        state = json.loads(body)
        assert state["node"]["name"] == "UNHINGED.EXE" and state["limit"] == 146
        assert b"secret" not in body and len(state["contacts"]) == 2

        assert (await act("send", channel=TEST, text="typed by a human"))[1]["result"] == "sent"
        assert node.sent[-1] == (TEST, "UNHINGED.EXE: typed by a human")
        assert (await act("send", channel=TEST, text="x" * 150))[0] == 400       # would be cut off
        await act("add_channel", name="#new-place")
        assert "#new-place" in bot.radio.channels.values()
        assert (await act("add_channel", name="Secret Club"))[0] == 400
        await act("add_channel", name="Secret Club", secret="ab" * 16)
        await act("remove_channel", name="#new-place")
        assert "#new-place" not in bot.radio.channels.values()
        await act("node_name", name="LoRa Lunatic")
        assert bot.radio.name == "LoRa Lunatic"
        await act("radio", freq=910.525, bw=62.5, sf=7, cr=5)
        assert (bot.radio.info["radio_freq"], bot.radio.info["radio_sf"]) == (910.525, 7)
        assert (await act("radio", freq=910.525, bw=62.5, sf=99, cr=5))[0] == 400
        await act("advert", flood=True)
        assert node.adverts == 1
        assert (await act("battery"))[1]["result"]["level"] == 4100
        await act("channel", name=TEST, changes={"probability": 0.25})
        assert bot.settings.channel(TEST).probability == 0.25
        assert (await act("channel", name=TEST, changes={"probability": 7}))[0] == 400
        assert (await act("set", key="halted", value=False))[0] == 400
        assert (await act("nonsense"))[0] == 400

        sent = len(node.sent)
        drafts = {(await act("draft", kind=kind, channel=TEST))[1]["result"] for kind in POST_KINDS}
        assert len(drafts) == len(POST_KINDS) and all(len(d.encode()) <= bot.limit(TEST) for d in drafts)
        assert (await act("draft", kind="nonsense"))[0] == 400
        assert len(node.sent) == sent       # writing is not sending

        await act("set", key="live", value=False)
        sent = len(node.sent)
        assert (await act("send", channel=TEST, text="rehearsal"))[1]["result"] == "dry run"
        assert (await act("advert"))[0] == 400 and node.adverts == 1 and len(node.sent) == sent

        assert (await act("kill"))[0] == 200
        assert bot.settings.halted
        await until(bot.stopped.is_set)
        panel.close()
