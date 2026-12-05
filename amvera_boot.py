import os, pathlib, signal, subprocess, sys, threading
data=pathlib.Path("/data/outer-rim")
data.mkdir(mode=0o700,parents=True,exist_ok=True)
os.environ["RIM_DB"]=str(data/"campaign.sqlite3")
os.umask(0o077)
if os.geteuid()==0:
    os.chown(data,10001,10001)
    if not (data/"campaign.sqlite3").exists():
        os.chmod(data,0o700)
    os.setgroups([]); os.setgid(10001); os.setuid(10001)
if not os.access(data,os.W_OK): raise RuntimeError("Persisted database directory is not writable by the application.")
os.environ["RIM_SQLITE_ROLLBACK_JOURNAL"]="1"
subprocess.run([sys.executable,"server.py","init"],check=True,timeout=45)
stop=threading.Event()
p=subprocess.Popen([sys.executable,"-m","gunicorn","--workers","1","--threads","4","--bind","0.0.0.0:8080","server:application"])
def clock():
    while not stop.wait(60):
        try: subprocess.run([sys.executable,"server.py","tick"],timeout=45,check=False)
        except subprocess.TimeoutExpired: print("Campaign clock tick timed out",flush=True)
def shutdown(*_):
    stop.set()
    if p.poll() is None: p.terminate()
signal.signal(signal.SIGTERM,shutdown);signal.signal(signal.SIGINT,shutdown)
threading.Thread(target=clock,daemon=True).start()
sys.exit(p.wait())
