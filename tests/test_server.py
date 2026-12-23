import asyncio
import json

from mcp import Client

from triage.engine import Triage
from triage.server import build


def talk(tmp_path, *calls, allow_notes=False, triage=None):
    async def go():
        async with Client(build(triage or Triage(), tmp_path, allow_notes)) as client:
            tools = [t.name for t in (await client.list_tools()).tools]
            return tools, [await client.call_tool(name, args) for name, args in calls]
    return asyncio.run(go())


def body(result):
    return json.loads(result.content[0].text)


def test_four_tools_and_a_full_run(tmp_path):
    reply = {"ticket_id": "T-009", "cause": "how_to", "reply": "Use updated_since with the date of your last sync.", "citations": ["data-freshness.md#syncing-only-what-changed"]}
    tools, (found, checked, saved) = talk(tmp_path, ("get_case", {"ticket_id": "T-009"}), ("check_answer", reply), ("save_note", reply), allow_notes=True)
    assert sorted(tools) == ["add_ticket", "check_answer", "draft_issue", "get_case", "list_tickets", "save_note"]
    assert "cause" not in body(found)
    assert body(checked)["passed"] and body(checked)["route"] == "draft"
    assert body(saved)["saved"] and len(list(tmp_path.iterdir())) == 1


def test_notes_are_off_by_default_and_need_a_passing_reply(tmp_path):
    reply = {"ticket_id": "T-009", "cause": "how_to", "reply": "We will refund you.", "citations": ["made-up"]}
    _, (off,) = talk(tmp_path, ("save_note", reply))
    _, (bad,) = talk(tmp_path, ("save_note", reply), allow_notes=True)
    assert not body(off)["saved"] and not body(bad)["saved"]
    assert list(tmp_path.iterdir()) == []


def test_the_pasted_key_never_reaches_the_assistant(tmp_path):
    _, results = talk(tmp_path, ("list_tickets", {}), ("get_case", {"ticket_id": "T-004"}))
    assert all("9f3kQ7tZ" not in r.model_dump_json() for r in results)


def test_a_wrong_ticket_id_says_so(tmp_path):
    _, (missing,) = talk(tmp_path, ("get_case", {"ticket_id": "T-999"}))
    assert missing.is_error and "There is no ticket" in missing.content[0].text
