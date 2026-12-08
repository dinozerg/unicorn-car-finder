"""Databricks-hosted API and UI. All model and memory operations stay in the app."""
import os, secrets, time, uuid, threading, logging
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from presenter import buyer_write, router as presenter_router
from itsdangerous import URLSafeTimedSerializer, BadSignature

COOKIE = 'unicorn_session'
COOKIE_AGE = 86400
serializer = URLSafeTimedSerializer(os.getenv('UNICORN_SESSION_SECRET') or secrets.token_urlsafe(48), salt='unicorn-v1')
secure_cookie = os.getenv('UNICORN_COOKIE_SECURE','true').lower()=='true'
lock = threading.Lock()
slots = threading.BoundedSemaphore(int(os.getenv('UNICORN_MAX_CONCURRENT','8')))
# Bounded demo quotas; replace with distributed counters for multiple replicas.
counts = {}; busy=set(); total=0
MAX_PER_USER=int(os.getenv('UNICORN_MAX_TURNS','15'))
MAX_TOTAL=int(os.getenv('UNICORN_MAX_TOTAL_TURNS','400'))
logger=logging.getLogger('unicorn')

@asynccontextmanager
async def lifespan(app):
    # Start once as the Databricks App's dedicated service principal.
    from agent import Agent
    app.state.agent=Agent()
    await app.state.agent.start()
    try:
        yield
    finally:
        await app.state.agent.close()

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.include_router(presenter_router)

@app.middleware('http')
async def protect(request, call_next):
    if request.method=='POST':
        try:
            if int(request.headers.get('content-length','0'))>8192:
                return JSONResponse({'detail':'Request too large'},status_code=413)
        except ValueError:
            return JSONResponse({'detail':'Invalid request'},status_code=400)
        if not request.headers.get('content-type','').startswith('application/json'):
            return JSONResponse({'detail':'JSON required'},status_code=415)
    response=await call_next(request)
    response.headers['Cache-Control']='no-store'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    return response

def get_session(request):
    try:
        payload=serializer.loads(request.cookies.get(COOKIE,''),max_age=COOKIE_AGE)
        # Ensure identifiers are server-minted UUIDs in the signed cookie.
        return str(uuid.UUID(payload['u'])),str(uuid.UUID(payload['t'])),False
    except (BadSignature,ValueError,KeyError,TypeError):
        return str(uuid.uuid4()),str(uuid.uuid4()),True

def set_session(response,user,thread):
    response.set_cookie(COOKIE,serializer.dumps({'u':user,'t':thread}),max_age=COOKIE_AGE,
                        httponly=True,secure=secure_cookie,samesite='strict',path='/')

class ChatRequest(BaseModel):
    message: str = Field(min_length=1,max_length=1200)

@app.get('/')
def home():
    return FileResponse(Path(__file__).with_name('chat.html'))

@app.get('/api/health')
def health(request:Request):
    return {'status':'ready','backend':'Databricks LangGraph + Lakebase'}

@app.get('/api/start')
def start_session(request: Request, response: Response):
    user, thread, new = get_session(request)
    if new:
        set_session(response, user, thread)
    return {"ready": True}


@app.get('/api/session')
async def session(request:Request,response:Response):
    user,thread,new=get_session(request)
    if new: set_session(response,user,thread)
    return await request.app.state.agent.snapshot(user)

class JoinRequest(BaseModel):
    name: str = Field(max_length=60)


def valid_name(name):
    if not name or not name[0].isalpha() or not all(c.isalpha() or c in " ’'-" for c in name):
        raise HTTPException(422, "Use a first name or nickname.")


@app.post('/api/join')
async def join_buyer(body: JoinRequest, request: Request, response: Response):
    name = body.name.strip()
    valid_name(name)
    user, thread, new = get_session(request)
    store = request.app.state.agent.store
    namespace = ("classroom", user)
    with buyer_write(user):
        current = None if new else await store.aget(namespace, "sharing")
        if not current or current.value.get("name") != name:
            await store.aput(namespace, "sharing", {"name":name, "share_profile":False}, index=False)
        if new:
            set_session(response, user, thread)
    return {"name":name}


class Sharing(BaseModel):
    name: str = Field(default="", max_length=60)
    share_profile: bool = False


def sharing_context(request):
    user, _, new = get_session(request)
    if new:
        raise HTTPException(409, "Initialize your session first.")
    return request.app.state.agent.store, ("classroom", user)


@app.get('/api/sharing')
async def get_sharing(request: Request):
    store, namespace = sharing_context(request)
    item = await store.aget(namespace, "sharing")
    return item.value if item else Sharing().model_dump()


@app.post('/api/sharing')
async def set_sharing(body: Sharing, request: Request):
    store, namespace = sharing_context(request)
    name = body.name.strip()
    with buyer_write(namespace[1]):
        if not name:
            await store.adelete(namespace, "sharing")
            return Sharing().model_dump()
        valid_name(name)
        settings = {"name": name, "share_profile": body.share_profile}
        await store.aput(namespace, "sharing", settings, index=False)
        return settings


@app.post('/api/new-thread')
def new_thread(request:Request,response:Response):
    user,thread,new=get_session(request)
    set_session(response,user,str(uuid.uuid4()))
    return {'message':'New conversation; long-term buyer memory retained.'}

@app.post('/api/new-buyer')
def new_buyer(request:Request,response:Response):
    # New identity for a stateless comparison. This does not delete old records.
    set_session(response,str(uuid.uuid4()),str(uuid.uuid4()))
    return {'message':'New buyer; previous context is not used.'}

@app.post('/api/chat')
async def chat(body:ChatRequest,request:Request,response:Response):
    global total
    user,thread,new=get_session(request)
    if new: raise HTTPException(409,'Initialize the browser session first.')
    message=body.message.strip()
    if not message: raise HTTPException(422,'Enter a message.')
    if not slots.acquire(blocking=False):
        raise HTTPException(429,'Classroom is busy. Try again in a few seconds.')
    admitted=False
    try:
        with lock:
            if user in busy: raise HTTPException(429,'Your previous turn is still running.')
            if total>=MAX_TOTAL or counts.get(user,0)>=MAX_PER_USER:
                raise HTTPException(429,'Classroom demonstration turn limit reached.')
            total+=1; counts[user]=counts.get(user,0)+1; busy.add(user); admitted=True
        start=time.monotonic()
        with buyer_write(user):
            answer=await request.app.state.agent.run_agent(message,thread,user)
            return {'answer':answer, 'context':await request.app.state.agent.snapshot(user),
                    'elapsed_ms':round((time.monotonic()-start)*1000)}
    except HTTPException: raise
    except Exception:
        logger.error('Agent turn failed; inspect restricted workspace logs and traces.')
        raise HTTPException(503,'The Databricks agent could not complete this turn. Ask the presenter to check the app.')
    finally:
        if admitted:
            with lock: busy.discard(user)
        slots.release()
