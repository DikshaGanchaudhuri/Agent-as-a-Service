"""
Multi-agent supervisor system built with LangGraph.

Architecture:
                     ┌───────────────────────────────────────────┐
                     │          SupervisorGraph                  │
                     │                                           │
  user message ─────►│  supervisor  ──routes──►  specialist      │
                     │     LLM                  ├─ ResearchAgent │
                     │                          ├─ CoderAgent    │
                     │                          └─ SQLAgent      │
                     │                                           │
                     │  ◄──────── result ────────────────────────┘
                     └───────────────────────────────────────────┘

Each specialist is a separate ReAct agent with its own tools + prompt.
The supervisor sees the final answer from each specialist and synthesises.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_ollama import ChatOllama
from langgraph.prebuilt import create_react_agent

from app.agent.prompts import (
    CODER_PROMPT,
    RESEARCH_PROMPT,
    SQL_PROMPT,
    SUPERVISOR_PROMPT,
)
from app.agent.tools import (
    ALL_TOOLS,
    CODER_TOOLS,
    RESEARCH_TOOLS,
    SQL_TOOLS,
)
from app.core.config import settings
from app.core.logger import logger
from app.models.schemas import AgentType

def _make_llm(temperature: float = 0.1) -> ChatOllama:
    return ChatOllama(
        model=settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=temperature,
    )

class ResearchAgent:
    def __init__(self):
        self._graph = create_react_agent(
            _make_llm(), tools=RESEARCH_TOOLS, state_modifier=RESEARCH_PROMPT
        )
        self.name = "ResearchAgent"

    async def run(self, task: str) -> str:
        output = await self._graph.ainvoke(
            {"messages": [HumanMessage(content=task)]},
            config={"recursion_limit": settings.max_iterations * 2},
        )
        return _extract_final_answer(output["messages"])


class CoderAgent:
    def __init__(self):
        self._graph = create_react_agent(
            _make_llm(), tools=CODER_TOOLS, state_modifier=CODER_PROMPT
        )
        self.name = "CoderAgent"

    async def run(self, task: str) -> str:
        output = await self._graph.ainvoke(
            {"messages": [HumanMessage(content=task)]},
            config={"recursion_limit": settings.max_iterations * 2},
        )
        return _extract_final_answer(output["messages"])


class SQLAgent:
    def __init__(self):
        self._graph = create_react_agent(
            _make_llm(), tools=SQL_TOOLS, state_modifier=SQL_PROMPT
        )
        self.name = "SQLAgent"

    async def run(self, task: str) -> str:
        output = await self._graph.ainvoke(
            {"messages": [HumanMessage(content=task)]},
            config={"recursion_limit": settings.max_iterations * 2},
        )
        return _extract_final_answer(output["messages"])

class AgentGraph:
    """
    Public interface used by the API layer.

    Modes:
      - AgentType.SUPERVISOR  → supervisor picks the best agent automatically
      - AgentType.RESEARCH    → always use ResearchAgent
      - AgentType.CODER       → always use CoderAgent
      - AgentType.SQL         → always use SQLAgent
    """

    def __init__(self):
        # Specialist agents
        self._research = ResearchAgent()
        self._coder    = CoderAgent()
        self._sql      = SQLAgent()

        # Supervisor has ALL tools and decides how to route
        self._supervisor_graph = create_react_agent(
            _make_llm(),
            tools=ALL_TOOLS,
            state_modifier=SUPERVISOR_PROMPT,
        )

    async def run(
        self,
        task: str,
        agent_type: AgentType = AgentType.SUPERVISOR,
        history: Optional[List[dict]] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Execute *task* and return:
          {
            "result":     str,           # final answer
            "steps":      list[dict],    # tool calls made
            "agent_used": str,           # which agent ran
            "success":    bool,
          }
        """
        logger.info(
            "agent.run.start",
            agent_type=agent_type,
            task_preview=task[:120],
        )

        full_task = task
        if context:
            full_task += f"\n\nAdditional context: {context}"

        if agent_type == AgentType.RESEARCH:
            result = await self._research.run(full_task)
            return {"result": result, "steps": [], "agent_used": "ResearchAgent", "success": True}

        if agent_type == AgentType.CODER:
            result = await self._coder.run(full_task)
            return {"result": result, "steps": [], "agent_used": "CoderAgent", "success": True}

        if agent_type == AgentType.SQL:
            result = await self._sql.run(full_task)
            return {"result": result, "steps": [], "agent_used": "SQLAgent", "success": True}

        messages = _build_messages(full_task, history)

        try:
            output = await self._supervisor_graph.ainvoke(
                {"messages": messages},
                config={"recursion_limit": settings.max_iterations * 2},
            )
            all_messages: List[BaseMessage] = output.get("messages", [])
            steps        = _extract_steps(all_messages)
            final_answer = _extract_final_answer(all_messages)
            agent_used   = _detect_agent_used(steps)

            logger.info(
                "agent.run.complete",
                steps=len(steps),
                agent_used=agent_used,
            )
            return {
                "result":     final_answer,
                "steps":      steps,
                "agent_used": agent_used,
                "success":    True,
            }

        except Exception as exc:
            logger.error("agent.run.error", error=str(exc))
            raise

    async def stream(
        self,
        task: str,
        agent_type: AgentType = AgentType.SUPERVISOR,
        history: Optional[List[dict]] = None,
        context: Optional[Dict[str, Any]] = None,
    ):
        """
        Async generator that yields token chunks as the agent thinks.
        Each yielded value is a dict: {"type": "token"|"tool"|"done", "data": str}

        Usage:
            async for chunk in agent_graph.stream(task):
                print(chunk["data"], end="", flush=True)
        """
        full_task = task
        if context:
            full_task += f"\n\nAdditional context: {context}"

        messages = _build_messages(full_task, history)
        graph    = self._supervisor_graph

        async for event in graph.astream_events(
            {"messages": messages},
            config={"recursion_limit": settings.max_iterations * 2},
            version="v2",
        ):
            kind = event.get("event", "")
            data = event.get("data", {})

            if kind == "on_chat_model_stream":
                chunk = data.get("chunk")
                if chunk and hasattr(chunk, "content"):
                    content = chunk.content
                    if isinstance(content, str) and content:
                        yield {"type": "token", "data": content}
                    elif isinstance(content, list):
                        for block in content:
                            if isinstance(block, dict) and block.get("type") == "text":
                                text = block.get("text", "")
                                if text:
                                    yield {"type": "token", "data": text}

            elif kind == "on_tool_start":
                tool_name  = event.get("name", "unknown_tool")
                tool_input = str(data.get("input", ""))[:200]
                yield {
                    "type": "tool",
                    "data": f"\n Calling tool: **{tool_name}**\n   Input: {tool_input}\n",
                }

            elif kind == "on_tool_end":
                tool_name   = event.get("name", "unknown_tool")
                tool_output = str(data.get("output", ""))[:300]
                yield {
                    "type": "tool_result",
                    "data": f"   {tool_name} result: {tool_output}\n\n",
                }

        yield {"type": "done", "data": ""}

