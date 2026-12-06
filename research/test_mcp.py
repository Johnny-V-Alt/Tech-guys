"""Black-box MCP SDK protocol tests; no HTTP or hand-written JSON-RPC shim."""
import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


class MCPProtocolTest(unittest.TestCase):
    def test_stdio_discovery_and_input_error(self):
        async def scenario():
            with tempfile.TemporaryDirectory() as d:
                snapshot = Path(d) / 'snapshot.json'
                snapshot.write_text(json.dumps({'schema': 1, 'articles': [], 'events': []}), encoding='utf-8')
                params = StdioServerParameters(command=sys.executable, args=['-m', 'research.cli', 'mcp', '--state', d, '--snapshot', str(snapshot)], cwd=str(Path(__file__).resolve().parents[1]))
                with open(os.devnull, 'w') as errors:
                    async with stdio_client(params, errlog=errors) as (read, write):
                        async with ClientSession(read, write) as session:
                            initialized = await session.initialize()
                            self.assertTrue(initialized.server_info.name)
                            listed = await session.list_tools()
                            self.assertEqual({x.name for x in listed.tools}, {'search_articles', 'read_article', 'get_event_history', 'generate_report'})
                            self.assertTrue(all(x.input_schema.get('type') == 'object' for x in listed.tools))
                            result = await session.call_tool('search_articles', {'query': '', 'limit': 99})
                            self.assertTrue(result.is_error)
        asyncio.run(scenario())


if __name__ == '__main__':
    unittest.main()
