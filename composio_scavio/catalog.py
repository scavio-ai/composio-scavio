"""Every Scavio endpoint as Composio tools, from the tool list bundled with ``scavio``.

Two toolkits, used alongside ``build_scavio_toolkit()`` or on their own::

    from composio import Composio
    from composio_scavio import build_scavio_agent_toolkit, build_scavio_platform_toolkit

    session = Composio().create(
        user_id="user_1",
        experimental={"custom_toolkits": [
            build_scavio_agent_toolkit(),                         # search_tools, get_tool_details, call_tool
            build_scavio_platform_toolkit(["costco", "walmart"]),  # every endpoint of two platforms
        ]},
    )

Searching and reading a tool's details are free; calling a tool bills that endpoint's
credits, stated in its description. Errors come back as ``{"error": ...}``.
"""

import os
from typing import Any, Callable, Dict, Iterable, Optional, Union

from composio import ExperimentalToolkit
from pydantic import BaseModel, ConfigDict, Field
from scavio import ScavioClient


class SearchToolsInput(BaseModel):
    query: str = Field(..., description="What you need, with the site name if known.")
    limit: Optional[int] = Field(None, ge=1, le=20, description="Tools to return, default 8.")


class GetToolDetailsInput(BaseModel):
    name: str = Field(..., description="Tool name, e.g. walmart_reviews.")


class CallToolInput(BaseModel):
    name: str = Field(..., description="Tool name from search_tools.")
    arguments: Dict[str, Any] = Field(default_factory=dict, description="The tool's inputs.")


_AGENT_INPUTS = {
    "search_tools": SearchToolsInput,
    "get_tool_details": GetToolDetailsInput,
    "call_tool": CallToolInput,
}


def _client(api_key: Optional[str], client: Optional[ScavioClient]) -> ScavioClient:
    if client is not None:
        return client
    key = api_key or os.environ.get("SCAVIO_API_KEY")
    if not key:
        raise ValueError("Scavio API key is required. Pass api_key or set SCAVIO_API_KEY.")
    return ScavioClient(api_key=key)


def scavio_tool_name(name: str) -> str:
    """Catalog name to tool function name: prefixed, hyphens made underscores."""
    return "scavio_" + name.replace("-", "_")


def _register(
    toolkit: ExperimentalToolkit,
    fn_name: str,
    model: Any,
    description: str,
    run: Callable[[Dict[str, Any]], Dict[str, Any]],
) -> None:
    def tool_fn(input: BaseModel, ctx: Any = None) -> dict:
        try:
            return run(input.model_dump(by_alias=True, exclude_none=True))
        except Exception as exc:  # noqa: BLE001 - the model reads the error
            return {"error": str(exc)}

    tool_fn.__name__ = fn_name
    tool_fn.__qualname__ = fn_name
    tool_fn.__annotations__ = {"input": model, "ctx": Any, "return": dict}
    toolkit.tool(tool_fn, slug=fn_name.upper(), description=description)


def build_scavio_agent_toolkit(
    api_key: Optional[str] = None, *, client: Optional[ScavioClient] = None
) -> ExperimentalToolkit:
    """search_tools, get_tool_details and call_tool: three tools for every Scavio endpoint.

    The agent describes the data it needs, reads the inputs of the tool it picked and calls
    it. An input the API refuses returns the tool's schema and is not charged.
    """
    scavio = _client(api_key, client)
    toolkit = ExperimentalToolkit(
        slug="SCAVIO_AGENT",
        name="Scavio agent tools",
        description=(
            "Find and call any of Scavio's 2,400+ live data endpoints on 337 platforms: "
            "search_tools, get_tool_details, call_tool."
        ),
    )
    for spec in scavio.tools.agent_tools("json_schema"):
        name = spec["name"]
        _register(
            toolkit,
            name,
            _AGENT_INPUTS[name],
            spec["description"],
            lambda args, name=name: scavio.tools.run_agent_tool(name, args),
        )
    return toolkit


def build_scavio_platform_toolkit(
    platforms: Union[str, Iterable[str]],
    api_key: Optional[str] = None,
    *,
    client: Optional[ScavioClient] = None,
) -> ExperimentalToolkit:
    """Every endpoint of the named platforms as its own tool, e.g. ``["costco", "walmart"]``.

    Slugs are ``SCAVIO_<NAME>`` under this toolkit (``scavio_costco_gas``); descriptions state
    the credit cost. Keep the list short: every tool's definition is sent to the model.
    """
    scavio = _client(api_key, client)
    names = [platforms] if isinstance(platforms, str) else list(platforms)
    toolkit = ExperimentalToolkit(
        slug="SCAVIO_API",
        name="Scavio " + ", ".join(names),
        description="Live data from Scavio, one tool per endpoint: " + ", ".join(names) + ".",
    )
    for d in scavio.tools.definitions(platforms=names, format="json_schema"):
        name = d["name"]
        _register(
            toolkit,
            scavio_tool_name(name),
            scavio.tools.input_model(name),
            d["description"],
            lambda args, name=name: scavio.tools.call(name, args),
        )
    return toolkit
