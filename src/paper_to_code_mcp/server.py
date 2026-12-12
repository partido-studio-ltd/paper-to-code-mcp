"""Paper and public artifact discovery using OpenAlex, GitHub, and Hugging Face."""

from __future__ import annotations

import argparse
import base64
import os
import re
from typing import Any

from mcp_research_core import MCPServer, envelope, request_json, run_server, source

server = MCPServer(
    "paper-to-code-mcp",
    version="0.1.0",
    instructions="Discover public research artifacts. Search matches are candidates unless primary evidence proves a link.",
)
OPENALEX = "https://api.openalex.org/works"
GITHUB = "https://api.github.com/search/repositories"
HF = "https://huggingface.co/api"


def _valid(query: str, limit: int) -> None:
    if not query.strip() or len(query) > 500 or not 1 <= limit <= 50:
        raise ValueError("query must be 1-500 characters and limit 1-50")


async def _paper_search(
    query: str, limit: int = 10, year_from: int | None = None
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "search": query,
        "per-page": limit,
        "select": "id,doi,title,publication_year,authorships,abstract_inverted_index,ids,primary_location,biblio",
    }
    if year_from:
        if year_from < 1900 or year_from > 2100:
            raise ValueError("year_from out of range")
        params["filter"] = f"from_publication_date:{year_from}-01-01"
    payload = await request_json(OPENALEX, params=params)
    rows = []
    for w in payload.get("results", []):
        inv = w.get("abstract_inverted_index") or {}
        words = sorted(((pos, word) for word, poss in inv.items() for pos in poss))
        abstract = " ".join(word for _, word in words)
        ids = w.get("ids") or {}
        rows.append(
            {
                "title": w.get("title"),
                "doi": w.get("doi"),
                "openalex_id": w.get("id"),
                "arxiv_id": (ids.get("arxiv") or "").rsplit("/", 1)[-1] or None,
                "year": w.get("publication_year"),
                "authors": [
                    a.get("author", {}).get("display_name") for a in w.get("authorships", [])
                ],
                "abstract": abstract[:1500],
                "url": (w.get("primary_location") or {}).get("landing_page_url"),
                "source_ids": ["openalex:works"],
            }
        )
    return rows


async def _github(query: str, limit: int, token: str | None = None) -> dict[str, Any]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = token or os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return await request_json(
        GITHUB,
        params={"q": query, "per_page": min(limit, 50), "sort": "stars", "order": "desc"},
        headers=headers,
    )


async def _hf(kind: str, query: str, limit: int) -> list[dict[str, Any]]:
    if kind not in {"models", "datasets"}:
        raise ValueError("unsupported Hugging Face resource")
    return await request_json(
        f"{HF}/{kind}",
        params={"search": query, "limit": limit, "sort": "downloads", "direction": -1},
        headers={"User-Agent": "Partido-Paper-to-Code-MCP/0.1.0"},
    )


@server.tool()
async def search_papers(
    query: str, limit: int = 10, year_from: int | None = None
) -> dict[str, Any]:
    """Search OpenAlex public works metadata; provides normalized paper IDs and an abstract excerpt."""
    _valid(query, limit)
    rows = await _paper_search(query, limit, year_from)
    return envelope(
        rows,
        [
            source(
                "openalex",
                OPENALEX,
                license_note="OpenAlex metadata; verify source work terms before redistribution.",
            )
        ],
    )


