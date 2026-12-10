"""Databricks-hosted API and UI. All model and memory operations stay in the app."""
import hashlib, re
import os, secrets, time, uuid, threading, logging
from pathlib import Path
from typing import Literal
from contextlib import asynccontextmanager
from psycopg import OperationalError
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
            limit = 3000000 if request.url.path == '/presenter/observations/preview' else 8192
            if int(request.headers.get('content-length','0')) > limit:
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
    offer_choices: bool = False
    payment_turn: bool = False
    payment_detail: bool = False
    payment_question: Literal["monthly", "budget"] | None = None
    conversation: uuid.UUID | None = None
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

REMEMBER_COOKIE = "unicorn_buyers"
REMEMBER_AGE = 30 * 86400

def device_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


async def matching_buyers(store, token, name):
    from psycopg.rows import tuple_row
    async with store._lakebase.connection() as conn:
        async with conn.cursor(row_factory=tuple_row) as cursor:
            await cursor.execute("""
                SELECT split_part(prefix, '.', 2), value::jsonb->>'name', updated_at
                FROM unicorn_memory.store
                WHERE key='sharing' AND prefix ~ '^classroom[.][0-9a-f-]{36}$'
                  AND (value::jsonb->>'device' = %s OR value::jsonb @> '{"name_lookup":true}'::jsonb)
                  AND lower(value::jsonb->>'name') = lower(%s)
                  AND (expires_at IS NULL OR expires_at > CURRENT_TIMESTAMP)
                ORDER BY updated_at DESC, prefix
            """, (device_hash(token) if token else None, name))
            return [{"user": user, "name": label, "time": int(stamp.timestamp())}
                    for user, label, stamp in await cursor.fetchall()]


class JoinRequest(BaseModel):
    mode: Literal["current", "new", "return", "enable_lookup"] = "current"
    name_lookup: bool = False
    choice: str = Field(default="", max_length=36)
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
    token = request.cookies.get(REMEMBER_COOKIE, "")
    if not re.fullmatch(r"[a-f0-9]{64}", token):
        token = ""
    if body.mode == "enable_lookup":
        if new:
            raise HTTPException(409, "Reopen the profile on its original browser first.")
        namespace = ("classroom", user)
        with buyer_write(user):
            saved = await store.aget(namespace, "sharing")
            if not saved or saved.value.get("name", "").casefold() != name.casefold():
                raise HTTPException(409, "Reopen your profile before enabling lookup.")
            if not token or saved.value.get("device") != device_hash(token):
                raise HTTPException(403, "Enable name lookup from the original browser.")
            await store.aput(namespace, "sharing", dict(saved.value, name_lookup=True), index=False)
        return {"name_lookup": True}
    if body.mode == "return":
        matches = await matching_buyers(store, token, name)
        if not new and all(entry["user"] != user for entry in matches):
            current = await store.aget(("classroom", user), "sharing")
            if current and current.value.get("name", "").casefold() == name.casefold():
                matches.append({"name": current.value["name"], "user": user, "time": 0})
        if len(matches) > 1 and not body.choice:
            return {"choices": matches}
        entry = next((entry for entry in matches if not body.choice or entry["user"] == body.choice), None)
        if entry:
            current_session = not new and user == entry["user"]
            user = entry["user"]
            with buyer_write(user):
                saved = await store.aget(("classroom", user), "sharing")
                if saved and saved.value.get("name", "").casefold() == name.casefold():
                    owned = current_session or bool(token and saved.value.get("device") == device_hash(token))
                    portable = saved.value.get("name_lookup") is True
                    if not (owned or portable):
                        raise HTTPException(404, "Profile unavailable.")
                    context = await request.app.state.agent.snapshot(user)
                    thread = str(uuid.uuid4())
                    set_session(response, user, thread)
                    if owned and not portable:
                        token = token or secrets.token_hex(32)
                        if saved.value.get("device") != device_hash(token):
                            await store.aput(("classroom", user), "sharing", dict(saved.value, device=device_hash(token)), index=False)
                        response.set_cookie(REMEMBER_COOKIE, token, max_age=REMEMBER_AGE, httponly=True,
                                            secure=secure_cookie, samesite="strict", path="/")
                    return {"name": saved.value["name"], "context": context, "conversation": thread,
                            "can_enable_lookup": owned and not portable}
        raise HTTPException(404, "No saved buyer with that name in this browser.")
    if body.mode == "new":
        user, thread, new = str(uuid.uuid4()), str(uuid.uuid4()), True
    namespace = ("classroom", user)
    with buyer_write(user):
        current = None if new else await store.aget(namespace, "sharing")
        if not current or current.value.get("name") != name:
            settings = {"name":name, "share_profile":False}
            if body.mode == "new":
                token = token or secrets.token_hex(32)
                settings["device"] = device_hash(token)
                settings["share_profile"] = True
                settings["name_lookup"] = body.name_lookup
            elif current and "device" in current.value:
                settings["device"] = current.value["device"]
                if current.value.get("name_lookup"):
                    settings["name_lookup"] = True
            # Retry the same buyer key and settings if the connection drops during signup.
            try:
                await store.aput(namespace, "sharing", settings, index=False)
            except OperationalError:
                await store.aput(namespace, "sharing", settings, index=False)
        if new:
            set_session(response, user, thread)
    if body.mode == "new":
        response.set_cookie(REMEMBER_COOKIE, token, max_age=REMEMBER_AGE, httponly=True,
                            secure=secure_cookie, samesite="strict", path="/")
    return {"name":name} if body.mode == "current" else {"name":name, "conversation":thread}


