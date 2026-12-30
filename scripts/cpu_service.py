"""Hangry Labs v1.0 Windows deployment, German CPU profile only."""

from importlib import import_module

from kokorotts import runtime
from kokorotts.catalog import voice_language
from kokorotts.settings import RuntimeSettingsStore
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response

# v1.0 eagerly constructs a pipeline for every runtime language before
# preparing served voices. Scope only this initialization to configured packs.
languages = {voice_language(v) for v in RuntimeSettingsStore().served_voices()}
if languages != {"d"}:
    raise RuntimeError("The Windows CPU profile requires German-only packages")
runtime.LANGUAGE_CHOICES = {k: runtime.LANGUAGE_CHOICES[k] for k in languages}
api = import_module("kokorotts.api").api
api.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@api.middleware("http")
async def local_only(request, call_next):
    if request.headers.get("origin") or (
        request.method != "GET"
        and (request.method, request.url.path) != ("POST", "/tts/generate")
    ):
        return Response(status_code=403)
    return await call_next(request)