@server.tool()
async def find_implementations(paper_id_or_title: str, limit: int = 10) -> dict[str, Any]:
    """Find candidate GitHub repositories for a paper. A search result is not author-linked unless explicit paper evidence is returned."""
    _valid(paper_id_or_title, limit)
    papers = []
    if len(paper_id_or_title) < 180:
        try:
            papers = await _paper_search(paper_id_or_title, 3)
        except Exception:
            papers = []
    title = next((p["title"] for p in papers if p.get("title")), paper_id_or_title)
    query = f'"{title[:180]}"'
    payload = await _github(query, limit)
    evidence = []
    for repo in payload.get("items", [])[:limit]:
        readme_url = f"https://api.github.com/repos/{repo['full_name']}/readme"
        try:
            readme = await request_json(
                readme_url, headers={"X-GitHub-Api-Version": "2022-11-28"}, max_bytes=300_000
            )
            text = base64.b64decode(readme.get("content", "")).decode("utf-8", errors="replace")
            match = bool(re.search(re.escape(title[:80]), text, re.I))
        except Exception:
            text, match = "", False
        evidence.append(
            {
                "full_name": repo["full_name"],
                "url": repo["html_url"],
                "stars": repo["stargazers_count"],
                "license_spdx": (repo.get("license") or {}).get("spdx_id"),
                "last_push": repo.get("pushed_at"),
                "archived": repo.get("archived", False),
                "evidence": "README title mention" if match else "GitHub title search candidate",
                "confidence": "medium" if match else "low",
                "official_status": "candidate",
                "source_ids": [f"github:{repo['full_name']}"],
            }
        )
    evidence.sort(key=lambda row: (row["confidence"] != "medium", -row["stars"]))
    return envelope(
        evidence,
        [source("github", GITHUB), source("openalex", OPENALEX)],
        [
            "The adapter does not infer authorship from names or popularity; all discovered repositories are candidates."
        ],
    )


@server.tool()
async def find_models(paper_id_or_title: str, limit: int = 10) -> dict[str, Any]:
    """Search public Hugging Face model metadata; relationships to the named paper are candidates pending source verification."""
    _valid(paper_id_or_title, limit)
    rows = await _hf("models", paper_id_or_title, limit)
    data = [
        {
            "id": x.get("modelId"),
            "downloads": x.get("downloads"),
            "license": (x.get("cardData") or {}).get("license"),
            "tags": x.get("tags", [])[:30],
            "gated": x.get("gated", False),
            "relationship": "search_candidate",
            "url": f"https://huggingface.co/{x.get('modelId')}",
        }
        for x in rows
    ]
    return envelope(data, [source("huggingface", f"{HF}/models")])


@server.tool()
async def find_datasets(paper_id_or_title: str, limit: int = 10) -> dict[str, Any]:
    """Search public Hugging Face dataset metadata; exact links and search candidates are kept distinct."""
    _valid(paper_id_or_title, limit)
    rows = await _hf("datasets", paper_id_or_title, limit)
    data = [
        {
            "id": x.get("id"),
            "downloads": x.get("downloads"),
            "license": (x.get("cardData") or {}).get("license"),
            "tags": x.get("tags", [])[:30],
            "gated": x.get("gated", False),
            "relationship": "search_candidate",
            "url": f"https://huggingface.co/datasets/{x.get('id')}",
        }
        for x in rows
    ]
    return envelope(data, [source("huggingface", f"{HF}/datasets")])


@server.tool()
async def get_reproduction_report(paper_id_or_title: str, limit: int = 5) -> dict[str, Any]:
    """Assemble public repo/model/dataset evidence and unknowns; never executes code or claims reproducibility."""
    _valid(paper_id_or_title, limit)
    results: dict[str, Any] = {}
    warnings = ["No repository is executed; this report does not establish reproducibility."]
    for name, call in (
        ("repositories", find_implementations),
        ("models", find_models),
        ("datasets", find_datasets),
    ):
        try:
            results[name] = (await call(paper_id_or_title, limit)).get("data", [])
        except Exception as exc:
            results[name] = []
            warnings.append(f"{name} provider unavailable: {type(exc).__name__}")
    gaps = []
    if not results["repositories"]:
        gaps.append("No candidate repositories returned")
    if not results["models"]:
        gaps.append("No candidate model cards returned")
    if not results["datasets"]:
        gaps.append("No candidate dataset cards returned")
    for items in results.values():
        if any(not x.get("license") and not x.get("license_spdx") for x in items):
            gaps.append("At least one candidate has missing license metadata")
    return envelope(
        {
            "paper": paper_id_or_title,
            **results,
            "gaps": sorted(set(gaps)),
            "reproducibility_status": "not_assessed",
        },
        [source("github", GITHUB), source("huggingface", HF)],
        warnings,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Paper-to-Code MCP")
    parser.add_argument("--version", action="version", version="0.1.0")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--log-level", default="INFO")
    args = parser.parse_args()
    run_server(
        server, transport=args.transport, host=args.host, port=args.port, log_level=args.log_level
    )


if __name__ == "__main__":
    main()
