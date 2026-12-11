"""Public, tightly scoped gateway to the native Databricks App's API.
Never forward user authorization headers, accept arbitrary destinations, or expose credentials.
Run one worker for this classroom version. The native app enforces signed sessions and turn quotas.
"""
import asyncio, logging, os, re, time, threading
from functools import lru_cache
from pathlib import Path
from typing import Literal
from starlette.concurrency import run_in_threadpool
from fastapi import FastAPI, Request, Query
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
import httpx
from markdown_it import MarkdownIt

APP_URL=os.environ.get('UNICORN_APP_URL','').rstrip('/')
if not re.fullmatch(r'https://[a-zA-Z0-9.-]+\.databricksapps\.com',APP_URL):
    raise RuntimeError('Set UNICORN_APP_URL to the exact HTTPS native Databricks App origin.')
# Only formatted text is needed in replies. Raw HTML and external embeds are disabled.
reply_markdown = MarkdownIt('commonmark', {'html': False}).enable('table').disable(['image', 'link', 'autolink'])
COOKIE='unicorn_session'
ROUTES={('POST','credit-range'),('POST','funding'),('POST','body-styles'),('POST','join'),('GET','start'),('GET','session'),('GET','my-match'),('POST','match-feedback'),('GET','health'),('GET','sharing'),('POST','sharing'),('POST','chat'),('POST','new-thread'),('POST','new-buyer')}
app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
lock=threading.Lock(); window_start=time.monotonic(); requests_in_window=0
# Global protection even when visitors repeatedly mint new anonymous sessions.
MAX_PER_MINUTE=int(os.getenv('UNICORN_GATEWAY_REQUESTS_PER_MINUTE','180'))

