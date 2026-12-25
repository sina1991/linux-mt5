"""Local read-only per-account RPC. No credentials in protocol."""
import pwd
import json,socket,struct,stat
from pathlib import Path
from profiles import require

def call(role,action):
    require(role in ('personal','prop'),'UNKNOWN_ROLE')
    require(action in ('status','audit','exposure','snapshot','health'),'READ_ONLY_OPERATION_REQUIRED')
    path=Path('/run/linux-mt5-account-'+role)/'control.sock'
    s=path.stat();require(stat.S_ISSOCK(s.st_mode) and s.st_uid==pwd.getpwnam('linux-mt5').pw_uid and stat.S_IMODE(s.st_mode)==0o600,'UNSAFE_ACCOUNT_SOCKET')
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(12);conn.connect(str(path))
        _,uid,_=struct.unpack('3i',conn.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
        require(uid==pwd.getpwnam('linux-mt5').pw_uid,'UNSAFE_ACCOUNT_SERVICE')
        conn.sendall((json.dumps({'action':action})+'\n').encode())
        with conn.makefile('rb') as stream:line=stream.readline(65537)
        require(len(line)<=65536 and line.endswith(b'\n'),'ACCOUNT_RPC_PROTOCOL')
        value=json.loads(line);require(isinstance(value,dict),'ACCOUNT_RPC_PROTOCOL')
        return value
