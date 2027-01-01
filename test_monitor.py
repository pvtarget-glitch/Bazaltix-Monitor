import asyncio
import os
import ssl
import subprocess
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import checks
import main


class Monitor(unittest.TestCase):
    def setUp(self):
        tmp=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.multiple(main,DB=Path(tmp)/"test.sqlite",PASSWORD="local-test-password"))
        self.enterContext(patch.dict(os.environ,{},clear=True))
        self.enterContext(patch.object(main,"scheduler",lambda:asyncio.sleep(999)))
        self.enterContext(patch.object(main,"sender",lambda:asyncio.sleep(999)))
        self.client=self.enterContext(TestClient(main.app))
        self.body=dict(kind="http",name="Site",target="https://private.example.org/internal",threshold=2)
        token=self.client.post("/api/login",json=dict(password=main.PASSWORD)).json()["token"]
        self.auth={"Authorization":"Bearer "+token}

    def create(self,**changes):
        resp=self.client.post("/api/monitors",headers=self.auth,json={**self.body,**changes})
        resp.raise_for_status()
        with main.database() as db:
            return main.lookup(db,resp.json()["id"])

    def test_isolation(self):
        self.create()
        row=self.create(target="https://another.example.org",name="Visible",public=True)
        main.record(row,(True,"sensitive",None,20),main.now())
        for path in ["dashboard","monitors/2/history"]:
            self.assertEqual(self.client.get("/api/"+path).status_code,401)
        self.assertEqual(self.client.post("/api/discover").status_code,401)
        public=self.client.get("/api/status")
        self.assertEqual(len(public.json()["items"]),1)
        self.assertIn("Visible",public.text)
        for text in ["private","example.org","sensitive","target","Site"]:
            self.assertNotIn(text,public.text)
        self.client.delete("/api/monitors/2",headers=self.auth).raise_for_status()
        self.assertFalse(self.client.get("/api/status").json()["items"])
        with main.database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM samples").fetchone()[0],0)

    def test_outage_and_recovery(self):
        row=self.create()
        at=main.now()-500
        for n,ok in enumerate([False,True,False,False,False,True,True]):
            main.record(row,(ok,"HTTP",None,15),at+n*60)
        data=main.dashboard()
        self.assertEqual([x["kind"] for x in data["events"]],["up","down"])
        self.assertIn("3 мин",data["events"][0]["detail"])
        self.assertEqual(data["items"][0]["status"],"up")
        self.assertEqual(data["items"][0]["uptime"],42.86)
        self.assertEqual(sum(r["n"] for r in main.history(1,1)),7)
        main.initialize()
        self.assertEqual(len(main.dashboard()["events"]),2)

    def test_pause_and_stale_result(self):
        row=self.create()
        self.client.post("/api/monitors/1/pause?minutes=30",headers=self.auth).raise_for_status()
        main.record(row,(False,"HTTP",None,3),main.now())
        self.assertEqual(main.dashboard()["items"][0]["status"],"paused")
        self.client.post("/api/monitors/1/pause?minutes=0",headers=self.auth).raise_for_status()
        main.record(row,(True,"stale",None,3),main.now())
        self.assertEqual(main.dashboard()["items"][0]["samples"],[])

    def test_tls_and_retry(self):
        row=self.create()
        at=main.now()
        with patch.object(main.notifications,"channels",return_value=["Email"]):
            for i in range(3):
                main.record(row,(True,"OK",at+86400,10),at)
        self.assertEqual([x["kind"] for x in main.dashboard()["events"]],["tls"])
        with patch.object(main.notifications,"send",side_effect=OSError()):
            asyncio.run(main.deliver())
        with main.database(True) as db:
            self.assertEqual(db.execute("SELECT attempts FROM deliveries").fetchone()[0],1)
            db.execute("UPDATE deliveries SET due=0")
        with patch.object(main.notifications,"send") as send:
            asyncio.run(main.deliver())
            asyncio.run(main.deliver())
            send.assert_called_once()

    def test_recovery_waits_for_outage_retry(self):
        row=self.create(threshold=1)
        with patch.object(main.notifications,"channels",return_value=["Email"]):
            for ok in (False,True):
                main.record(row,(ok,"HTTP",None,10),main.now())
        with patch.object(main.notifications,"send",side_effect=[OSError(),None,None]) as send:
            asyncio.run(main.deliver())
            asyncio.run(main.deliver())
            self.assertEqual(send.call_count,1)
            with main.database(True) as db:
                db.execute("UPDATE deliveries SET due=0")
            asyncio.run(main.deliver())
            asyncio.run(main.deliver())
            self.assertIn("недоступен",send.call_args_list[1].args[1])
            self.assertIn("восстановлен",send.call_args_list[2].args[1])

    def test_validation(self):
        for target in ["http://a:p@localhost","file:///etc/hosts","https://example.org/a?token=hidden",
                       "https://example.org:90000","http://test/\r\nheader"]:
            r=self.client.post("/api/monitors",headers=self.auth,json={**self.body,"target":target})
            self.assertEqual(r.status_code,422)
        self.create()
        self.assertEqual(self.client.post("/api/monitors",headers=self.auth,json=self.body).status_code,409)

    def test_incident_recovery_before_delivery(self):
        with patch.dict(os.environ,DESK_URL="http://127.0.0.1:8110",DESK_KEY="a"*64):
            row=self.create(desk=True)
            at=main.now()-500
            for i in range(3):
                main.record(row,(False,"HTTP 503",None,20),at+60*i)
            with patch.object(main.notifications,"desk",side_effect=OSError()) as send:
                asyncio.run(main.deliver_desk())
                opening=send.call_args.args[0]
                self.assertIsNone(opening["recovered"])
                self.assertNotIn("target",opening)
            main.initialize()
            self.assertEqual(self.client.delete("/api/monitors/1",headers=self.auth).status_code,409)
            main.record(row,(True,"HTTP 200",None,10),at+180)
            with patch.object(main.notifications,"desk",return_value=42) as send:
                asyncio.run(main.deliver_desk())
                asyncio.run(main.deliver_desk())
                send.assert_called_once_with({**opening,"recovered":at+180})
            self.assertEqual([x["ticket"] for x in main.dashboard()["events"]],[42,42])
            self.assertNotIn("ticket",self.client.get("/api/status").text)
            self.assertNotIn("a"*64,self.client.get("/api/dashboard",headers=self.auth).text)
            self.client.delete("/api/monitors/1",headers=self.auth).raise_for_status()

    def test_explicit_abandon(self):
        with patch.dict(os.environ,DESK_URL="http://127.0.0.1:8110",DESK_KEY="a"*64):
            row=self.create(desk=True,threshold=1)
            main.record(row,(False,"HTTP 503",None,20),main.now())
        path="/api/monitors/1"
        self.assertEqual(self.client.delete(path,headers=self.auth).status_code,409)
        self.assertEqual(self.client.delete(path+"?abandon=true").status_code,401)
        self.client.delete(path+"?abandon=true",headers=self.auth).raise_for_status()
        with main.database() as db:
            self.assertFalse(db.execute("SELECT 1 FROM incidents").fetchone())

    def test_alert_test_and_retry(self):
        path="/api/notifications/test/Email"
        self.assertEqual(self.client.post(path).status_code,401)
        with patch.object(main.notifications,"channels",return_value=["Email"]):
            with patch.object(main.notifications,"send") as send:
                self.client.post(path,headers=self.auth).raise_for_status()
                send.assert_called_once()
            row=self.create(threshold=1)
            main.record(row,(False,"Error",None,0),main.now())
            with main.database(True) as db:
                db.execute("UPDATE deliveries SET attempts=5")
            self.assertEqual(main.dashboard()["failed"],1)
            self.assertEqual(self.client.post("/api/notifications/retry",headers=self.auth).json()["count"],1)
            self.assertEqual(main.dashboard()["failed"],0)

    def test_maintenance(self):
        self.create(threshold=1,public=True)
        at=main.now()+300
        path="/api/monitors/1/maintenance"
        self.client.put(path,json=dict(start=at,end=at+60),headers=self.auth).raise_for_status()
        with main.database() as db:
            row=main.lookup(db,1)
        main.record(row,(False,"Error",None,0),at)
        with patch.object(main,"now",return_value=at+10):
            self.assertEqual(main.dashboard()["items"][0]["status"],"paused")
            self.assertFalse(main.dashboard()["events"])
        main.record(row,(False,"Error",None,0),at+60)
        self.assertEqual(len(main.dashboard()["events"]),1)
        self.assertNotIn("window_start",self.client.get("/api/status").text)
        self.assertEqual(self.client.put(path,json=dict(start=at,end=at),headers=self.auth).status_code,422)

    def test_notify(self):
        with patch.dict(os.environ,NOTIFY_URL="http://127.0.0.1:8170",NOTIFY_KEY="a"*64),patch.object(main.notifications.httpx,"post") as post:
            post.return_value.status_code=202
            row=self.create(threshold=1)
            main.record(row,(False,"HTTP 503",None,20),main.now())
            asyncio.run(main.deliver())
            self.assertEqual(post.call_args.kwargs["json"]["event"],"service.down")
            self.assertNotIn("private.example",str(post.call_args.kwargs["json"]))
            self.assertIn("Idempotency-Key",post.call_args.kwargs["headers"])
            self.client.post("/api/notifications/test/Notify",headers=self.auth,json={}).raise_for_status()
            self.assertEqual(post.call_args.kwargs["json"]["event"],"service.test")

    def test_manifest(self):
        self.assertEqual(self.client.get("/.well-known/bazaltix.json").json()["id"],"monitor")
        self.assertEqual(self.client.get("/api/health").json()["version"],main.VERSION)


