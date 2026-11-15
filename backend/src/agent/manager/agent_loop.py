import json
from typing import Any

import anyio

from common.logging import get_logger
from infrastructure.llm.client import LLMClient
from infrastructure.mcp.client import MCPClient, MCPClientError, MCPTool

logger = get_logger(__name__)

MAX_TOOL_ROUNDS = 2


class AgentLoop:

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    def run_once(self, prompt: str) -> str:
        return self.llm_client.run_model(prompt).output_text

    async def run(
        self,
        prompt: str,
        allowed_tools: list[tuple[str, MCPTool]],
        mcp_clients: dict[str, MCPClient],
    ) -> str:
        tool_specs, tool_lookup = self._function_tools(allowed_tools)
        tools = tool_specs or None
        model_input: str | list[dict[str, Any]] = prompt
        previous_response_id: str | None = None
        response = None

        for _ in range(MAX_TOOL_ROUNDS):
            response = self.llm_client.run_model(
                model_input,
                tools=tools,
                previous_response_id=previous_response_id,
            )
            calls = [
                item for item in (response.output or [])
                if getattr(item, "type", None) == "function_call"
            ]
            if not calls:
                return response.output_text

            logger.info(f"tool_calls: {[call.name for call in calls]}")
            model_input = []
            for call in calls:
                model_input.append(await self._execute_call(call, tool_lookup, mcp_clients))
            previous_response_id = response.id

        text = "" if response is None else response.output_text
        return text or "Tool call limit reached before a final answer."

    async def _execute_call(
        self,
        call: Any,
        tool_lookup: dict[str, tuple[str, str]],
        mcp_clients: dict[str, MCPClient],
    ) -> dict[str, str]:
        function_name = call.name
        target = tool_lookup.get(function_name)
        if target is None:
            output = f"Tool {function_name} is not allowed."
        else:
            server, tool_name = target
            client = mcp_clients.get(server)
            arguments = self._arguments(getattr(call, "arguments", None))
            if client is None:
                output = f"No MCP client for server {server}."
            elif arguments is None:
                output = "Tool arguments were not valid JSON."
            else:
                try:
                    result = await client.call_tool(tool_name, arguments)
                except MCPClientError as exc:
                    output = f"{server}.{tool_name} failed: {exc}"
                else:
                    payload = result.structured_content if result.structured_content is not None else result.content
                    output = json.dumps(payload, default=str)
        return {
            "type": "function_call_output",
            "call_id": call.call_id,
            "output": output,
        }

    @staticmethod
    def _arguments(raw: Any) -> dict[str, Any] | None:
        if raw is None or raw == "":
            return {}
        if isinstance(raw, dict):
            return raw
        if not isinstance(raw, str):
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return None
        if not isinstance(parsed, dict):
            return None
        return parsed

    @staticmethod
    def _function_tools(
        allowed_tools: list[tuple[str, MCPTool]],
    ) -> tuple[list[dict[str, Any]], dict[str, tuple[str, str]]]:
        names = [tool.name for _, tool in allowed_tools]
        duplicated = {name for name in names if names.count(name) > 1}
        specs: list[dict[str, Any]] = []
        lookup: dict[str, tuple[str, str]] = {}
        for server, tool in allowed_tools:
            function_name = f"{server}__{tool.name}" if tool.name in duplicated else tool.name
            lookup[function_name] = (server, tool.name)
            parameters = tool.input_schema or {"type": "object", "properties": {}}
            if "type" not in parameters:
                parameters = {"type": "object", **parameters}
            specs.append({
                "type": "function",
                "name": function_name,
                "description": tool.description or tool.name,
                "parameters": parameters,
            })
        return specs, lookup

if __name__ == "__main__":
    llm_client = LLMClient()
    agent_loop = AgentLoop(llm_client)
    print(anyio.run(agent_loop.run, "What are my personal details?", [], {}))
