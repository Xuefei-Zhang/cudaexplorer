"""Use the upstream IDE's sibling /ide/ and /isa/ mounts behind Tailscale Serve."""

import aiohttp
from aiohttp import web
from yarl import URL

PORTS = {"ide": 8764, "isa": 8765}
PASSTHROUGH = {
    "accept",
    "content-type",
    "range",
    "if-range",
    "x-requested-with",
    "sec-fetch-mode",
    "sec-fetch-dest",
    "sec-fetch-site",
    "user-agent",
}
REPLY = {
    "content-type",
    "content-disposition",
    "content-security-policy",
    "accept-ranges",
    "content-range",
    "content-encoding",
    "content-language",
    "cross-origin-opener-policy",
    "cross-origin-embedder-policy",
    "cross-origin-resource-policy",
    "permissions-policy",
}


async def forward(req):
    group = req.match_info["app"]
    tail = req.match_info["tail"]
    parts = tail.split("/")
    if (
        any(part.lower() in (".", "..", "mcp", "sse") for part in parts)
        or "\\" in tail
        or "%" in tail
        or tail.startswith("/")
        or any(ord(c) < 32 for c in tail)
    ):
        raise web.HTTPNotFound()
    if req.method not in ("HEAD", "GET", "POST", "PUT", "DELETE", "PATCH"):
        raise web.HTTPMethodNotAllowed(
            req.method, ["HEAD", "GET", "POST", "PUT", "DELETE", "PATCH"]
        )
    origin = f"http://127.0.0.1:{PORTS[group]}"
    target = URL(origin).with_path("/" + tail).with_query(req.query)
    headers = {k: v for k, v in req.headers.items() if k.lower() in PASSTHROUGH}
    if "Origin" in req.headers:
        headers["Origin"] = origin
    try:
        async with req.app[SESSION].request(
            req.method,
            target,
            data=await req.read() if req.can_read_body else None,
            headers=headers,
            allow_redirects=False,
        ) as res:
            out = {k: v for k, v in res.headers.items() if k.lower() in REPLY}
            if res.status in (301, 302, 303, 307, 308):
                location = res.headers.get("Location", "")
                if location.startswith("/") and not location.startswith("//"):
                    out["Location"] = "/" + group + location
                else:
                    raise web.HTTPBadGateway(text="Unexpected backend redirect")
            return web.Response(status=res.status, headers=out, body=await res.read())
    except (aiohttp.ClientError, TimeoutError):
        raise web.HTTPBadGateway(text="原版 Studio 尚未就绪，请稍后刷新。")


SESSION = web.AppKey("upstream", aiohttp.ClientSession)


async def connections(app):
    async with aiohttp.ClientSession(
        auto_decompress=False,
        trust_env=False,
        cookie_jar=aiohttp.DummyCookieJar(),
        timeout=aiohttp.ClientTimeout(total=600),
    ) as client:
        app[SESSION] = client
        yield


def studio(gate):
    app = web.Application(middlewares=[gate], client_max_size=16 * 1024 * 1024)

    async def home(req):
        raise web.HTTPFound("/ide/")

    app.router.add_get("/", home)
    app.router.add_route("*", "/{app:ide|isa}/{tail:.*}", forward)
    app.cleanup_ctx.append(connections)
    return app
