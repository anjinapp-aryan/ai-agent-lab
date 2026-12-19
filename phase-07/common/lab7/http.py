"""Thin Starlette transport over AguiService (Starlette is already a Pydantic AI extra; no other web framework, no server dependency).

  POST /{fw}/agent                              RunAgentInput JSON -> text/event-stream of AG-UI events (official EventEncoder)
  GET  /{fw}/threads/{thread}/runs/{run}/events?after=N   re-read (and follow) a run's events; never executes anything
  POST /{fw}/threads/{thread}/runs/{run}/cancel
  GET  /{fw}/threads/{thread}/state              the public state only
Authentication is the `Authorization: Bearer` header resolved by the service's authenticator. Errors are small JSON documents with a fixed message.
"""
import hmac

from starlette.applications import Starlette
from starlette.responses import JSONResponse, StreamingResponse
from starlette.routing import Route

from .service import AguiHTTPError


class TokenAuthenticator:
    """token -> principal, constant-time compare. Configuration, not a user database; replace with real authN in an application."""

    def __init__(self, tokens: dict[str, str]):
        self.tokens = dict(tokens)

    def __call__(self, headers):
        h = headers.get("authorization", "")
        if not h.startswith("Bearer "):
            return None
        got = h[7:].encode()
        found = None
        for tok, who in self.tokens.items():           # no early exit: the loop time does not depend on which token matched
            if hmac.compare_digest(tok.encode(), got):
                found = who
        return found


def build_app(services: dict) -> Starlette:
    def svc(request):
        s = services.get(request.path_params["fw"])
        if s is None:
            raise AguiHTTPError(404, "not found")
        return s

    def sse(s, stream):
        async def gen():
            async for ev in stream:
                yield s.sse(ev)
        return StreamingResponse(gen(), media_type="text/event-stream", headers={"cache-control": "no-store", "x-accel-buffering": "no"})

    def guarded(fn):
        async def handler(request):
            try:
                return await fn(request)
            except AguiHTTPError as e:
                return JSONResponse({"error": e.message}, status_code=e.status)
        return handler

    @guarded
    async def agent(request):
        s = svc(request)
        return sse(s, await s.open(await request.body(), request.headers))

    @guarded
    async def events(request):
        s = svc(request)
        p = request.path_params
        try:
            after = int(request.query_params.get("after", "0"))
        except ValueError:
            raise AguiHTTPError(400, "invalid after") from None
        return sse(s, await s.replay(p["thread"], p["run"], after, request.headers))

    @guarded
    async def cancel(request):
        p = request.path_params
        return JSONResponse({"result": await svc(request).cancel(p["thread"], p["run"], request.headers)})

    @guarded
    async def state(request):
        return JSONResponse(svc(request).public_state(request.path_params["thread"], request.headers))

    return Starlette(routes=[
        Route("/{fw}/agent", agent, methods=["POST"]),
        Route("/{fw}/threads/{thread}/runs/{run}/events", events, methods=["GET"]),
        Route("/{fw}/threads/{thread}/runs/{run}/cancel", cancel, methods=["POST"]),
        Route("/{fw}/threads/{thread}/state", state, methods=["GET"])])
