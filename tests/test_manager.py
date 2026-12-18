import contextlib
import hashlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

SOURCE=Path(__file__).resolve().parents[1]/'install-codex-manager.py'
SPEC=importlib.util.spec_from_file_location('manager',SOURCE)
m=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(m)

class ManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.home=self.root/'home'; self.home.mkdir(mode=0o700)
        self.bin=self.home/'.local/bin'; self.bin.mkdir(parents=True)
        self.state=self.home/'.local/state/codex-manager'
        self.profiles={n:self.home/d for n,d in [('primary','.codex'),('secondary','.codex-secondary')]}
        for n,p in self.profiles.items():
            p.mkdir(mode=0o700); (p/'auth.json').write_text('FAKE-'+n); (p/'auth.json').chmod(0o600)
        self.log=self.root/'calls'; exe=self.bin/'codex'
        exe.write_text('#!/bin/sh\nprintf "%s\\n" "$CODEX_HOME" "$OPENAI_API_KEY" "$@" > "$MOCK_LOG"\n'); exe.chmod(0o700)
        self.env=patch.dict(os.environ,{'PATH':str(self.bin)+':'+os.environ['PATH'],'MOCK_LOG':str(self.log),'OPENAI_API_KEY':'fake-env-key'})
        self.env.start(); self.addCleanup(self.env.stop)
        self.props=patch.multiple(m,HOME=self.home,BIN=self.bin,STATE=self.state,PROFILES=dict(self.profiles),DEFAULT_PROFILES=dict(self.profiles))
        self.props.start(); self.addCleanup(self.props.stop)
        self.out=contextlib.redirect_stdout(io.StringIO()); self.out.__enter__(); self.addCleanup(self.out.__exit__,None,None,None)
        self.orig={p:(p/'auth.json').read_bytes() for p in self.profiles.values()}
    def assert_auth_unchanged(self):
        for p,b in self.orig.items(): self.assertEqual((p/'auth.json').read_bytes(),b)
    def test_routing_and_env(self):
        m.codex_run('primary',['resume']); self.assertEqual(self.log.read_text().splitlines(),[str(self.profiles['primary']),'','resume'])
        m.codex_run('secondary',['resume','--last']); self.assertEqual(self.log.read_text().splitlines(),[str(self.profiles['secondary']),'','-c','cli_auth_credentials_store="file"','resume','--last']); self.assert_auth_unchanged()
    def test_login_cancel(self):
        with patch.object(m,'ask',return_value=''): m.codex_run('primary',['logout'])
        self.assertFalse(self.log.exists()); self.assert_auth_unchanged()
    def test_override_block(self):
        with self.assertRaises(m.Problem): m.codex_run('secondary',['-c','cli_auth_credentials_store="keyring"'])
        self.assertFalse(self.log.exists())
    def test_overlap(self):
        m.PROFILES['other']=self.profiles['primary']
        with self.assertRaises(m.Problem): m.profile_ready('primary')
    def test_hardlinked_auth(self):
        p=self.profiles['secondary']/'auth.json'; p.unlink(); os.link(self.profiles['primary']/'auth.json',p)
        with self.assertRaises(m.Problem): m.profile_ready('secondary')
    def test_missing_secondary_does_not_login(self):
        (self.profiles['secondary']/'auth.json').unlink()
        with self.assertRaises(m.Problem): m.codex_run('secondary',[])
        self.assertFalse(self.log.exists())
    def test_adopt_and_binding(self):
        p=self.home/'existing'; p.mkdir(mode=0o700); repo=self.root/'project'; repo.mkdir()
        with patch.object(m,'yes',return_value=True):
            m.adopt('client',str(p))
            with patch.object(m,'project',return_value=repo): m.bind('client')
        self.assertEqual(m.binding(repo),'client'); self.assertEqual(m.PROFILES['client'],p); self.assertEqual(list(p.iterdir()),[]); self.assert_auth_unchanged()
    def test_install_upgrade_cancel_and_preserve(self):
        old=self.root/'v3.py'; old.write_bytes(subprocess.check_output(['git','-C',str(SOURCE.parent),'show','prototype-v3.0.0:install-codex-manager.py'])); target=self.bin/'codex-manager'; shutil.copyfile(old,target); target.chmod(0o700)
        (self.home/'.bashrc').write_text('# custom\n')
        unknown=self.home/'codex-manager-v2.sh'; unknown.write_text('not ours')
        with patch.object(m,'yes',return_value=False): m.install()
        self.assertEqual(target.read_bytes(),old.read_bytes()); self.assertEqual((self.home/'.bashrc').read_text(),'# custom\n')
        with patch.object(m,'yes',return_value=True): m.install(); m.install()
        self.assertEqual(target.read_bytes(),SOURCE.read_bytes()); self.assertTrue(unknown.exists()); self.assertTrue((self.bin/'codex2').is_symlink()); self.assertEqual((self.home/'.bashrc').read_text().count(m.BEGIN),1); self.assert_auth_unchanged()
    def test_atomic_update_rollback(self):
        old=SOURCE.read_bytes().replace(b"VERSION = '0.2.0'",b"VERSION = '0.1.0'",1); new=SOURCE.read_bytes()
        target=self.bin/'codex-manager'; target.write_bytes(old); target.chmod(0o700)
        m.replace_installed(new,old); self.assertEqual(target.read_bytes(),new)
        with patch.object(m,'ask',side_effect=['1','ROLLBACK 0.1.0']): m.rollback()
        self.assertEqual(target.read_bytes(),old); self.assert_auth_unchanged()
    def test_doctor_no_native_call(self):
        m.doctor(); self.assertFalse(self.log.exists()); self.assert_auth_unchanged()
    def test_checkpoint_git_changes(self):
        r=self.root/'repo'; r.mkdir(); subprocess.run(['git','init','-q',str(r)],check=True)
        (r/'a').write_text('a'); subprocess.run(['git','-C',str(r),'add','a'],check=True)
        subprocess.run(['git','-C',str(r),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','init'],check=True)
        before=m.fingerprint(r); (r/'a').write_text('b'); after=m.fingerprint(r)
        self.assertEqual(before['kind'],'git'); self.assertNotEqual(before['digest'],after['digest'])
    def test_update_fetch_local_fixture(self):
        repo=self.root/'release'; repo.mkdir(); subprocess.run(['git','init','-q',str(repo)],check=True)
        candidate=SOURCE.read_bytes(); (repo/'install-codex-manager.py').write_bytes(candidate)
        subprocess.run(['git','-C',str(repo),'add','.'],check=True); subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','release'],check=True); subprocess.run(['git','-C',str(repo),'tag','v0.2.0'],check=True)
        old=candidate.replace(b"VERSION = '0.2.0'",b"VERSION = '0.1.0'",1); target=self.bin/'codex-manager'; target.write_bytes(old); target.chmod(0o700)
        def git_fixture(*args,cwd=None):
            args=[str(repo) if x==m.UPDATE_REPOSITORY else x for x in args]
            return subprocess.check_output(['git','-c','protocol.file.allow=always',*args],cwd=cwd,stderr=subprocess.DEVNULL)
        with patch.object(m,'release_git',side_effect=git_fixture),patch.object(m,'ask',return_value=''): m.update()
        self.assertEqual(target.read_bytes(),old)
        with patch.object(m,'release_git',side_effect=git_fixture),patch.object(m,'ask',return_value='UPDATE 0.2.0'): m.update()
        self.assertEqual(target.read_bytes(),candidate); self.assert_auth_unchanged()

    def test_exact_bootstrap_upgrade(self):
        baseline=subprocess.check_output(['git','-C',str(SOURCE.parent),'show','v0.1.0:install-codex-manager.py'])
        tmp=self.root/'bootstrap.py'; tmp.write_bytes(baseline)
        spec=importlib.util.spec_from_file_location('bootstrap_fixture',tmp); b=importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
        target=self.bin/'codex-manager'; target.write_bytes(baseline); target.chmod(0o700)
        repo=self.root/'release'; repo.mkdir(); subprocess.run(['git','init','-q',str(repo)],check=True)
        (repo/'install-codex-manager.py').write_bytes(SOURCE.read_bytes())
        subprocess.run(['git','-C',str(repo),'add','.'],check=True)
        subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','release'],check=True)
        subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','tag','-a','v0.2.0','-m','release'],check=True)
        def git_fixture(*args,cwd=None):
            args=[str(repo) if x==b.UPDATE_REPOSITORY else x for x in args]
            return subprocess.check_output(['git','-c','protocol.file.allow=always',*args],cwd=cwd,stderr=subprocess.DEVNULL)
        with patch.multiple(b,HOME=self.home,BIN=self.bin,STATE=self.state),patch.object(b,'release_git',side_effect=git_fixture),patch.object(b,'ask',return_value='UPDATE 0.2.0'):
            b.update()
        self.assertEqual(target.read_bytes(),SOURCE.read_bytes()); self.assert_auth_unchanged()
        with patch.object(m,'ask',side_effect=['1','ROLLBACK 0.1.0']): m.rollback()
        self.assertEqual(target.read_bytes(),baseline); self.assert_auth_unchanged()

if __name__=='__main__': unittest.main()
