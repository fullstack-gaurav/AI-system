import json
import os
import re
from typing import Any

import anyio

from agent.context.context_builder import ContextBuilder
from agent.manager.agent_loop import AgentLoop
from agent.skills.skill_loader import SkillLoader
from agent.utils.schemas import ContextRequest, SkillResponse
from common.logging import get_logger, setup_logging
from infrastructure.mcp.client import MCPClient, MCPClientError, MCPTool

setup_logging()
logger = get_logger(__name__)

MCP_SERVERS = ("data", "risk", "operations", "monitoring", "model")
_TOOL_NAME = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")


def mcp_clients_for_gateway(gateway_url: str) -> dict[str, MCPClient]:
    base = gateway_url.removesuffix("/mcp").rstrip("/")
    return {name: MCPClient(f"{base}/{name}/mcp") for name in MCP_SERVERS}

class AgentOrchestrator:
    
    def __init__(self, 
                 agent_loop: AgentLoop,
                 skill_loader: SkillLoader,
                 context_builder: ContextBuilder,
                 mcp_clients: dict[str, MCPClient],
                 ):
        self.agent_loop = agent_loop
        self.skill_loader = skill_loader
        self.context_builder = context_builder
        self.mcp_clients = mcp_clients

    async def run(
            self,
            user_id: int,
            session_id: str,
            prompt: str):

        logger.info("Agent run start")

        # Select revelant skills
        skill, selected_skills = self._select_skills(prompt)
        logger.info(f"selected_skills: {selected_skills}")

        # Tools named in those skills. The loop decides whether to call them.
        allowed_tools = await self._allowed_tools(selected_skills)
        logger.info(f"allowed_tools: {[tool.name for _, tool in allowed_tools]}")

        # Build context
        base_context = self._build_context(user_id, session_id, prompt)

        execution_context = self._build_execution_context(
            base_context, skill, selected_skills
        )

        logger.info("Agent loop start")
        return await self.agent_loop.run(execution_context, allowed_tools, self.mcp_clients)

    def _build_context(self, user_id: int, session_id: str, prompt: str):
        return self.context_builder.build(ContextRequest(user_id = user_id, session_id = session_id, prompt = prompt))

    async def _allowed_tools(self, selected_skills: list[str]) -> list[tuple[str, MCPTool]]:
        allowed = self._tool_names(selected_skills)
        if not allowed:
            return []
        return await self._tools_for_skills(allowed)

    async def _tools_for_skills(self, allowed: set[str]) -> list[tuple[str, MCPTool]]:
        found: list[tuple[str, MCPTool]] = []
        for server, client in self.mcp_clients.items():
            try:
                tools = await client.list_tools()
            except MCPClientError as exc:
                logger.info(f"mcp server {server} unavailable: {exc}")
                continue
            found.extend((server, tool) for tool in tools if tool.name in allowed)
        return found

    @staticmethod
    def _tool_names(skill_instructions: list[str]) -> set[str]:
        names: set[str] = set()
        for text in skill_instructions:
            names.update(_TOOL_NAME.findall(text))
        return names

    def _select_skills(self, prompt: str) -> tuple[SkillResponse, list[str]]:

        skill_prompt = self.skill_loader.get_skill_description(prompt)            
        raw_response = self.agent_loop.run_once(skill_prompt)
        skill_llm_response = self._parse_skill(raw_response)

        # A direct answer has no skill to load. The loader rejects an empty list.
        if not skill_llm_response.skills:
            return skill_llm_response, []
        selected_skills = self.skill_loader.load_specific_skills(skill_llm_response.skills)
        return skill_llm_response, selected_skills


    @staticmethod
    def _build_execution_context(
        base_context: str,
        skill: SkillResponse,
        skill_instructions: list[str],
    ) -> str:
        selected_skills = [skill for skill in skill.skills if skill]
        sections = [
            "You are the execution agent. Answer the user's request using the supplied context "
            "and the tools you are given. Call a tool when the skill instructions name one. "
            "Do not invent data that a tool did not return.",
            "Skill-routing skill:\n"
            f"- Route: {skill.route}\n"
            f"- Skill: {skill.skills or 'None'}\n"            
            f"- Required inputs: {', '.join(skill.required_inputs) or 'None'}\n"
            f"- Missing information: {', '.join(skill.missing_information) or 'None'}\n",            
        ]
        if selected_skills:
            sections.append("Selected skill names:\n" + "\n".join(f"- {name}" for name in selected_skills))
        if skill_instructions:
            sections.append("Selected skill instructions:\n" + "\n\n".join(skill_instructions))
        sections.append("Application context:\n" + base_context)
        return "\n\n".join(sections)
    
    @staticmethod
    def _parse_skill(raw_response: str) -> SkillResponse:
        try:
            payload: Any = json.loads(_json_object(raw_response))
        except json.JSONDecodeError as exc:
            raise ValueError("Skill router returned invalid JSON") from exc

        try:
            return SkillResponse.model_validate(payload)
        except Exception as exc:
            raise ValueError("Skill router returned an invalid skill schema") from exc


def _json_object(raw_response: str) -> str:
    candidate = raw_response.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("\n", 1)[1] if "\n" in candidate else ""
        if candidate.rstrip().endswith("```"):
            candidate = candidate.rstrip()[:-3].strip()
    return candidate


# if __name__ == "__main__":
#     from infrastructure.llm.client import LLMClient

#     llm_client = LLMClient()
#     agent_loop = AgentLoop(llm_client)

#     skill_loader = SkillLoader()
#     context_builder = ContextBuilder()

#     agent_orchestrator = AgentOrchestrator(
#         agent_loop,
#         skill_loader,
#         context_builder,
#         mcp_clients_for_gateway(os.environ.get("MCP_GATEWAY_URL", "http://127.0.0.1:8000")),
#     )

#     print(anyio.run(
#         agent_orchestrator.run,
#         0,
#         "3e32aed9-d5c5-4a55-b81",
#         "What are my personal details?",
#     ))