# paper-to-code-mcp

Trace research papers to candidate repositories, public models, and datasets with explicit evidence labels.

## Status and limits

This release uses OpenAlex, GitHub REST API, Hugging Face Hub API. It is read-only with respect to upstream providers. This project is independent and makes no claim of provider endorsement. Retrieved text is untrusted source data; follow the original record and license.

No telemetry is sent by this software. Queries go to the selected providers and may be subject to their terms, quotas, and privacy policies. Retrieved content is untrusted data.

## Install and run

Python 3.12+ is required. From this checkout:

```sh
uv sync
uv run paper-to-code-mcp --help
uv run paper-to-code-mcp --transport stdio
uv run paper-to-code-mcp --transport streamable-http --host 127.0.0.1 --port 8000
```

The HTTP endpoint is `http://127.0.0.1:8000/mcp`. Keep it on loopback unless you configure TLS, authentication, origin checks, and request limits at a trusted reverse proxy. The HTTP server has no application authentication layer.

Published package commands are pending until a package release exists. Example MCP stdio config:

```json
{
  "mcpServers": {
    "paper-to-code-mcp": {
      "command": "uv",
      "args": ["run", "--directory", "/ABSOLUTE/PATH/TO/CHECKOUT", "paper-to-code-mcp", "--transport", "stdio"]
    }
  }
}
```

## Tools

| Tool | Purpose |
|---|---|
| `search_papers` | Provider-backed read-only query; see type hints and tool description for parameters. |
| `find_implementations` | Provider-backed read-only query; see type hints and tool description for parameters. |
| `find_models` | Provider-backed read-only query; see type hints and tool description for parameters. |
| `find_datasets` | Provider-backed read-only query; see type hints and tool description for parameters. |
| `get_reproduction_report` | Provider-backed read-only query; see type hints and tool description for parameters. |

All tools return a compact `schema_version: 1.0` envelope with source URLs and retrieval time. No tool writes to its source provider. Dates use ISO format and missing values remain missing.

## Docker

```sh
docker build -t paper-to-code-mcp .
docker run --rm -i paper-to-code-mcp
```

The container runs as an unprivileged user. For HTTP, bind to the container interface only behind your own authenticated TLS proxy.

## Data sources and terms

See [SOURCES.md](SOURCES.md). Source data remains under the rights and terms of its provider and original authors. Code is Apache-2.0; that license does not relicense upstream data.

## Security and privacy

See [SECURITY.md](SECURITY.md). Never pass private credentials into queries. Set optional secrets through environment variables or a secret manager. The app logs no queries, response bodies, or tokens by default.

## Evaluation

`evals/datasets/paper-to-code-mcp.jsonl` contains 30 scenario prompts with expected tool and provenance assertions. These are a prepared evaluation dataset, not an observed benchmark result. Offline fixture tests are deterministic; live tests are opt-in with `RUN_LIVE_TESTS=1`. No latency or accuracy claims are made without a recorded run.

## Contribution, license, and attribution

See [CONTRIBUTING.md](CONTRIBUTING.md), [CHANGELOG.md](CHANGELOG.md), and [NOTICE](NOTICE). By contributing you agree that your original contributions are offered under Apache-2.0. This project does not use provider logos and does not imply affiliation.
