"""Catalog toolkits: every Scavio endpoint. HTTP is stubbed, so no key or network is used."""

import json

import pytest
from scavio import ScavioClient

from composio_scavio import build_scavio_agent_toolkit, build_scavio_platform_toolkit


def run(tool, **kwargs):
    return tool.execute(tool.input_params(**kwargs), None)


def by_slug(toolkit):
    return {t.slug: t for t in toolkit._tools}


def test_agent_toolkit_has_three_tools():
    tk = build_scavio_agent_toolkit(client=ScavioClient(api_key="sk_test"))
    assert sorted(by_slug(tk)) == ["CALL_TOOL", "GET_TOOL_DETAILS", "SEARCH_TOOLS"]
    tools = by_slug(tk)
    found = run(tools["SEARCH_TOOLS"], query="etsy ceramic mug")
    assert found["tools"][0]["name"] == "etsy_search"
    assert run(tools["GET_TOOL_DETAILS"], name="etsy_search")["path"] == "/api/v1/etsy/search"
    assert "needs query" in json.dumps(run(tools["CALL_TOOL"], name="etsy_search"))


def test_platform_toolkit_one_tool_per_endpoint():
    tk = build_scavio_platform_toolkit(["costco", "Home Depot"], client=ScavioClient(api_key="sk_test"))
    tools = by_slug(tk)
    assert "SCAVIO_COSTCO_GAS" in tools and "SCAVIO_HOMEDEPOT_CLEARANCE" in tools
    clearance = tools["SCAVIO_HOMEDEPOT_CLEARANCE"]
    assert "credit" in clearance.description
    assert "store_id" in clearance.input_schema.get("required", [])
    with pytest.raises(Exception):
        clearance.input_params()  # store_id is required


def test_platform_tool_calls_the_endpoint(monkeypatch):
    c = ScavioClient(api_key="sk_test")
    seen = []
    monkeypatch.setattr(c.tools, "call", lambda name, args=None: seen.append((name, args)) or {"data": {}})
    tools = by_slug(build_scavio_platform_toolkit("homedepot", client=c))
    run(tools["SCAVIO_HOMEDEPOT_CLEARANCE"], store_id="1103")
    assert seen == [("homedepot_clearance", {"store_id": "1103"})]


def test_errors_come_back_as_data(monkeypatch):
    c = ScavioClient(api_key="sk_test")

    def boom(name, args=None):
        raise RuntimeError("upstream down")

    monkeypatch.setattr(c.tools, "call", boom)
    tools = by_slug(build_scavio_platform_toolkit("homedepot", client=c))
    assert run(tools["SCAVIO_HOMEDEPOT_CLEARANCE"], store_id="1") == {"error": "upstream down"}


def test_unknown_platform_fails_loudly():
    with pytest.raises(Exception, match="Unknown platform"):
        build_scavio_platform_toolkit("not-a-site", client=ScavioClient(api_key="sk_test"))


def test_missing_key(monkeypatch):
    monkeypatch.delenv("SCAVIO_API_KEY", raising=False)
    with pytest.raises(ValueError):
        build_scavio_agent_toolkit()
