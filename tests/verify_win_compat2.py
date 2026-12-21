"""Verify the NEW Windows behaviors after the compatibility fix round."""
import importlib.util
import os
import subprocess
import sys
import time
import types
from pathlib import Path

SRC = str(Path(__file__).resolve().parent.parent / "server.py")

for name in ('websockets', 'mcp', 'mcp.server', 'mcp.server.fastmcp', 'mcp.types'):
    sys.modules.setdefault(name, types.ModuleType(name))
class _F:
    def __init__(self, *a, **k): pass
    def tool(self, *a, **k):
        def d(f): return f
        return d
    def run(self, *a, **k): pass
sys.modules['mcp.server.fastmcp'].FastMCP = _F
sys.modules['mcp.types'].ToolAnnotations = lambda **k: None
sys.modules['websockets'].connect = lambda *a, **k: None
sys.modules['websockets'].ConnectionClosed = Exception

spec = importlib.util.spec_from_file_location('server', SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

print('=== 1. version-agnostic origin matching ===')
REAL = ('file:///C:/Program%20Files/WindowsApps/'
        'Crystalnix.Termius_10.4.1.0_x64__0m0t0j9spf6x8/app/resources/app.asar/'
        'ui-process/src/ui-process/main.html?type=primary&id=3')
FUTURE = REAL.replace('10.4.1.0', '99.0.0')   # simulated Store update
FOREIGN = 'file:///C:/Program%20Files/WindowsApps/Other.App_1.0_x64__abc/app/main.html?type=primary'
MAC = 'file:///Applications/Termius.app/main.html?type=primary'
print('current install URL matches :', mod._origin_matches(REAL), '(expect True)')
print('future version URL matches  :', mod._origin_matches(FUTURE), '(expect True)')
print('foreign package URL matches :', mod._origin_matches(FOREIGN), '(expect False)')
print('macOS URL on win32 matches  :', mod._origin_matches(MAC), '(expect False)')
print('non-string matches          :', mod._origin_matches(None), '(expect False)')

print()
print('=== 2. LOCK_DIR default ===')
print('LOCK_DIR =', mod.LOCK_DIR)
print('under home:', str(mod.LOCK_DIR).lower().startswith(str(mod.Path.home()).lower()), '(expect True)')

print()
print('=== 3. upload deny list covers Windows Termius data dirs ===')
home = mod.Path.home()
os.environ['TERMIUS_UPLOAD_ANYWHERE'] = '1'
for rel in ['AppData/Roaming/Termius/x.db', 'AppData/Local/Termius/y.db',
            'AppData/Local/Packages/Crystalnix.Termius_0m0t0j9spf6x8/LocalCache/z.db',
            'Documents/note.txt']:
    p = (home / rel)
    try:
        mod._check_upload_source(p)
        print('ALLOWED :', rel)
    except ValueError:
        print('REFUSED :', rel)
del os.environ['TERMIUS_UPLOAD_ANYWHERE']

print()
print('=== 4. blocking shim lock: retries until released (no 10s cap) ===')
lockdir = mod.LOCK_DIR
lockdir.mkdir(exist_ok=True)
fd = mod._open_lock('verify2.lock')
mod.fcntl.flock(fd, mod.fcntl.LOCK_EX | mod.fcntl.LOCK_NB)
child = r'''
import importlib.util, sys, time, types
for n in ("websockets","mcp","mcp.server","mcp.server.fastmcp","mcp.types"):
    sys.modules.setdefault(n, types.ModuleType(n))
class F:
    def __init__(self,*a,**k): pass
    def tool(self,*a,**k):
        def d(f): return f
        return d
    def run(self,*a,**k): pass
sys.modules["mcp.server.fastmcp"].FastMCP = F
sys.modules["mcp.types"].ToolAnnotations = lambda **k: None
sys.modules["websockets"].connect = lambda *a,**k: None
sys.modules["websockets"].ConnectionClosed = Exception
spec = importlib.util.spec_from_file_location("server", r"%SRC%")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
fd = m._open_lock("verify2.lock")
t0 = time.time()
m.fcntl.flock(fd, m.fcntl.LOCK_EX)   # blocking: must wait for parent to release
print("child acquired blocking lock after %.1fs" % (time.time() - t0), flush=True)
m.fcntl.flock(fd, m.fcntl.LOCK_UN)
'''
proc = subprocess.Popen([sys.executable, '-c', child.replace('%SRC%', SRC)], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
time.sleep(3)                      # hold the lock for 3 s
mod.fcntl.flock(fd, mod.fcntl.LOCK_UN)
os.close(fd)
out, _ = proc.communicate(timeout=60)
print(out.strip())
import re as _re
m = _re.search(r'acquired blocking lock after ([0-9.]+)s', out)
print('PASS' if (m and 2.0 <= float(m.group(1)) <= 5.0) else 'CHECK OUTPUT ABOVE')

print()
print('=== 5. auto-wake defaults ===')
os.environ.pop('TERMIUS_AUTO_WAKE', None)
print('win32 default enabled:', mod._auto_wake_enabled(), '(expect False)')
os.environ['TERMIUS_AUTO_WAKE'] = '1'
print('win32 opt-in enabled :', mod._auto_wake_enabled(), '(expect True)')
os.environ.pop('TERMIUS_AUTO_WAKE', None)
