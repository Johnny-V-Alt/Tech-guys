"""Integration: real launcher, real Node HTTP, isolated root and random port."""
import http.client
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

ROOT = Path(os.environ.get('LAUNCHER_SOURCE', str(Path(__file__).resolve().parents[1])))
SHELL = shutil.which('pwsh') or shutil.which('powershell')
NODE = shutil.which('node')


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='launch-')
        self.root = Path(self.temp.name)
        for folder in ['scripts','logs','data','web/dist/output/server']:
            (self.root/folder).mkdir(parents=True, exist_ok=True)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            self.port = sock.getsockname()[1]
        # Relocate only the port literal so the original launcher can be tested
        # without touching the user's real 4320 process.
        (self.root/'launch.ps1').write_text((ROOT/'launch.ps1').read_text(encoding='utf-8-sig').replace('4320',str(self.port)),encoding='utf-8-sig')
        helper=ROOT/'scripts/web-lifecycle.ps1'
        if helper.exists():shutil.copy(helper,self.root/'scripts/web-lifecycle.ps1')
        (self.root/'scripts/env.ps1').write_text("$appRoot=Split-Path -Parent $PSScriptRoot\n$env:HOST='127.0.0.1'\n$env:PORT='%s'\n"%self.port, encoding='utf-8')
        self.entry=self.root/'web/dist/output/server/index.mjs'
        self.entry.write_text("import http from 'node:http'; http.createServer((q,s)=>{const send=()=>{s.setHeader('content-type','application/json');s.end(JSON.stringify({service:'tech-guys',status:'ok'}))}; if(q.url==='/api/content/operations')setTimeout(send,3200);else send()}).listen(Number(process.env.PORT),'127.0.0.1');")
        self.processes=[]

    def get(self):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=.5)
        try:c.request('GET','/api/content/health');return c.getresponse().status
        finally:c.close()

    def ready(self):
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            try:
                if self.get()==200:return
            except OSError:pass
            time.sleep(.05)
        self.fail('fixture service did not start')

    def launch(self, expected_code=0):
        log=self.root/'launcher-output.log'
        with log.open('ab') as stream:
            p=subprocess.Popen([SHELL,'-NoProfile','-File',str(self.root/'launch.ps1'),'-NoBrowser'],stdout=stream,stderr=stream)
        self.processes.append(p)
        try:p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill();p.wait();self.fail('launcher did not return; service still tied to launcher window')
        self.assertEqual(p.returncode,expected_code,log.read_bytes().decode(errors='replace')[-1500:])

    def tearDown(self):
        import json
        metadata=self.root/'data/web-server.json'
        if metadata.exists():
            info=json.loads(metadata.read_text(encoding='utf-8-sig'))
            subprocess.run([SHELL,'-NoProfile','-Command',f"$p=Get-Process -Id {int(info['pid'])} -ErrorAction SilentlyContinue;if($p -and $p.ProcessName -eq 'node' -and $p.StartTime.ToUniversalTime().Ticks -eq {int(info['start_ticks'])}){{Stop-Process -Id $p.Id}}"],capture_output=True)
        for p in self.processes:
            if p.poll() is None:p.kill()
            p.wait()
        self.temp.cleanup()

    def test_slow_operations_does_not_restart_healthy_service(self):
        p=subprocess.Popen([NODE,str(self.entry)],env={**os.environ,'PORT':str(self.port)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.processes.append(p);self.ready()
        self.launch()
        self.assertIsNone(p.poll())
        self.assertEqual(self.get(),200)

    def test_background_service_survives_launcher_exit_and_reopen(self):
        self.launch();self.ready()
        metadata=(self.root/'data/web-server.json').read_bytes()
        self.launch()
        self.assertEqual((self.root/'data/web-server.json').read_bytes(),metadata)
        self.assertEqual(self.get(),200)

    def test_two_simultaneous_launches_share_one_server(self):
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _:self.launch(),range(2)))
        self.assertEqual(self.get(),200)
        self.assertEqual(len(list((self.root/'logs').glob('*.err.log'))),1)

    def test_other_service_is_not_accepted_or_stopped(self):
        self.entry.write_text(self.entry.read_text().replace("service:'tech-guys'","service:'other-app'"))
        p=subprocess.Popen([NODE,str(self.entry)],env={**os.environ,'PORT':str(self.port)},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        self.processes.append(p);self.ready()
        self.launch(expected_code=1)
        self.assertIsNone(p.poll())
        self.assertFalse((self.root/'data/web-server.json').exists())


if __name__=='__main__':unittest.main()
