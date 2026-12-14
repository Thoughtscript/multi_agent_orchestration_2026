import contextlib
import io
import unittest

from aiohttp import ClientSession, web
from aiohttp.test_utils import TestServer

from agents import server as agent
from api import server as api
from supervisor import main as supervisor


class WorkflowTests(unittest.IsolatedAsyncioTestCase):
    async def start_server(self, app):
        server = TestServer(app)
        await server.start_server()
        self.addAsyncCleanup(server.close)
        return server

    async def start_workflow(self):
        api_server = await self.start_server(api.create_app())
        api_url = str(api_server.make_url(""))
        order_agent = await self.start_server(agent.create_app("order", api_url))
        policy_agent = await self.start_server(agent.create_app("policy", api_url))
        graph = supervisor.build_graph(
            str(order_agent.make_url("/ws")),
            str(policy_agent.make_url("/ws")),
        )
        return api_server, graph

    async def test_graph_streams_progress_and_combines_results(self):
        _, graph = await self.start_workflow()
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            result = await graph.ainvoke({"order_id": "ORD-1002"})
        self.assertEqual(result["order"]["item"], "Coffee mug")
        self.assertEqual(result["order"]["status"], "Delivered")
        self.assertIn("30 days", result["policy"])
        self.assertIn("[stream] order agent requesting support API", log.getvalue())
        self.assertIn("[stream] policy agent requesting support API", log.getvalue())
        self.assertIn("routing to done", log.getvalue())

    async def test_missing_order_propagates_agent_error(self):
        _, graph = await self.start_workflow()
        with self.assertRaisesRegex(RuntimeError, "Agent failed:.*404"):
            await graph.ainvoke({"order_id": "ORD-9999"})

    async def test_api_contract_and_bad_input(self):
        api_server, _ = await self.start_workflow()
        async with ClientSession() as session:
            async with session.get(api_server.make_url("/api/orders"), params={"order_id": "ORD-1001"}) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual((await response.json())["status"], "Shipped")
            async with session.get(api_server.make_url("/api/orders")) as response:
                self.assertEqual(response.status, 400)
            async with session.get(api_server.make_url("/api/return-policy")) as response:
                self.assertIn("30 days", (await response.json())["return_policy"])

    async def test_disconnect_without_result_is_an_error(self):
        async def disconnect(request):
            ws = web.WebSocketResponse()
            await ws.prepare(request)
            await ws.close()
            return ws

        app = web.Application()
        app.router.add_get("/ws", disconnect)
        server = await self.start_server(app)
        with self.assertRaisesRegex(RuntimeError, "disconnected without a result"):
            await supervisor.call_agent(str(server.make_url("/ws")), {"order_id": "ORD-1001"})


if __name__ == "__main__":
    unittest.main()
