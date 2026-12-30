import asyncio
import unittest

from mcp import Client

import abmseed_mcp


def call(name, arguments):
    async def run():
        async with Client(abmseed_mcp.server) as client:
            return await client.call_tool(name, arguments)
    return asyncio.run(run())


class ServerTest(unittest.TestCase):
    def test_every_model_runs_with_its_defaults(self):
        for name in abmseed_mcp.MODELS:
            with self.subTest(name):
                result = abmseed_mcp.run_model(name, steps=4, samples=2)
                self.assertEqual(len(result["observations"]), 2)

    def test_tools_over_the_protocol(self):
        result = call("run_model", {"model": "Schelling", "steps": 10, "parameters": {"width": 16, "height": 16}})
        self.assertFalse(result.is_error, result.content)
        again = call("run_model", {"model": "Schelling", "steps": 10, "parameters": {"width": 16, "height": 16}})
        self.assertEqual(result.structured_content, again.structured_content)
        result = call("compare_schelling", {"thresholds": [30, 40], "seeds": 3, "width": 16, "height": 16})
        self.assertFalse(result.is_error, result.content)

    def test_limits_and_bad_input(self):
        for arguments in ({"model": "Nope"}, {"model": "Schelling", "parameters": {"width": 100000}},
                          {"model": "Schelling", "parameters": {"width": 16.5}},
                          {"model": "Schelling", "steps": 10**9}):
            with self.subTest(arguments):
                self.assertTrue(call("run_model", arguments).is_error)


if __name__ == "__main__":
    unittest.main()
