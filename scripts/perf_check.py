import json, subprocess, time, urllib.request, base64, sys, websocket

PORT = 9333
proc = subprocess.Popen(["google-chrome","--headless=new","--no-sandbox","--disable-gpu","--remote-debugging-port=%d"%PORT,"--remote-allow-origins=*","--user-data-dir=/tmp/cdp-prof","about:blank"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
time.sleep(3)
tabs = json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json"))
ws = websocket.create_connection([t for t in tabs if t["type"]=="page"][0]["webSocketDebuggerUrl"], timeout=30)
_id = 0
ERRS=[]
def call(method, **params):
    global _id; _id += 1
    ws.send(json.dumps({"id":_id,"method":method,"params":params}))
    while True:
        msg = json.loads(ws.recv())
        m = msg.get("method","")
        if m == "Runtime.exceptionThrown":
            d = msg["params"]["exceptionDetails"]; ERRS.append("EXC: "+(d.get("exception",{}).get("description") or d.get("text","")))
        elif m == "Runtime.consoleAPICalled" and msg["params"]["type"] in ("error","warning"):
            ERRS.append("CONSOLE: "+" ".join(str(a.get("value",a.get("description",""))) for a in msg["params"]["args"])[:300])
        elif m == "Log.entryAdded" and msg["params"]["entry"]["level"] in ("error",):
            ERRS.append("LOG: "+msg["params"]["entry"]["text"][:200]+" "+msg["params"]["entry"].get("url",""))
        if msg.get("id") == _id: return msg.get("result", {})
def ev(expr):
    r = call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
    return r.get("result",{}).get("value")
def shot(name):
    d = call("Page.captureScreenshot", format="png")["data"]
    open(name,"wb").write(base64.b64decode(d))

call("Page.enable")
call("Emulation.setDeviceMetricsOverride", width=390, height=844, deviceScaleFactor=2, mobile=True)
call("Emulation.setTouchEmulationEnabled", enabled=True)
call("Network.enable")
call("Runtime.enable")
call("Log.enable")
call("Network.setExtraHTTPHeaders", headers={})
call("Network.setBlockedURLs", urls=["*telegram.org/js/*","*fonts.googleapis.com*","*fonts.gstatic.com*"])
tab = sys.argv[1] if len(sys.argv)>1 else "home"
call("Page.navigate", url="http://127.0.0.1:8092/")
time.sleep(7)
idx={"home":0,"locations":1,"tickets":2,"profile":3}[tab]
ev(f"document.querySelectorAll('.tabbar button')[{idx}].click()")
time.sleep(2.5)

print("DOM:", ev("""JSON.stringify({main:!!document.querySelector('main'),tabbar:!!document.querySelector('.tabbar'),mainH:document.querySelector('main')?document.querySelector('main').getBoundingClientRect().height:0,bodyH:document.body.scrollHeight,docH:document.documentElement.scrollHeight,htmlOverflow:getComputedStyle(document.documentElement).overflowY,bodyOverflow:getComputedStyle(document.body).overflowY,text:document.body.innerText.slice(0,80)})"""))
H = ev("document.documentElement.scrollHeight")
V = ev("window.innerHeight")
print("tab:",tab,"| высота страницы:",H,"| окно:",V)
shot(f"fix_{tab}_top.png")

# скроллим вниз по шагам и меряем кадры
ev("""window.__frames=[];let last=performance.now();
(function loop(t){window.__frames.push(t-last);last=t;requestAnimationFrame(loop)})(last)""")
steps = 24
for i in range(steps):
    ev(f"window.scrollTo(0,{int((H-V)*(i+1)/steps)})")
    time.sleep(0.05)
time.sleep(0.6)
fr = ev("window.__frames") or []
fr = [f for f in fr if f>0]
long = [f for f in fr if f>33]
print("кадров:",len(fr),"| средний кадр: %.1f мс"%(sum(fr)/max(1,len(fr))),"| >33мс:",len(long),"| худший: %.0f мс"%max(fr or [0]))

y = ev("window.scrollY"); mx = ev("document.documentElement.scrollHeight - window.innerHeight")
print("доскроллил до:",y,"из",mx)
shot(f"fix_{tab}_bottom.png")

# последний видимый элемент vs верх панели
info = ev("""(()=>{const bar=document.querySelector('.tabbar');const bt=bar?bar.getBoundingClientRect().top:innerHeight;
const els=[...document.querySelectorAll('main *')].filter(e=>e.children.length===0&&e.textContent.trim());
const last=els.map(e=>e.getBoundingClientRect()).filter(r=>r.height>0&&r.top<innerHeight).sort((a,b)=>b.bottom-a.bottom)[0];
return {barTop:bt,lastBottom:last?last.bottom:null}})()""")
print("верх панели:",info["barTop"],"| низ последнего текста:",info["lastBottom"], "| не перекрыт:", info["lastBottom"] is None or info["lastBottom"] <= info["barTop"]+1)
print("ОШИБКИ:",ERRS[:6])
proc.terminate()
