"""P6-002: local, single-process HTTP adapter. No private data or model fitting.
The lock serializes all engine operations. TTL is lazy; no production auth/TLS.
"""
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from time import monotonic
import logging
import re
import fastapi, pydantic, uvicorn

from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, ValidationError, StrictInt, StrictStr
from starlette.concurrency import run_in_threadpool
import live_semantic as live

VERSION = 'sf-p6-002-api-v1'
MAIN = ('constraint_vector', 'active_gate', 'uniform_p0.5', 0)
JSON_LIMIT = 8192
LOG = logging.getLogger(__name__)

class CreateRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    action: dict
    rep: StrictStr = MAIN[0]
    policy: StrictStr = MAIN[1]
    prior: StrictStr = MAIN[2]
    cost_id: StrictInt = MAIN[3]

class Registry:
    def __init__(self, engine, capacity=64, ttl=300, clock=monotonic):
        if capacity < 1 or ttl <= 0:
            raise ValueError('invalid registry limits')
        self.engine = engine
        self.capacity, self.ttl, self.clock = capacity, ttl, clock
        self.entries = {}
        self.lock = RLock()

    def _purge(self):
        now = self.clock()
        for sid, (s, touched) in list(self.entries.items()):
            if now - touched >= self.ttl:
                s.cancel()
                del self.entries[sid]

    def _get(self, sid):
        self._purge()
        if not re.fullmatch(r'[0-9a-f]{32}', sid) or sid not in self.entries:
            raise HTTPException(404, 'session not found or expired')
        return self.entries[sid][0]

    def create(self, req):
        with self.lock:
            self._purge()
            if len(self.entries) >= self.capacity:
                raise HTTPException(503, 'session capacity reached')
            try:
                s = self.engine.start(req.action, req.rep, req.policy, req.prior, req.cost_id)
            except (ValueError, TypeError, KeyError) as exc:
                raise HTTPException(422, 'unsupported action or configuration') from exc
            self.entries[s.id] = (s, self.clock())
            return asdict(s.status())

    def status(self, sid):
        with self.lock:
            s = self._get(sid)
            self.entries[sid] = (s, self.clock())
            return asdict(s.status())

    def submit(self, sid, frame, data):
        with self.lock:
            s = self._get(sid)
            st = s.status()
            if st.state != 'waiting' or st.next_frame != frame:
                raise HTTPException(409, 'unexpected frame or terminal session')
            try:
                st = s.submit(frame, data)
            except ValueError as exc:
                # Invalid PNG is recoverable; internal policy failure is not.
                if s.status().state == 'waiting':
                    raise HTTPException(422, 'invalid PNG observation') from exc
                LOG.exception('terminal inference error')
                raise HTTPException(500, 'inference failed; inspect session state') from exc
            except Exception as exc:
                LOG.exception('terminal inference error')
                raise HTTPException(500, 'inference failed; inspect session state') from exc
            finally:
                self.entries[sid] = (s, self.clock())
            return asdict(st)

    def delete(self, sid):
        with self.lock:
            s = self._get(sid)
            st = s.cancel()
            del self.entries[sid]
            return asdict(st)

    def health(self):
        with self.lock:
            self._purge()
            return dict(status='ok', protocol=VERSION, freeze_sha256=live.FREEZE_SHA,
                        sessions=len(self.entries), capacity=self.capacity, ttl_seconds=self.ttl,
                        runtime={"fastapi":fastapi.__version__,"pydantic":pydantic.__version__,"uvicorn":uvicorn.__version__},
                        source_sha256={Path(x).name:live.f.p.sha(Path(x)) for x in (__file__,live.__file__)})

    def close(self):
        with self.lock:
            for s, _ in self.entries.values():
                s.cancel()
            self.entries.clear()

async def bounded_body(request, limit, media):
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != media:
        raise HTTPException(415, 'unsupported content type')
    if request.headers.get('content-encoding', 'identity').lower() != 'identity':
        raise HTTPException(415, 'content encoding not supported')
    length = request.headers.get('content-length')
    if length is not None:
        try:
            n = int(length)
        except ValueError as exc:
            raise HTTPException(400, 'invalid content length') from exc
        if n < 0:
            raise HTTPException(400, 'invalid content length')
        if n > limit:
            raise HTTPException(413, 'body too large')
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > limit:
            raise HTTPException(413, 'body too large')
        data.extend(chunk)
    return bytes(data)

def create_app(engine=None, *, capacity=64, ttl=300, clock=monotonic):
    @asynccontextmanager
    async def lifespan(app):
        e = engine if engine is not None else live.load_frozen(Path.cwd())
        app.state.registry = Registry(e, capacity, ttl, clock)
        try:
            yield
        finally:
            app.state.registry.close()
    app = FastAPI(title='Shadowfall Visual Verification', version=VERSION, lifespan=lifespan)

    @app.get('/health')
    async def health(request: Request):
        return await run_in_threadpool(request.app.state.registry.health)

    @app.post('/v1/sessions', status_code=201)
    async def create(request: Request):
        data = await bounded_body(request, JSON_LIMIT, 'application/json')
        try:
            req = CreateRequest.model_validate_json(data)
        except (ValidationError, ValueError) as exc:
            raise HTTPException(422, 'invalid session request') from exc
        return await run_in_threadpool(request.app.state.registry.create, req)

    @app.get('/v1/sessions/{sid}')
    async def status(sid: str, request: Request):
        return await run_in_threadpool(request.app.state.registry.status, sid)

    @app.put('/v1/sessions/{sid}/frames/{frame}')
    async def submit(sid: str, frame: str, request: Request):
        if frame not in live.FRAME_NAMES.values():
            raise HTTPException(422, 'unsupported frame name')
        data = await bounded_body(request, live.FRAME_LIMIT, 'image/png')
        return await run_in_threadpool(request.app.state.registry.submit, sid, frame, data)

    @app.delete('/v1/sessions/{sid}')
    async def delete(sid: str, request: Request):
        return await run_in_threadpool(request.app.state.registry.delete, sid)

    return app

app = create_app()
