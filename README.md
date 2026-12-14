# Multi-agent customer support example

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB)](https://www.python.org/)
[![LangGraph 1.x](https://img.shields.io/badge/LangGraph-1.x-1C3C3C)](https://docs.langchain.com/oss/python/langgraph/overview)

> A.I. assisted development in prep for various interviews, courses, exams.

An offline-first Python example using a LangGraph supervisor, two specialist agents, and a REST API with fictional customer-support data. The supervisor communicates with agents over WebSockets; the agents retrieve information from the API.

```text
                         WebSocket                 REST
                    ┌─────────────┐         ┌─────────────────┐
                    │ Order agent │────────>│                 │
                    └──────▲──────┘         │  Support API    │
                           │                │  (dummy data)   │
Request ──> LangGraph supervisor            │                 │
                           │                │                 │
                    ┌──────▼──────┐         │                 │
                    │ Policy agent│────────>│                 │
                    └─────────────┘         └─────────────────┘
                         WebSocket
```

The supervisor asks the order agent for status, then the policy agent for the return policy, and combines their results. Each streams progress events followed by a result or error. 

> **Importantly**: these are deterministic Python agents, **not LLMs**; WebSocket events are streamed, but API responses are received as a whole.

## Run

From the repository root:

```bash
docker compose up --build --abort-on-container-exit --exit-code-from supervisor
```

The command stops the services after the supervisor finishes and returns its exit code. The default order is `ORD-1001`. Try another order or exercise the failure path:

```bash
ORDER_ID=ORD-1002 docker compose up --build --abort-on-container-exit --exit-code-from supervisor
ORDER_ID=ORD-9999 docker compose up --build --abort-on-container-exit --exit-code-from supervisor
```

The latter fails because the order is unknown. The API implements `GET /api/orders?order_id=ORD-1001` and `GET /api/return-policy`. It uses local fixtures only; no API key or published port is required.

## Layout

- [`docker-compose.yml`](docker-compose.yml): service definitions.
- [`supervisor/`](supervisor/): LangGraph routing and final response.
- [`agents/`](agents/): WebSocket server used by the order and policy services.
- [`api/`](api/): REST service and fictional data.
- [`tests/`](tests/): workflow and failure-path tests.

## Run tests locally

With Python 3.12:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

Tests use temporary local HTTP and WebSocket servers; Docker is not required.
