# v0.3.0

## Changes by Kind

### Improvement

- Replace LangChain and LangGraph with Google ADK for the agents, their MCP toolsets and A2A task execution
- Configure the model through LLM_MODEL, LLM_BASE_URL and LLM_API_KEY against any OpenAI-compatible inference server, at temperature 0
- Enforce REQUIRE_APPROVAL=1 with ADK tool confirmation, and fail closed when an MCP toolset is unreachable
