import hashlib,json,os,secrets,stat,subprocess,tempfile
import pwd
from pathlib import Path
os.umask(0o077)
secret=secrets.token_bytes(64);env={'PATH':'/usr/bin:/usr/sbin:/bin:/sbin','LANG':'C.UTF-8'}
name='mt5-credential-check'
with tempfile.TemporaryDirectory(prefix='mt5-credential-check-',dir='/run') as temp:
 path=Path(temp)/'fixture.cred'
 enc=subprocess.run(['systemd-creds','encrypt','--with-key=host','--name='+name,'-','-'],input=secret,capture_output=True,env=env,check=True)
 path.write_bytes(enc.stdout);path.chmod(0o600)
 code="import hashlib,json,os,stat;from pathlib import Path;p=Path(os.environ['CREDENTIALS_DIRECTORY'])/'mt5-credential-check';print(json.dumps({'uid':os.getuid(),'mode':oct(stat.S_IMODE(p.stat().st_mode)),'directory_mode':oct(stat.S_IMODE(p.parent.stat().st_mode)),'read_only_mount':bool(os.statvfs(p.parent).f_flag & os.ST_RDONLY),'digest':hashlib.sha256(p.read_bytes()).hexdigest()}))"
 prefix=['systemd-run','--quiet','--wait','--pipe','--collect','--service-type=exec','--property=User=linux-mt5','--property=Group=linux-mt5','--property=LimitCORE=0','--property=UMask=0077','--property=NoNewPrivileges=yes','--property=RuntimeMaxSec=20']
 result=subprocess.run(prefix+['--property=LoadCredentialEncrypted='+name+':'+str(path),'/usr/bin/python3','-c',code],capture_output=True,text=True,env=env,timeout=30)
 assert result.returncode==0,'credential delivery failed'
 observed=json.loads(result.stdout);matched=observed.pop('digest')==hashlib.sha256(secret).hexdigest();assert matched and observed['uid']==pwd.getpwnam('linux-mt5').pw_uid
 # A wrong credential identity must be rejected before the service payload runs.
 wrong=subprocess.run(prefix+['--property=LoadCredentialEncrypted=wrong-account:'+str(path),'/usr/bin/true'],capture_output=True,text=True,env=env,timeout=30)
 assert wrong.returncode!=0,'credential name binding was not enforced'
 peer=Path(temp)/'peer.cred'
 peer_value=secrets.token_bytes(64)
 peer_enc=subprocess.run(['systemd-creds','encrypt','--with-key=host','--name=mt5-peer-check','-','-'],input=peer_value,capture_output=True,env=env,check=True)
 peer.write_bytes(peer_enc.stdout);peer.chmod(0o600);peer_before=hashlib.sha256(peer.read_bytes()).digest()
 updated=subprocess.run(['systemd-creds','encrypt','--with-key=host','--name='+name,'-','-'],input=secrets.token_bytes(64),capture_output=True,env=env,check=True)
 path.write_bytes(updated.stdout)
 assert hashlib.sha256(peer.read_bytes()).digest()==peer_before
 report={'independent_ciphertext_update':True,'fixture_only':True,'real_passwords_used':False,'encrypt_decrypt_matched':matched,'delivery':observed,'wrong_name_rejected':True,'host_key_mode':oct(stat.S_IMODE(Path('/var/lib/systemd/credential.secret').stat().st_mode)),'temporary_fixture_removed':True}
print(json.dumps(report,indent=2))
