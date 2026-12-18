import contextlib
import hashlib
import importlib.util
import io
import json
import uuid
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
        old=SOURCE.read_bytes().replace(b"VERSION = '0.3.0'",b"VERSION = '0.1.0'",1); new=SOURCE.read_bytes()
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
        subprocess.run(['git','-C',str(repo),'add','.'],check=True); subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','release'],check=True); subprocess.run(['git','-C',str(repo),'tag','v0.3.0'],check=True)
        old=candidate.replace(b"VERSION = '0.3.0'",b"VERSION = '0.1.0'",1); target=self.bin/'codex-manager'; target.write_bytes(old); target.chmod(0o700)
        def git_fixture(*args,cwd=None):
            args=[str(repo) if x==m.UPDATE_REPOSITORY else x for x in args]
            return subprocess.check_output(['git','-c','protocol.file.allow=always',*args],cwd=cwd,stderr=subprocess.DEVNULL)
        with patch.object(m,'release_git',side_effect=git_fixture),patch.object(m,'ask',return_value=''): m.update()
        self.assertEqual(target.read_bytes(),old)
        with patch.object(m,'release_git',side_effect=git_fixture),patch.object(m,'ask',return_value='UPDATE 0.3.0'): m.update()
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
        subprocess.run(['git','-C',str(repo),'-c','user.name=Test','-c','user.email=test@example.invalid','tag','-a','v0.3.0','-m','release'],check=True)
        def git_fixture(*args,cwd=None):
            args=[str(repo) if x==b.UPDATE_REPOSITORY else x for x in args]
            return subprocess.check_output(['git','-c','protocol.file.allow=always',*args],cwd=cwd,stderr=subprocess.DEVNULL)
        with patch.multiple(b,HOME=self.home,BIN=self.bin,STATE=self.state),patch.object(b,'release_git',side_effect=git_fixture),patch.object(b,'ask',return_value='UPDATE 0.3.0'):
            b.update()
        self.assertEqual(target.read_bytes(),SOURCE.read_bytes()); self.assert_auth_unchanged()
        with patch.object(m,'ask',side_effect=['1','ROLLBACK 0.1.0']): m.rollback()
        self.assertEqual(target.read_bytes(),baseline); self.assert_auth_unchanged()

    def test_exact_v02_upgrade_preserves_local_state(self):
        baseline=subprocess.check_output(['git','-C',str(SOURCE.parent),'show','v0.2.0:install-codex-manager.py'])
        target=self.bin/'codex-manager'; target.write_bytes(baseline); target.chmod(0o700)
        self.state.mkdir(parents=True,mode=0o700); existing=self.state/'existing-data'; existing.write_text('keep')
        m.replace_installed(SOURCE.read_bytes(),baseline)
        self.assertEqual(target.read_bytes(),SOURCE.read_bytes()); self.assertEqual(existing.read_text(),'keep')
        self.assert_auth_unchanged()
        with patch.object(m,'ask',side_effect=['1','ROLLBACK 0.2.0']): m.rollback()
        self.assertEqual(target.read_bytes(),baseline); self.assert_auth_unchanged()

    def make_rollout(self, project, profile='primary', area='sessions', records=None):
        home=self.profiles[profile]; folder=home/area/'2026'/'12'/'17'; folder.mkdir(parents=True,exist_ok=True)
        ident=str(uuid.uuid4()); path=folder/('rollout-'+ident+'.jsonl')
        rows=[{'type':'session_meta','payload':{'id':ident,'cwd':str(project),'creator_account_id':'DO-NOT-EXPORT'}}]
        rows+=records if records is not None else [
            {'type':'event_msg','payload':{'type':'user_message','message':'Fix the test'}},
            {'type':'response_item','payload':{'type':'message','role':'user','content':[{'type':'input_text','text':'DUPLICATE'}]}},
            {'type':'event_msg','payload':{'type':'agent_message','message':'Fixed; test passed. ghp_12345678901234567890'}},
            {'type':'response_item','payload':{'type':'reasoning','summary':'HIDDEN'}},
            {'type':'response_item','payload':{'type':'function_call_output','output':'TOOL-SECRET'}},
        ]
        path.write_text(''.join(json.dumps(row)+'\n' for row in rows)); path.chmod(0o600)
        return path,ident

    def test_offline_recovery_preserves_profiles_and_excludes_other_projects(self):
        project=self.root/'project'; project.mkdir(); other=self.root/'other'; other.mkdir()
        source,ident=self.make_rollout(project); old=source.read_bytes()
        self.make_rollout(other); self.make_rollout(project,profile='secondary')
        with patch.object(m,'yes',side_effect=[True,True]),patch.object(m,'ask',return_value='1'):
            m.offline_recovery(project,'primary')
        archives=list((self.state/'recovery').rglob('*.md')); self.assertEqual(len(archives),1)
        self.assertEqual(archives[0].stat().st_mode&0o777,0o600)
        text=archives[0].read_text(); self.assertIn(ident,text); self.assertIn('Fix the test',text); self.assertIn('Fixed; test passed.',text)
        for forbidden in ('DO-NOT-EXPORT','DUPLICATE','HIDDEN','TOOL-SECRET','ghp_12345678901234567890'): self.assertNotIn(forbidden,text)
        self.assertIn('[REDACTED:',text); self.assertEqual(source.read_bytes(),old)
        self.assertFalse(self.log.exists()); self.assert_auth_unchanged(); self.assertEqual(m.history(project),[])

    def test_offline_cancel_and_archived(self):
        project=self.root/'project'; project.mkdir(); self.make_rollout(project,area='archived_sessions')
        with patch.object(m,'yes',return_value=False): m.offline_recovery(project,'primary')
        self.assertFalse(self.state.exists())
        with patch.object(m,'yes',side_effect=[True,False]),patch.object(m,'ask',return_value='1'): m.offline_recovery(project,'primary')
        self.assertFalse(self.state.exists()); self.assertFalse(self.log.exists())

    def test_offline_bad_records_and_oversized_lines(self):
        project=self.root/'project'; project.mkdir(); source,_=self.make_rollout(project)
        with source.open('ab') as f:
            f.write(b'{bad}\n'); f.write(b'x'*(m.RECOVERY_LINE_LIMIT+500)+b'\n'); f.write(b'{"type":"event_msg"')
        rows,_,_=m.discover_rollouts(self.profiles['primary'],project)
        text,count,partial=m.recover_text(self.profiles['primary'],rows[0],project)
        self.assertTrue(partial); self.assertEqual(count,2); self.assertIn('Malformed/partial records skipped: 3',text)

    def test_offline_refuses_symlink_hardlink_and_changed_metadata(self):
        project=self.root/'project'; project.mkdir(); other=self.root/'other'; other.mkdir()
        source,_=self.make_rollout(project); home=self.profiles['primary']
        alias=source.parent/'rollout-link.jsonl'; alias.symlink_to(source)
        rows,skipped,_=m.discover_rollouts(home,project); self.assertEqual(len(rows),1); self.assertEqual(skipped,1)
        alias.unlink(); os.link(source,alias)
        rows,skipped,_=m.discover_rollouts(home,project); self.assertEqual(rows,[]); self.assertEqual(skipped,2)
        alias.unlink(); rows,_,_=m.discover_rollouts(home,project)
        source.write_text(source.read_text().replace(str(project),str(other)))
        with self.assertRaises(m.Problem): m.recover_text(home,rows[0],project)

    def test_offline_nested_repository_excluded(self):
        project=self.root/'project'; project.mkdir(); nested=project/'nested'; nested.mkdir(); sub=project/'sub'; sub.mkdir()
        for r in (project,nested): subprocess.run(['git','init','-q',str(r)],check=True)
        self.make_rollout(nested); self.make_rollout(sub)
        rows,_,_=m.discover_rollouts(self.profiles['primary'],project); self.assertEqual(len(rows),1); self.assertEqual(rows[0]['meta']['cwd'],str(sub))

    def test_offline_no_codex_binary_required(self):
        project=self.root/'project'; project.mkdir(); self.make_rollout(project)
        with patch.object(m,'require_codex',side_effect=AssertionError('must not launch Codex')),patch.object(m,'yes',side_effect=[True,True]),patch.object(m,'ask',return_value='1'):
            m.offline_recovery(project,'primary')
        self.assertFalse(self.log.exists()); self.assert_auth_unchanged()

if __name__=='__main__': unittest.main()