def _build_messages(
    task: str,
    history: Optional[List[dict]] = None,
) -> List[BaseMessage]:
    """
    Convert flat history dicts + new task into LangChain BaseMessage list.
    The history (prior conversation turns) is prepended so the agent has context.
    """
    from langchain_core.messages import HumanMessage, AIMessage

    messages: List[BaseMessage] = []

    if history:
        for msg in history:
            role    = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                messages.append(HumanMessage(content=content))
            else:
                messages.append(AIMessage(content=content))

    messages.append(HumanMessage(content=task))
    return messages


def _extract_steps(messages: List[BaseMessage]) -> List[Dict[str, Any]]:
    steps: list = []
    for msg in messages:
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                steps.append({"type": "tool_call", "tool": tc["name"], "input": tc["args"]})
        elif hasattr(msg, "name") and msg.name:
            steps.append({"type": "tool_result", "tool": msg.name, "output": str(msg.content)[:600]})
    return steps


def _extract_final_answer(messages: List[BaseMessage]) -> str:
    for msg in reversed(messages):
        if not isinstance(msg, AIMessage):
            continue
        if isinstance(msg.content, str) and msg.content.strip():
            return msg.content.strip()
        if isinstance(msg.content, list):
            for block in msg.content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text", "").strip()
                    if text:
                        return text
    return "No response generated."


def _detect_agent_used(steps: List[Dict[str, Any]]) -> str:
    """Infer which specialist was used based on the tools called."""
    tools_called = {s["tool"] for s in steps if s.get("type") == "tool_call"}
    if tools_called & {"sql_query", "list_db_tables"}:
        return "SQLAgent (via supervisor)"
    if tools_called & {"python_executor"}:
        return "CoderAgent (via supervisor)"
    if tools_called & {"web_search", "fetch_url_content"}:
        return "ResearchAgent (via supervisor)"
    if tools_called & {"call_http_api"}:
        return "WorkflowAgent (via supervisor)"
    return "Supervisor (direct response)"

agent_graph = AgentGraph()