class Sharing(BaseModel):
    name: str = Field(default="", max_length=60)
    share_profile: bool = False


def sharing_context(request):
    user, _, new = get_session(request)
    if new:
        raise HTTPException(409, "Initialize your session first.")
    return request.app.state.agent.store, ("classroom", user)


class BodyStyleChoice(BaseModel):
    styles: list[str] = Field(max_length=9)


@app.post('/api/body-styles')
async def save_body_styles(choice: BodyStyleChoice, request: Request):
    updated = await save_choices(request, {"body":choice.styles or None})
    return {"styles":updated.get("body", [])}


PaymentOption = Literal["cash", "finance", "dealer", "bank", "undecided"]


class CreditRangeChoice(BaseModel):
    band: Literal["300–579", "580–669", "670–739", "740–799", "800–850"]


@app.post('/api/credit-range')
async def save_credit_range(choice: CreditRangeChoice, request: Request):
    import json
    store, (_, user) = sharing_context(request)
    with buyer_write(user):
        namespace = ("buyers", user)
        record = await store.aget(namespace, "structured_profile")
        profile = json.loads(record.value["content"]) if record else {}
        profile["reported_credit_range"] = choice.band
        await store.aput(namespace, "structured_profile", {"content":json.dumps(profile)}, index=False)
    return {"reported_credit_range": choice.band}


class FundingChoice(BaseModel):
    method: PaymentOption | None = None
    methods: list[PaymentOption] | None = Field(default=None, max_length=5)


@app.post('/api/funding')
async def save_funding(choice: FundingChoice, request: Request):
    methods = list(dict.fromkeys(choice.methods if choice.methods is not None else [choice.method] if choice.method else []))
    kinds = {"finance" if value in ("dealer","bank","finance") else value for value in methods}
    payment = next(iter(kinds)) if len(kinds) == 1 else "undecided" if kinds else None
    lender = {"dealer":"dealer", "bank":"bank or credit union"}.get(methods[0]) if len(methods)==1 else None
    updated = await save_choices(request, {"payment":payment,"lender":lender}, methods)
    result = {"payment":updated.get("payment"), "lender":updated.get("lender")}
    if choice.methods is not None:
        result["methods"] = methods
    return result


async def save_choices(request, changes, methods=None):
    import json
    from context_profile import apply_capture
    store, (_, user) = sharing_context(request)
    with buyer_write(user):
        namespace = ("buyers", user)
        record = await store.aget(namespace, "structured_profile")
        previous = json.loads(record.value["content"]) if record else {}
        try:
            updated = apply_capture(previous, {"confirmed":changes})
        except ValueError:
            raise HTTPException(422, "Choose a listed vehicle type.") from None
        if methods:
            updated["payment_options"] = methods
        if updated != previous:
            await store.aput(namespace, "structured_profile", {"content":json.dumps(updated)}, index=False)
    return updated


