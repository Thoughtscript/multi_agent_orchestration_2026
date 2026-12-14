"""Specialist agents serving streamed events over WebSockets."""

import asyncio
import os

import aiohttp
from aiohttp import web

ROLE = web.AppKey("role", str)
SUPPORT_API_URL = web.AppKey("support_api_url", str)


async def health(request: web.Request) -> web.Response:
    return web.Response(text="ok")


async def websocket(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    role = request.app[ROLE]
    try:
        task = await ws.receive_json(timeout=10)
        if not isinstance(task, dict):
            raise ValueError("task must be a JSON object")
        order_id = task.get("order_id")
        if not isinstance(order_id, str) or not order_id.strip():
            raise ValueError("order_id must be a non-empty string")
        await ws.send_json({"type": "progress", "message": f"{role} agent accepted {order_id}"})
        await ws.send_json({"type": "progress", "message": f"{role} agent requesting support API"})

        timeout = aiohttp.ClientTimeout(total=30)
        endpoint = "/api/orders" if role == "order" else "/api/return-policy"
        params = {"order_id": order_id} if role == "order" else None
        async with aiohttp.ClientSession(timeout=timeout) as session:
            url = f'{request.app[SUPPORT_API_URL].rstrip("/")}{endpoint}'
            async with session.get(url, params=params) as response:
                response.raise_for_status()
                data = await response.json()
        if not isinstance(data, dict):
            raise ValueError("support API must return a JSON object")
        if role == "order":
            if data.get("order_id") != order_id or any(
                not isinstance(data.get(field), str) or not data[field]
                for field in ("item", "status", "delivery")
            ):
                raise ValueError("support API returned an invalid order")
            result = {"order": data}
        else:
            if not isinstance(data.get("return_policy"), str) or not data["return_policy"]:
                raise ValueError("support API returned an invalid return policy")
            result = {"policy": data["return_policy"]}

        await ws.send_json({"type": "result", "data": result})
    except (ValueError, TypeError, aiohttp.ClientError, asyncio.TimeoutError) as exc:
        await ws.send_json({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
    finally:
        await ws.close()
    return ws


def create_app(role: str, support_api_url: str = "http://api:8000") -> web.Application:
    if role not in ("order", "policy"):
        raise ValueError("AGENT_ROLE must be order or policy")
    app = web.Application()
    app[ROLE] = role
    app[SUPPORT_API_URL] = support_api_url
    app.add_routes([web.get("/health", health), web.get("/ws", websocket)])
    return app


if __name__ == "__main__":
    web.run_app(
        create_app(os.environ["AGENT_ROLE"], os.getenv("SUPPORT_API_URL", "http://api:8000")),
        host="0.0.0.0",
        port=8001,
    )
