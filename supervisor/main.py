"""A deterministic LangGraph supervisor coordinating two remote agents."""

import asyncio
import os
from typing import Literal, TypedDict

import aiohttp
from langgraph.graph import END, START, StateGraph


class Order(TypedDict):
    order_id: str
    item: str
    status: str
    delivery: str


class State(TypedDict, total=False):
    order_id: str
    order: Order
    policy: str
    next_agent: Literal["order", "policy", "done"]

# Connect with bidirectional streaming Sockets
## This is a recommended practice for handling asynch and long-running tasks
## Pub-Sub message emitting allows agents to send progress updates and results asynchronously
async def call_agent(url: str, task: dict) -> dict:
    timeout = aiohttp.ClientTimeout(total=40)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with asyncio.timeout(40), session.ws_connect(url) as ws:
            await ws.send_json(task)
            async for message in ws:
                if message.type != aiohttp.WSMsgType.TEXT:
                    raise RuntimeError(f"Unexpected WebSocket message: {message.type}")
                event = message.json()
                if event.get("type") == "progress":
                    print(f"  [stream] {event['message']}", flush=True)
                elif event.get("type") == "error":
                    raise RuntimeError(f"Agent failed: {event['message']}")
                elif event.get("type") == "result":
                    data = event.get("data")
                    if not isinstance(data, dict):
                        raise RuntimeError("Agent returned an invalid result")
                    return data
                else:
                    raise RuntimeError(f"Unknown agent event: {event}")
    raise RuntimeError("Agent disconnected without a result")


def build_graph(order_url: str, policy_url: str):
    def supervise(state: State) -> State:
        if "order" not in state:
            next_agent = "order"
        elif "policy" not in state:
            next_agent = "policy"
        else:
            next_agent = "done"
        print(f"[supervisor] routing to {next_agent}", flush=True)
        return {"next_agent": next_agent}

    async def get_order(state: State) -> State:
        result = await call_agent(order_url, {"order_id": state["order_id"]})
        order = result.get("order")
        if not isinstance(order, dict) or order.get("order_id") != state["order_id"] or any(
            not isinstance(order.get(field), str) or not order[field]
            for field in ("item", "status", "delivery")
        ):
            raise RuntimeError("Order agent returned an invalid order")
        return {"order": order}

    async def get_policy(state: State) -> State:
        result = await call_agent(policy_url, {"order_id": state["order_id"]})
        if not isinstance(result.get("policy"), str) or not result["policy"]:
            raise RuntimeError("Policy agent did not return a policy string")
        return {"policy": result["policy"]}

    # Construct LangGraph StateGraph
    graph = StateGraph(State)
    graph.add_node("supervisor", supervise)
    graph.add_node("order", get_order)
    graph.add_node("policy", get_policy)
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor", lambda state: state["next_agent"],
        {"order": "order", "policy": "policy", "done": END},
    )
    graph.add_edge("order", "supervisor")
    graph.add_edge("policy", "supervisor")
    return graph.compile()


async def main() -> None:
    order_id = os.getenv("ORDER_ID", "ORD-1001").strip()
    if not order_id:
        raise ValueError("ORDER_ID must not be empty")
    graph = build_graph(
        os.getenv("ORDER_AGENT_URL", "http://localhost:8001/ws"),
        os.getenv("POLICY_AGENT_URL", "http://localhost:8002/ws"),
    )
    result = await graph.ainvoke({"order_id": order_id})
    order = result["order"]
    print(
        f"\nOrder {order['order_id']}: {order['item']}\n"
        f"Status: {order['status']} ({order['delivery']})\n"
        f"Return policy: {result['policy']}",
        flush=True,
    )


if __name__ == "__main__":
    asyncio.run(main())
