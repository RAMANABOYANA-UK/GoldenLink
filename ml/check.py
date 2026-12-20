"""Use a temporary loopback server with isolated in-memory resources."""
import os,subprocess,socket,sys,time,requests
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=str(s.getsockname()[1])
base="http://127.0.0.1:"+port
server=subprocess.Popen([sys.executable,"-B","-m","uvicorn","app:app","--port",port,"--log-level","error"])
try:
    for i in range(50):
        try:
            if requests.get(base+"/state", timeout=1).ok: break
        except requests.ConnectionError: time.sleep(.2)
    subprocess.run(["node","ml/browser.cjs"],env=dict(os.environ,BASE=base),check=True)
finally:
    server.terminate()
    server.wait()
