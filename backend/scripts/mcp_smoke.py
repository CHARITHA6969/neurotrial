"""End-to-end check: start the MCP server over stdio and call it as a client would.

    cd backend
    python scripts/mcp_smoke.py              # hybrid retrieval (downloads the embedding model once)
    NEUROTRIAL_RETRIEVER=bm25 python scripts/mcp_smoke.py

Exits non-zero if the server does not list both tools or cannot find the expected source.
"""

import asyncio
import json
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BACKEND = Path(__file__).resolve().parents[1]
QUESTION = "How often did patients on velorastat get brain swelling on scans?"


async def main() -> int:
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server", "--demo-corpus"],
        cwd=str(BACKEND),
        env={**os.environ, "PYTHONPATH": str(BACKEND)},
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = sorted(tool.name for tool in (await session.list_tools()).tools)
            print("tools:", tools)
            if tools != ["list_sources", "search_sources"]:
                return 1

            listing = json.loads((await session.call_tool("list_sources", {})).content[0].text)
            print(f"sources: {listing['document_count']} documents")
            if listing["document_count"] < 1:
                return 1

            result = await session.call_tool("search_sources", {"question": QUESTION, "limit": 3})
            payload = json.loads(result.content[0].text)
            print("question:", QUESTION)
            for item in payload["results"]:
                print(f"  [{item['citation_id']}] {item['filename']} chunk {item['chunk_id']} "
                      f"score={item['score']}: {item['excerpt'][:90]!r}")
            files = [item["filename"] for item in payload["results"]]
            return 0 if any("velorastat" in name for name in files) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
