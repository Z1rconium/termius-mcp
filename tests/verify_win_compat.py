import os, re, sys, subprocess, time, json, importlib.util, ctypes, ctypes.wintypes as wt
from pathlib import Path

SRC = str(Path(__file__).resolve().parent.parent / "server.py")

print('=== 1. py_compile server.py ===')
import py_compile
py_compile.compile(SRC, doraise=True)
print('py_compile OK')

print()
print('=== 2. import server (unified) with mcp/websockets stubbed ===')
# Stub heavy deps so we can import the module and exercise its Windows-specific parts.
import types
for name in ('websockets', 'mcp', 'mcp.server', 'mcp.server.fastmcp', 'mcp.types'):
    if name not in sys.modules:
        sys.modules[name] = types.ModuleType(name)
class _FakeMCP:
    def __init__(self, *a, **k): pass
    def tool(self, *a, **k):
        def deco(f): return f
        return deco
    def run(self, *a, **k): pass
sys.modules['mcp.server.fastmcp'].FastMCP = _FakeMCP
class _FakeAnn:
    def __init__(self, **k): pass
sys.modules['mcp.types'].ToolAnnotations = _FakeAnn
sys.modules['websockets'].connect = lambda *a, **k: None
sys.modules['websockets'].ConnectionClosed = Exception

spec = importlib.util.spec_from_file_location('server', SRC)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print('import OK; fcntl shim in use:', type(mod.fcntl).__name__)

print()
print('=== 3. TERMIUS_ORIGIN / TERMIUS_APP on this machine ===')
print('TERMIUS_ORIGIN =', mod.TERMIUS_ORIGIN)
print('TERMIUS_APP    =', mod.TERMIUS_APP)
if mod.TERMIUS_APP is None:
    # Windows without TERMIUS_EXE: the package directory is matched
    # version-agnostically at runtime, so there is no fixed app path.
    import glob
    pkgs = glob.glob(r'C:\Program Files\WindowsApps\Crystalnix.Termius_*')
    print('TERMIUS_APP    = None (dynamic); installed packages:', len(pkgs))
    print('newest package  =', sorted(pkgs)[-1] if pkgs else '(none found)')
else:
    print('TERMIUS_APP.exists() =', mod.TERMIUS_APP.exists())

print()
print('=== 4. LOCK_DIR ===')
print('LOCK_DIR =', mod.LOCK_DIR)

print()
print('=== 5. _alive() ===')
print('_alive(os.getpid()) =', mod._alive(os.getpid()), '(expect True)')
print('_alive(999999) =', mod._alive(999999), '(expect False)')
print('_alive(0) =', mod._alive(0), '(expect False)')
# a dead pid: start and wait a child
p = subprocess.Popen([sys.executable, '-c', 'pass'])
p.wait()
time.sleep(0.2)
print('_alive(dead child pid %d) =' % p.pid, mod._alive(p.pid), '(expect False)')

print()
print('=== 6. fcntl shim: same-process lock/unlock ===')
lockdir = mod.LOCK_DIR
lockdir.mkdir(exist_ok=True)
fd = mod._open_lock('verify.lock')
mod.fcntl.flock(fd, mod.fcntl.LOCK_EX | mod.fcntl.LOCK_NB)
print('acquired NB lock OK')
# second fd in same process must fail (like flock on a new open description)
fd2 = mod._open_lock('verify.lock')
try:
    mod.fcntl.flock(fd2, mod.fcntl.LOCK_EX | mod.fcntl.LOCK_NB)
    print('BUG: second handle acquired the same lock (no mutual exclusion!)')
except BlockingIOError:
    print('second handle correctly refused (BlockingIOError)')
mod.fcntl.flock(fd, mod.fcntl.LOCK_UN)
mod.fcntl.flock(fd2, mod.fcntl.LOCK_EX | mod.fcntl.LOCK_NB)
print('after unlock, second handle acquired OK')
mod.fcntl.flock(fd2, mod.fcntl.LOCK_UN)
os.close(fd); os.close(fd2)

print()
print('=== 7. fcntl shim: cross-process contention ===')
# The blocking shim lock retries until it acquires (no 10 s LK_LOCK cap), so the
# parent must release while the child waits: hold for 3 s, then let go.
child_code = r'''
import importlib.util, sys, time, types
for name in ("websockets","mcp","mcp.server","mcp.server.fastmcp","mcp.types"):
    sys.modules.setdefault(name, types.ModuleType(name))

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
fd = m._open_lock("verify.lock")
t0 = time.time()
try:
    m.fcntl.flock(fd, m.fcntl.LOCK_EX | m.fcntl.LOCK_NB)
    print("child acquired immediately (BUG: parent holds it)", flush=True)
except BlockingIOError:
    print("child refused while parent holds lock: OK (%.2fs)" % (time.time()-t0), flush=True)
t0 = time.time()
m.fcntl.flock(fd, m.fcntl.LOCK_EX)   # blocking: waits for the parent to release
print("child blocking acquire succeeded after %.2fs" % (time.time()-t0), flush=True)
m.fcntl.flock(fd, m.fcntl.LOCK_UN)
'''
fd = mod._open_lock('verify.lock')
mod.fcntl.flock(fd, mod.fcntl.LOCK_EX | mod.fcntl.LOCK_NB)
print('parent holds verify.lock; spawning child...')
proc = subprocess.Popen([sys.executable, '-c', child_code.replace('%SRC%', SRC)], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True)
time.sleep(3)                      # hold the lock for 3 s, then release
mod.fcntl.flock(fd, mod.fcntl.LOCK_UN)
os.close(fd)
out, _ = proc.communicate(timeout=60)
print(out.strip())
m = re.search(r'blocking acquire succeeded after ([0-9.]+)s', out)
ok = (m and 2.0 <= float(m.group(1)) <= 5.0
      and 'refused while parent holds lock: OK' in out and 'BUG' not in out)
print('PASS' if ok else 'CHECK OUTPUT ABOVE')

print()
print('=== 8. _read_json / _write_json roundtrip ===')
p = mod.LOCK_DIR / 'verify.json'
mod._write_json(p, {'a': 1})
print('roundtrip:', mod._read_json(p))
p.unlink()

print()
print('=== 9. _upload_roots pathsep behavior ===')
os.environ['TERMIUS_UPLOAD_ROOTS'] = os.pathsep.join([str(mod.Path.home() / 'Uploads'), str(mod.Path.home() / 'data')])
try:
    print('roots:', mod._upload_roots())
except Exception as e:
    print('ERROR:', e)
del os.environ['TERMIUS_UPLOAD_ROOTS']

print()
print('=== 10. _check_upload_source on Windows paths ===')
home = mod.Path.home()
os.environ['TERMIUS_UPLOAD_ANYWHERE'] = '1'
print('home =', home)
for candidate in [str(home / '.ssh' / 'id_rsa'), str(home / 'AppData' / 'Roaming' / 'Termius' / 'x.db'), str(home / 'Documents' / 'note.txt')]:
    try:
        mod._check_upload_source(mod.Path(candidate).resolve())
        print('ALLOWED   :', candidate)
    except ValueError as e:
        print('REFUSED   :', candidate, '->', str(e)[:80])
del os.environ['TERMIUS_UPLOAD_ANYWHERE']
