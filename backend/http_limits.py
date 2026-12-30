"""Bound actual bytes before JSON decoding, including chunked request bodies."""

from uuid import uuid4

from starlette.responses import JSONResponse


class BodyLimit:
    def __init__(self, app, limit=1048576):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD"):
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            block = message.get("body", b"")
            if len(body) + len(block) > self.limit:
                return await JSONResponse(
                    {
                        "error": {
                            "code": "SIZE",
                            "message": "Request is too large.",
                            "retryable": False,
                            "requestId": str(uuid4()),
                        }
                    },
                    status_code=413,
                )(scope, receive, send)
            body.extend(block)
            if not message.get("more_body", False):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)
