"""Tool registry for the agent.

A tool is an async function plus the JSON schema the LLM sees. The registry
turns schemas into the OpenAI-style list that LangChain's bind_tools takes,
and runs a tool by name. Running never raises: a bad tool name or a tool
that fails comes back as {"success": False, "error": ...} so the agent loop
can show the error to the model and carry on.
"""
from dataclasses import dataclass
from typing import Any, Awaitable, Callable


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict          # JSON schema of the arguments
    func: Callable[..., Awaitable[Any]]

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def ok(result) -> dict:
    return {"success": True, "result": result, "error": None}


def fail(error: str) -> dict:
    return {"success": False, "result": None, "error": error}


class ToolRegistry:
    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> Tool:
        self.tools[tool.name] = tool
        return tool

    def names(self) -> list[str]:
        return list(self.tools)

    def schemas(self) -> list[dict]:
        return [t.schema() for t in self.tools.values()]

    async def execute(self, name: str, args: dict | None = None) -> dict:
        tool = self.tools.get(name)
        if tool is None:
            return fail(f"Unknown tool '{name}'. Available: {', '.join(self.tools)}")
        try:
            return ok(await tool.func(**(args or {})))
        except TypeError as e:  # wrong or missing arguments from the model
            return fail(f"Bad arguments for {name}: {e}")
        except Exception as e:
            return fail(f"{name} failed: {e}")
