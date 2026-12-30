# abmseed-mcp

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant run [abmseed](https://github.com/kent-tokyo/abmseed)'s built-in agent-based models: segregation, epidemics, opinion dynamics, traffic, markets and others. The same parameters and seed give the same result.

It runs locally over stdio and needs no API key. It reads and writes no files and makes no network requests.

## Install

With [uv](https://docs.astral.sh/uv/):

```json
{
  "mcpServers": {
    "abmseed": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/kent-tokyo/abmseed#subdirectory=mcp", "abmseed-mcp"]
    }
  }
}
```

With Claude Code:

```sh
claude mcp add abmseed -- uvx --from "git+https://github.com/kent-tokyo/abmseed#subdirectory=mcp" abmseed-mcp
```

## Tools

| Tool | What it does |
| --- | --- |
| `list_models` | The models, what each shows, and their default parameters |
| `run_model` | Run one model and return statistics, optionally at several points in time |
| `compare_schelling` | Compare two segregation thresholds on the same initial grids, with a 95% bootstrap interval |

Each call is limited in grid size, agents and steps so that it returns quickly. For larger experiments, use the [Python library](https://pypi.org/project/abmseed/) directly.

## Example

Ask your assistant: "Run the SIR epidemic model with infection 0.3 and then 0.15, and compare how it spreads."
