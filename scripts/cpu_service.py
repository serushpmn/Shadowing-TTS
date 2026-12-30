"""Hangry Labs v1.0 Windows deployment, German CPU profile only."""

import asyncio
import os
from importlib import import_module

import torch

torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "2")))
torch.set_num_interop_threads(1)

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
inference = asyncio.Lock()


@api.middleware("http")
async def local_only(request, call_next):
    if request.headers.get("origin") or (
        request.method != "GET"
        and (request.method, request.url.path) != ("POST", "/tts/generate")
    ):
        return Response(status_code=403)
    if request.method == "POST":
        if inference.locked():
            return Response(status_code=503)
        async with inference:
            return await call_next(request)
    return await call_next(request)
