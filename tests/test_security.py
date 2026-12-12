"""Adversarial checks against disposable data, never the user's inventory."""
import io
import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app
from recovery import validate_backup
import test_app as fixtures

class SecurityTests(unittest.TestCase):
    setUp=fixtures.InventoryTests.setUp
    login=fixtures.InventoryTests.login
    create=fixtures.InventoryTests.create
    add_user=fixtures.InventoryTests.add_user

    def code(self):
        r=self.client.post('/api/recovery-code',json={'password':'A secure password 123'})
        self.assertEqual(r.status_code,200,r.text)
        return r.json()['code']

    def test_username_only_recovery_cannot_change_password(self):
        guest=TestClient(app.app,base_url='http://127.0.0.1:8765')
        self.assertEqual(guest.post('/api/recover-admin',json={'username':'matt','password':'Attacker password 123'}).status_code,400)
        self.login()
        with self.assertRaises(app.HTTPException):app.reset_with_recovery('matt','','Attacker password 123')
        self.login()

    def test_recovery_is_hashed_single_use_and_revokes_sessions(self):
        code=self.code()
        with app.connection() as c:
            stored=c.execute("SELECT value FROM meta WHERE key LIKE 'recovery:%'").fetchone()[0]
            self.assertNotEqual(stored,code);self.assertEqual(stored,app.digest(code))
        guest=TestClient(app.app,base_url='http://127.0.0.1:8765')
        payload={'username':'matt','code':code,'password':'Recovered password 123'}
        self.assertEqual(guest.post('/api/recover-admin',json=payload).status_code,200)
        self.assertEqual(self.client.get('/api/me').status_code,401)
        self.assertEqual(guest.post('/api/recover-admin',json=payload).status_code,400)
        self.login(password=payload['password'])

    def test_code_issue_requires_admin_password_and_csrf(self):
        guest=TestClient(app.app,base_url='http://127.0.0.1:8765')
        self.assertEqual(guest.post('/api/recovery-code',json={}).status_code,401)
        self.assertEqual(self.client.post('/api/recovery-code',json={'password':'wrong'}).status_code,400)
        self.assertEqual(self.client.post('/api/recovery-code',json={},headers={'X-CSRF-Token':'wrong'}).status_code,403)
        standard=self.add_user('standard')
        self.assertEqual(standard.post('/api/recovery-code',json={'password':'wrong'}).status_code,403)

    def test_replacement_invalidates_previous_code(self):
        old=self.code();new=self.code()
        with self.assertRaises(app.HTTPException):app.reset_with_recovery('matt',old,'New password 123')
        app.reset_with_recovery('matt',new,'New password 123')
        self.login(password='New password 123')

    def test_password_change_invalidates_recovery_code(self):
        code=self.code()
        self.assertEqual(self.client.post('/api/password',json={'current':'A secure password 123','password':'Changed password 123'}).status_code,200)
        with self.assertRaises(app.HTTPException):app.reset_with_recovery('matt',code,'Attacker password 123')

    def test_recovery_throttle_persists_failures(self):
        self.code()
        for _ in range(5):
            with self.assertRaises(app.HTTPException) as e:app.reset_with_recovery('matt','wrong','New password 123')
            self.assertEqual(e.exception.status_code,400)
        with self.assertRaises(app.HTTPException) as e:app.reset_with_recovery('matt','wrong','New password 123')
        self.assertEqual(e.exception.status_code,429)

    def test_login_global_limit_blocks_rotating_usernames(self):
        with patch.object(app,'password_ok',return_value=False):
            for i in range(50):
                self.assertEqual(self.client.post('/api/login',json={'username':'rotating'+str(i),'password':'wrong'}).status_code,401)
            self.assertEqual(self.client.post('/api/login',json={'username':'another-name','password':'wrong'}).status_code,429)

    def test_reauthentication_throttled(self):
        for _ in range(5):self.assertEqual(self.client.post('/api/recovery-code',json={'password':'wrong'}).status_code,400)
        self.assertEqual(self.client.post('/api/recovery-code',json={'password':'wrong'}).status_code,429)

    def test_sql_injection_is_literal_not_executed(self):
        value="'; DROP TABLE users; --"
        self.create(tag=value,description=value,notes=value)
        self.assertEqual(self.client.get('/api/assets').json()[0]['tag'],value)
        self.assertEqual(len(self.client.get('/api/users').json()),1)
        with patch.object(app,'password_ok',wraps=app.password_ok) as check:
            self.assertEqual(self.client.post('/api/login',json={'username':"' OR 1=1 --",'password':'wrong'}).status_code,401)
            check.assert_called_once()
        self.assertEqual(self.client.get('/api/assets/1%20OR%201=1').status_code,422)

    def test_archive_attachment_idor_read_and_delete_blocked(self):
        a=self.create()
        self.client.post(f"/api/assets/{a['id']}/attachments",data={'kind':'document'},files={'file':('note.txt',b'private archived note')})
        fid=self.client.get('/api/assets/'+str(a['id'])).json()['attachments'][0]['id']
        ro=self.add_user('readonly');standard=self.add_user('standard')
        self.assertEqual(ro.get('/api/attachments/'+str(fid)).status_code,200)
        self.client.request('DELETE','/api/assets/'+str(a['id']),json={'version':a['version']})
        for client in (ro,standard):
            self.assertEqual(client.get('/api/attachments/'+str(fid)).status_code,404)
            self.assertEqual(client.get('/api/attachments/'+str(fid)+'/preview').status_code,404)
        self.assertEqual(standard.delete('/api/attachments/'+str(fid)).status_code,404)
        self.assertEqual(self.client.get('/api/attachments/'+str(fid)).status_code,200)

    def test_admin_routes_reject_other_roles_and_missing_sessions(self):
        for client in (self.add_user('standard'),self.add_user('readonly'),TestClient(app.app,base_url='http://127.0.0.1:8765')):
            for url in ('/api/users','/api/history','/api/archived','/api/settings','/api/backup'):
                self.assertIn(client.get(url).status_code,(401,403),url)

    def test_upload_authentication_precedes_body_parsing(self):
        guest=TestClient(app.app,base_url='http://127.0.0.1:8765')
        r=guest.post('/api/assets/1/attachments',content=b'not a multipart body',headers={'Content-Type':'multipart/form-data; boundary=bad'})
        self.assertEqual(r.status_code,401)

    def test_streamed_body_limit_without_content_length(self):
        def chunks():
            yield b'{"username":"'
            yield b'x'*(1024*1024+1)
            yield b'"}'
        r=self.client.post('/api/login',content=chunks(),headers={'Content-Type':'application/json'})
        self.assertEqual(r.status_code,413,r.text)

    def test_csrf_host_origin_and_security_headers(self):
        for headers in ({'host':'127.0.0.1.evil.example'},{'origin':'null'},{'origin':'http://127.0.0.1:9999'},{'sec-fetch-site':'cross-site'}):
            self.assertIn(self.client.post('/api/assets',json={'tag':'bad','description':'bad'},headers=headers).status_code,(400,403))
        r=self.client.get('/')
        self.assertEqual(r.headers['x-content-type-options'],'nosniff')
        self.assertIn("script-src 'self'",r.headers['content-security-policy'])
        self.assertIn('HttpOnly',self.client.post('/api/login',json={'username':'matt','password':'A secure password 123'}).headers['set-cookie'])

    def test_restore_rejects_sqlite_trigger(self):
        archive=self.client.get('/api/backup').content
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);db=root/'inventory.sqlite3'
            with zipfile.ZipFile(io.BytesIO(archive)) as z:db.write_bytes(z.read('inventory.sqlite3'));manifest=z.read('manifest.json')
            c=sqlite3.connect(db)
            c.execute("CREATE TRIGGER malicious AFTER INSERT ON sessions BEGIN UPDATE users SET active=0; END")
            c.commit();c.close()
            target=root/'attack.zip'
            with zipfile.ZipFile(target,'w') as z:z.write(db,'inventory.sqlite3');z.writestr('manifest.json',manifest)
            with self.assertRaisesRegex(ValueError,'triggers or views'):validate_backup(target)

    def test_upload_traversal_executable_and_svg_are_rejected(self):
        a=self.create()
        for name in ('payload.exe','payload.svg','payload.html','payload.py','payload.js'):
            self.assertEqual(self.client.post(f"/api/assets/{a['id']}/attachments",files={'file':(name,b'payload')}).status_code,400)
        r=self.client.post(f"/api/assets/{a['id']}/attachments",files={'file':('../../outside.txt',b'note')})
        self.assertEqual(r.status_code,200)
        f=self.client.get('/api/assets/'+str(a['id'])).json()['attachments'][0]
        self.assertEqual(f['filename'],'outside.txt')
        self.assertEqual(len(list(app.FILES.glob('*.txt'))),1)

    def test_recovery_cannot_reactivate_disabled_admin(self):
        code=self.code()
        with app.connection() as c:c.execute("UPDATE users SET active=0 WHERE username='matt'")
        with self.assertRaises(app.HTTPException):app.reset_with_recovery('matt',code,'New password 123')
        with app.connection() as c:self.assertEqual(c.execute("SELECT active FROM users WHERE username='matt'").fetchone()[0],0)

    def test_recovery_hash_not_exported_or_restored(self):
        self.code()
        archive=self.client.get('/api/backup').content
        with tempfile.TemporaryDirectory() as folder:
            db=Path(folder)/'inventory.sqlite3'
            with zipfile.ZipFile(io.BytesIO(archive)) as z:db.write_bytes(z.read('inventory.sqlite3'))
            c=sqlite3.connect(db)
            self.assertEqual(c.execute("SELECT count(*) FROM meta WHERE key LIKE 'recovery:%'").fetchone()[0],0)
            c.close()

    def test_recovery_cannot_run_during_staged_restore(self):
        code=self.code();pending=app.DATA/'pending-restore.zip';pending.write_bytes(b'pending')
        try:
            with self.assertRaises(app.HTTPException) as e:app.reset_with_recovery('matt',code,'New password 123')
            self.assertEqual(e.exception.status_code,409)
        finally:pending.unlink()

    def test_preview_decoder_restricts_image_formats(self):
        from previews import PreviewCache
        with patch('previews.Image.open',side_effect=ValueError('blocked')) as decode:
            with self.assertRaises(ValueError):PreviewCache.render(Path('malicious.eps.png'))
            self.assertEqual(decode.call_args.kwargs['formats'],['JPEG','PNG','GIF','WEBP'])

    def test_initial_setup_requires_desktop_launch_secret(self):
        with app.connection() as c:
            c.execute('DELETE FROM sessions');c.execute('DELETE FROM users')
        guest=TestClient(app.app,base_url='http://127.0.0.1:8765')
        body={'username':'intruder','name':'Intruder','password':'Attacker password 123'}
        self.assertEqual(guest.post('/api/setup',json=body).status_code,403)
        self.assertEqual(guest.post('/api/setup',json=body,headers={'X-CMT-Setup-Token':'guessed'}).status_code,403)
        with app.connection() as c:self.assertEqual(c.execute('SELECT count(*) FROM users').fetchone()[0],0)
        self.assertEqual(guest.post('/api/setup',json=body,headers={'X-CMT-Setup-Token':app.SETUP_TOKEN}).status_code,200)
