import sys, os, unittest, importlib, types
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import httpx
p=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(p/'native'));sys.path.insert(0,str(p/'gateway'))
os.environ['UNICORN_APP_URL']='https://unicorn-test.aws.databricksapps.com'
import server,gateway
class FakeAgent:
    async def snapshot(self,user): return {'profile': {'test_user':user},'facts':{},'target':{}}
    async def run_agent(self,m,t,u, *, mobile=False): return 'test result'
server.app.state.agent=FakeAgent()
class HTTPTests(unittest.TestCase):
    def test_native_session_and_reset(self):
        a,b=[TestClient(server.app,base_url='https://native.example') for _ in range(2)]
        x=a.get('/api/session'); y=b.get('/api/session')
        self.assertEqual(x.status_code,200); self.assertEqual(y.status_code,200)
        self.assertNotEqual(x.json()['profile'],y.json()['profile'])
        self.assertIn('HttpOnly',x.headers['set-cookie'])
        self.assertEqual(a.post('/api/chat',json={'message':'test'}).json()['answer'],'test result')
        self.assertEqual(a.post('/api/new-thread',json={}).status_code,200)
        self.assertEqual(a.get('/api/session').json()['profile'],x.json()['profile'])
        self.assertEqual(a.post('/api/new-buyer',json={}).status_code,200)
        self.assertNotEqual(a.get('/api/session').json()['profile'],x.json()['profile'])
    def test_start_session_without_profile_lookup(self):
        client = TestClient(server.app, base_url="https://native.example")
        with patch.object(server.app.state, "agent", object(), create=True):
            first = client.get("/api/start")
            self.assertTrue(first.json()["ready"])
            self.assertIn("unicorn_session=", first.headers["set-cookie"])
            self.assertNotIn("set-cookie", client.get("/api/start").headers)

    def test_connection_requests_one_restart_then_reports_ready(self):
        from unittest.mock import Mock
        workspace = Mock()
        workspace.apps.get.return_value.compute_status.state.value = 'STOPPED'
        offline = httpx.Response(503)
        ready = httpx.Response(200, json={'status':'ready'})
        with patch.object(gateway, 'workspace_client', return_value=workspace), patch.object(
            gateway, 'auth_headers', return_value={}
        ), patch.object(gateway, 'recovery_job', '123'), patch.object(
            gateway, 'next_start', 0
        ), patch.object(gateway.httpx, 'get', side_effect=[offline, offline, ready]):
            self.assertEqual(gateway.probe_connection(), 'restart_requested')
            self.assertEqual(gateway.probe_connection(), 'restart_requested')
            self.assertEqual(gateway.probe_connection(), 'ready')
            workspace.jobs.run_now.assert_called_once()
            self.assertEqual(workspace.jobs.run_now.call_args.kwargs['job_id'], 123)

    def test_active_compute_waiting_for_app(self):
        from unittest.mock import Mock
        workspace = Mock()
        app_info = workspace.apps.get.return_value
        app_info.compute_status.state.value = 'ACTIVE'
        with patch.object(gateway, 'workspace_client', return_value=workspace), patch.object(
            gateway, 'auth_headers', return_value={}
        ), patch.object(gateway.httpx, 'get', return_value=httpx.Response(503)):
            for state, expected in [('IN_PROGRESS', 'starting'), ('FAILED', 'unavailable'), ('SUCCEEDED', 'unavailable')]:
                app_info.active_deployment.status.state.value = state
                self.assertEqual(gateway.probe_connection(), expected)
            workspace.jobs.run_now.assert_not_called()

    def test_gateway(self):
        c=TestClient(gateway.app,base_url='https://public.example')
        self.assertEqual(c.get('/healthz').status_code,200)
        self.assertEqual(c.get('/').status_code,200)
        self.assertEqual(c.get('/api/unknown').status_code,404)
        self.assertEqual(c.post('/api/chat',content='x').status_code,415)
        calls=[]
        class Upstream:
            def __init__(self,**kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self,*a): pass
            async def request(self,method,url,**kwargs):
                calls.append((method,url,kwargs))
                return httpx.Response(200,json={'ok':True},headers={'set-cookie':'unicorn_session=testtoken; Path=/; Secure; HttpOnly'})
        with patch.object(gateway,'auth_headers',return_value={'Authorization':'Bearer mock-secret'}),patch.object(gateway.httpx,'AsyncClient',Upstream):
            result=c.get('/api/session',headers={'Authorization':'Bearer attacker','X-Forwarded-User':'presenter'})
            self.assertEqual(result.status_code,200)
            self.assertEqual(calls[0][2]['headers']['Authorization'],'Bearer mock-secret')
            self.assertNotIn('X-Forwarded-User',calls[0][2]['headers'])
            self.assertIn('unicorn_session=testtoken',result.headers['set-cookie'])
            self.assertEqual(c.post('/api/chat',json={'message':'test'}).status_code,200)
            self.assertEqual(calls[-1][2]['headers']['Cookie'],'unicorn_session=testtoken')
            self.assertNotIn('mock-secret',result.text)
if __name__=='__main__': unittest.main(verbosity=2)