class MatchFeedback(BaseModel):
    listing: str = Field(pattern=r"^LOT-[0-9]{4}$")
    decision: Literal["interested", "pass"]
    reason: str = Field(default="", max_length=300)


@app.post('/api/match-feedback')
async def save_match_feedback(body: MatchFeedback, request: Request):
    from engine import dealer_inventory
    store, (_, user) = sharing_context(request)
    if not any(car["id"] == body.listing for car in dealer_inventory()):
        raise HTTPException(404, "Unknown listing.")
    with buyer_write(user):
        if not await store.aget(("classroom", user), "sharing"):
            raise HTTPException(404, "Open your buyer in chat first.")
        namespace = ("buyers", user)
        item = await store.aget(namespace, "listing_feedback")
        feedback = dict(item.value) if item else {}
        feedback[body.listing] = {"decision":body.decision, "reason":body.reason.strip()}
        await store.aput(namespace, "listing_feedback", feedback, index=False)
    return {"saved":True}


@app.get('/api/my-match')
async def my_match(request: Request):
    from sales import sold_ids
    from presenter import best_match_card
    from context_profile import effective
    import json
    user, _, new = get_session(request)
    if new:
        raise HTTPException(409, "Return to your buyer in chat first.")
    store = request.app.state.agent.store
    settings = await store.aget(("classroom", user), "sharing")
    if not settings:
        raise HTTPException(404, "No saved buyer here.")
    record = await store.aget(("buyers", user), "structured_profile")
    profile = effective(json.loads(record.value["content"])) if record else {}
    name = settings.value["name"]
    item = await store.aget(("buyers", user), "listing_feedback")
    feedback = item.value if item else {}
    passed = {key for key, value in feedback.items() if value["decision"] == "pass"}
    interested = [key for key, value in feedback.items() if value["decision"] == "interested"]
    return {"name":name, "interested":interested,
            "card":best_match_card(name, profile, await sold_ids(store), passed)}


@app.get('/api/sharing')
async def get_sharing(request: Request):
    store, namespace = sharing_context(request)
    item = await store.aget(namespace, "sharing")
    return Sharing(**item.value).model_dump() if item else Sharing().model_dump()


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
        current = await store.aget(namespace, "sharing")
        stored = dict(settings, device=current.value["device"]) if current and "device" in current.value else settings
        if current and current.value.get("name_lookup"):
            stored["name_lookup"] = True
        await store.aput(namespace, "sharing", stored, index=False)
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
    if body.conversation and str(body.conversation) != thread:
        raise HTTPException(409, "Another conversation is active. Refresh to choose your buyer.")
    message=body.message.strip()
    if not message: raise HTTPException(422,'Enter a message.')
    if body.payment_detail:
        message = 'Payment method: ' + message
    elif body.payment_question:
        question = 'What monthly payment would feel comfortable?' if body.payment_question == 'monthly' else 'How much would you like to spend?'
        message = f'In response to “{question}”: {message}'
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
            options = {"mobile":body.conversation is not None}
            if body.conversation and body.offer_choices:
                options["offer_choices"] = True
            if body.conversation and body.payment_turn:
                options["payment_turn"] = True
            answer = await request.app.state.agent.run_agent(message,thread,user, **options)
            choices = []
            marker = re.search(r"(?im)^\s*[*`_]{0,2}QUICK_REPLIES\s*:\s*[*`_]{0,2}", answer)
            if marker:
                labels = (part.strip(" *\n") for part in answer[marker.end():].split("|"))
                choices = list(dict.fromkeys(label for label in labels if 0 < len(label) <= 120))[:8]
                answer = answer[:marker.start()].rstrip()
            return {'answer':answer, 'choices':choices, 'context':await request.app.state.agent.snapshot(user),
                    'elapsed_ms':round((time.monotonic()-start)*1000)}
    except HTTPException: raise
    except Exception:
        logger.error('Agent turn failed; inspect restricted workspace logs and traces.')
        raise HTTPException(503,'The Databricks agent could not complete this turn. Ask the presenter to check the app.')
    finally:
        if admitted:
            with lock: busy.discard(user)
        slots.release()
