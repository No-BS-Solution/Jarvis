"""propose_workflow: validate + describe a candidate; never save; agent can't enable."""

import brain.claude as claude


async def test_propose_lists_steps_and_disclaims_control():
    out = await claude._propose_workflow({
        "name": "Daily digest",
        "steps": [{"title": "Read email"}, {"title": "Summarize"}],
        "trigger": "daily",
    })
    assert "Daily digest" in out
    assert "Read email" in out and "Summarize" in out
    assert "cannot enable it myself" in out.lower()
    assert "daily" in out


async def test_propose_rejects_empty():
    out = await claude._propose_workflow({"name": "x", "steps": []})
    assert "at least one step" in out.lower()


async def test_propose_accepts_plain_string_steps():
    out = await claude._propose_workflow({"name": "y", "steps": ["step one", "step two"]})
    assert "step one" in out and "step two" in out