@app.get('/')
def home():
    return FileResponse(Path(__file__).with_name('chat.html'),headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY'})

@app.get('/join')
def mobile_chat():
    return FileResponse(Path(__file__).with_name('mobile.html'), headers={'Cache-Control':'no-store'})

@app.get('/match')
def buyer_match_page():
    return FileResponse(Path(__file__).with_name('match.html'), headers={'Cache-Control':'no-store'})

@app.get('/join-qr.png')
def mobile_qr():
    return FileResponse(Path(__file__).with_name('join-qr.png'), media_type='image/png')

@app.get('/manage-buyers')
def manage_buyers():
    return RedirectResponse(APP_URL + '/presenter', status_code=303)

@app.get('/presenter-sign-in')
def presenter_sign_in():
    return RedirectResponse('/dashboard', status_code=303, headers={'Cache-Control':'no-store'})

@lru_cache(maxsize=1)
def workspace_client():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient()

def auth_headers():
    return dict(workspace_client().config.authenticate())

@app.get('/healthz')
def healthz():
    return {'status':'gateway ready'}

# Each worker shares its probe across visitors. A workspace idempotency token
# also coalesces starts across worker restarts during the same ten-minute window.
DEMO_URL = 'https://unicorn-car-hunt-7474647346299801.aws.databricksapps.com'
recovery_job = os.getenv('UNICORN_RECOVERY_JOB_ID', '389369324236048' if APP_URL == DEMO_URL else '')
connection_lock = threading.Lock()
connection_state = 'checking'
next_probe = next_start = 0.0


def probe_connection():
    global next_start
    try:
        response = httpx.get(APP_URL + '/api/health', headers=auth_headers(), timeout=6)
        if response.is_success and response.json().get('status') == 'ready':
            return 'ready'
    except (httpx.HTTPError, OSError, ValueError):
        pass
    workspace = workspace_client()
    app_name = APP_URL.split('//')[1].rsplit('-', 1)[0]
    app_info = workspace.apps.get(app_name)
    compute = app_info.compute_status
    state = compute.state.value if compute and compute.state else ''
    if state == 'STOPPED' and recovery_job:
        if time.monotonic() >= next_start:
            workspace.jobs.run_now(job_id=int(recovery_job),
                                   idempotency_token=f'unicorn-recovery-{int(time.time()) // 600}')
            next_start = time.monotonic() + 600
        return 'restart_requested'
    if state == 'STARTING':
        return 'starting'
    deployment = app_info.active_deployment
    if state == 'ACTIVE' and deployment and deployment.status and deployment.status.state:
        if deployment.status.state.value == 'IN_PROGRESS':
            return 'starting'
    return 'unavailable'


@app.get('/api/connection')
def connection():
    global connection_state, next_probe
    with connection_lock:
        if time.monotonic() >= next_probe:
            try:
                connection_state = probe_connection()
            except Exception:
                logging.getLogger(__name__).exception('Profile service readiness check failed')
                connection_state = 'unavailable'
            next_probe = time.monotonic() + (15 if connection_state == 'ready' else 8)
        return JSONResponse({'status': connection_state}, headers={'Cache-Control':'no-store'})


def classroom_rate_limit():
    global window_start, requests_in_window
    with lock:
        now=time.monotonic()
        if now-window_start>=60: window_start=now; requests_in_window=0
        if requests_in_window>=MAX_PER_MINUTE:
            return JSONResponse({'detail':'Classroom is busy; retry shortly.'},status_code=429)
        requests_in_window+=1


@app.get('/dashboard')
async def public_dashboard(recommendation: str = '', source: Literal["synthetic","cargurus"] = "synthetic", style: str = "", sort: Literal['fit','coverage','readiness','name','credit'] = 'fit', first_name: str = '', lot: int = Query(300, ge=1, le=1001), vehicle: int = Query(1, ge=1, le=1001), deal: int = Query(0, ge=0, le=1000)):
    if limited := classroom_rate_limit():
        return limited
    try:
        headers = await run_in_threadpool(auth_headers)
        async with httpx.AsyncClient(timeout=30, follow_redirects=False) as client:
            page = await client.get(APP_URL + '/api/classroom', params={**({'source':source} if source=='cargurus' else {}), 'sort': sort, 'first_name': first_name[:60], **({'recommendation':recommendation[:80]} if recommendation else {}), 'lot': lot, 'vehicle': vehicle, 'deal': deal, **({'style':style[:24]} if style else {})}, headers=headers)
        if page.status_code == 200 and page.headers.get('content-type','').split(';')[0] == 'text/html':
            return Response(page.content, media_type='text/html', headers={
                'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff', 'X-Frame-Options':'DENY'
            })
    except (httpx.HTTPError, OSError):
        pass
    return Response('Classroom dashboard temporarily unavailable. Please refresh to retry.',
                    status_code=503, media_type='text/plain')

# The native app admits eight model turns at once. Buffer a classroom burst
# here, before starting the upstream timeout, leaving other routes available.
chat_slots = asyncio.Semaphore(8)
pending_chats = set()


async def send_chat(client, url, headers, data, session):
    if not session:
        return httpx.Response(409, json={'detail':'Initialize the browser session first.'})
    if session in pending_chats:
        return httpx.Response(429, json={'detail':'Your previous turn is still running.'})
    if len(pending_chats) >= 40:
        return httpx.Response(429, json={'detail':'Classroom is busy. Try again shortly.'})
    pending_chats.add(session)
    try:
        try:
            await asyncio.wait_for(chat_slots.acquire(), timeout=120)
        except asyncio.TimeoutError:
            return httpx.Response(429, json={'detail':'Classroom is busy. Try again shortly.'})
        try:
            return await client.request('POST', url, headers=headers, content=data)
        finally:
            chat_slots.release()
    finally:
        pending_chats.discard(session)


@app.api_route('/api/{route}',methods=['GET','POST'])
async def forward(route:str,request:Request):
    if (request.method,route) not in ROUTES:
        return JSONResponse({'detail':'Not found'},status_code=404)
    if limited := classroom_rate_limit():
        return limited
    data=b''
    if request.method=='POST':
        if not request.headers.get('content-type','').startswith('application/json'):
            return JSONResponse({'detail':'JSON required'},status_code=415)
        async for chunk in request.stream():
            data+=chunk
            if len(data)>8192: return JSONResponse({'detail':'Request too large'},status_code=413)
    try:
        # SDK manages OAuth refresh; perform blocking token work outside the event loop.
        headers=await run_in_threadpool(auth_headers)
        headers['Accept']='application/json'
        if request.method=='POST': headers['Content-Type']='application/json'
        names = [COOKIE, 'unicorn_buyers'] if route == 'join' else [COOKIE]
        cookies = [f'{key}={request.cookies[key]}' for key in names
                   if re.fullmatch(r'[A-Za-z0-9_.-]+', request.cookies.get(key, ''))]
        if cookies:
            headers['Cookie'] = '; '.join(cookies)
        async with httpx.AsyncClient(timeout=110.0,follow_redirects=False) as client:
            url = APP_URL + '/api/' + route
            if route == 'chat':
                upstream = await send_chat(client, url, headers, data, request.cookies.get(COOKIE))
            else:
                upstream = await client.request(request.method, url, headers=headers, content=data)
        if upstream.is_redirect or upstream.status_code in (401,403):
            return JSONResponse({'detail':'Databricks backend unavailable. Presenter: verify OAuth and CAN USE permission.'},status_code=503)
        if 'application/json' not in upstream.headers.get('content-type',''):
            return JSONResponse({'detail':'Databricks app unavailable. Presenter: check app compute and deployment status.'},status_code=503)
        content = upstream.content
        if route == 'chat' and upstream.is_success:
            payload = upstream.json()
            if isinstance(payload.get('answer'), str):
                payload['answer_html'] = reply_markdown.render(payload['answer'])
                content = JSONResponse(payload).body
        response=Response(content,status_code=upstream.status_code,media_type='application/json',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
        # Forward only our signed session cookie, never Databricks platform cookies.
        for item in upstream.headers.get_list('set-cookie'):
            if any(item.startswith(key+'=') for key in names) and not re.search(r';\s*domain=',item,re.I):
                response.headers.append('set-cookie',item)
        return response
    except Exception:
        return JSONResponse({'detail':'Cannot reach the Databricks agent. Presenter: check gateway and app.'},status_code=503)
