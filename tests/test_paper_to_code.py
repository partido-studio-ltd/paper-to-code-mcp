import pytest
import respx
from httpx import Response
from paper_to_code_mcp.server import _paper_search, find_models, server


@pytest.mark.asyncio
async def test_invalid_query_rejected_without_network():
    with pytest.raises(ValueError):
        await find_models(" ", limit=10)


@pytest.mark.asyncio
async def test_openalex_search_returns_source_metadata():
    fixture = {
        "results": [
            {
                "id": "https://openalex.org/W1",
                "doi": "https://doi.org/10.1/test",
                "title": "Fixture Paper",
                "publication_year": 2025,
                "authorships": [],
                "abstract_inverted_index": {"Evidence": [0], "adapter": [1]},
                "ids": {},
                "primary_location": {"landing_page_url": "https://example.org/paper"},
            }
        ]
    }
    with respx.mock() as router:
        router.get("https://api.openalex.org/works").mock(return_value=Response(200, json=fixture))
        rows = await _paper_search("fixture", 2)
    assert rows[0]["abstract"] == "Evidence adapter"
    assert rows[0]["openalex_id"] == "https://openalex.org/W1"


@pytest.mark.asyncio
async def test_server_registers_tools():
    try:
        from mcp import Client
    except ImportError:
        names = {t.name for t in await server.list_tools()}
    else:
        async with Client(server) as client:
            names = {t.name for t in (await client.list_tools()).tools}
    assert {
        "search_papers",
        "find_implementations",
        "find_models",
        "find_datasets",
        "get_reproduction_report",
    } <= names