class Protocols(unittest.IsolatedAsyncioTestCase):
    async def test_local_service(self):
        async def handler(reader,writer):
            line=await reader.readline()
            if line:
                status=b'503' if b'/error' in line else b'200'
                writer.write(b"HTTP/1.1 "+status+b" Response\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
            writer.close()
        server=await asyncio.start_server(handler,'127.0.0.1',0)
        async with server:
            host='127.0.0.1:'+str(server.sockets[0].getsockname()[1])
            self.assertTrue((await checks.measure('tcp',host))[0])
            self.assertTrue((await checks.measure('http','http://'+host))[0])
            self.assertFalse((await checks.measure('http','http://'+host+'/error'))[0])
            self.assertTrue((await checks.measure('dns','localhost'))[0])

    async def test_https_expiry(self):
        async def handler(reader,writer):
            await reader.readuntil(b"\r\n\r\n")
            writer.write(b"HTTP/1.1 204 No Content\r\n\r\n")
            await writer.drain()
            writer.close()

        with tempfile.TemporaryDirectory() as tmp:
            cert,key=Path(tmp)/"cert.pem",Path(tmp)/"key.pem"
            subprocess.run(["openssl","req","-x509","-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1",
                            "-nodes","-subj","/CN=localhost","-addext","subjectAltName=DNS:localhost",
                            "-days","2","-keyout",key,"-out",cert],capture_output=True,check=True)
            ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(cert,key)
            server=await asyncio.start_server(handler,"127.0.0.1",0,ssl=ctx)
            async with server:
                with patch.object(checks,"TLS",ssl.create_default_context(cafile=str(cert))):
                    port=server.sockets[0].getsockname()[1]
                    ok,detail,expiry,_=await checks.measure("http",f"https://localhost:{port}/")
                    self.assertTrue(ok,detail)
                    self.assertAlmostEqual(expiry-time.time(),172800,delta=10)
