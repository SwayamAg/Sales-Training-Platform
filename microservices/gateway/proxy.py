"""Streaming reverse proxy: everything not yet extracted from the monolith goes there unchanged."""
import httpx
from fastapi import HTTPException, Request
from starlette.background import BackgroundTask
from starlette.responses import StreamingResponse

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "host", "content-length"}
# never accepted from clients: only the gateway may present the internal service token
STRIPPED_REQUEST = HOP_BY_HOP | {"x-internal-token", "x-user-id", "x-user-role", "x-user-channel"}


async def forward(request: Request, client: httpx.AsyncClient, path: str = None,
                  identity_headers: dict = None) -> StreamingResponse:
    """Relay the request to an upstream service and stream its response back unchanged.

    When identity_headers is given, the user's token is replaced by the verified X-User-* headers.
    Answers 502 when the upstream cannot be reached.
    """
    headers = {k: v for k, v in request.headers.items() if k.lower() not in STRIPPED_REQUEST}
    if identity_headers:  # the service gets the verified identity instead of the user's token
        headers.pop("authorization", None)
        headers.update(identity_headers)
    if request.client:
        headers["x-forwarded-for"] = request.client.host
    url = path or request.url.path
    if request.url.query:
        url = f"{url}?{request.url.query}"
    upstream = client.build_request(request.method, url, headers=headers, content=request.stream())
    try:
        response = await client.send(upstream, stream=True)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Upstream service at {client.base_url} is unreachable: {exc}")
    # raw bytes are relayed untouched, so the upstream content-length (and encoding) stay valid
    out_headers = {k: v for k, v in response.headers.items() if k.lower() not in HOP_BY_HOP - {"content-length"}}
    return StreamingResponse(response.aiter_raw(), status_code=response.status_code, headers=out_headers,
                             background=BackgroundTask(response.aclose))
