"""macOS setup after installing the pinned CLI in the dedicated directory."""
import json,os,plistlib,secrets,shutil,sys,subprocess
from pathlib import Path
from bridge import ROOT,MODELS
os.umask(0o077)
h=Path.home()
buyer=ROOT/"node_modules/.bin/antseed"
assert buyer.exists()
home=ROOT/"home"
cfg=home/".antseed/config.json"
cfg.parent.mkdir(parents=True,exist_ok=True)
cfg.write_text(json.dumps({"buyer":{"autoSweep":False,"routingPreferences":{"preferFreePeers":True},
 "maxPricing":{"defaults":{k+"UsdPerMillion":0 for k in ("input","cachedInput","output")}}}}))
token=ROOT/"token"
if not token.exists(): token.write_text(secrets.token_hex(32))
pi=h/".pi/agent/models.json"
pi.parent.mkdir(parents=True,exist_ok=True)
data=json.loads(pi.read_text()) if pi.exists() else {}
providers=data.setdefault("providers",{})
if "antseed" in providers and providers["antseed"].get("baseUrl")!="http://localhost:18379/v1": raise SystemExit("Existing provider conflict")
if pi.exists() and not (ROOT/"models.before.json").exists(): shutil.copyfile(pi,ROOT/"models.before.json")
providers["antseed"]=dict(baseUrl="http://localhost:18379/v1",api="openai-completions",apiKey=token.read_text().strip(),
 models=[dict(id=m,name="Antseed public · "+m,reasoning=False,input=["text"],contextWindow=32768,maxTokens=2048,
 cost=dict(input=0,output=0,cacheRead=0,cacheWrite=0)) for m in MODELS])
tmp=pi.with_suffix(".antseed.tmp")
tmp.write_text(json.dumps(data,indent=2)+"\n");tmp.replace(pi)
domain="gui/"+str(os.getuid())
for name,args in [("buyer",[shutil.which("node"),str(buyer),"buyer","start","--port","18377","--max-input-usd-per-million","0","--max-output-usd-per-million","0"]),("bridge",[sys.executable,str(Path(__file__).with_name("bridge.py").resolve())])]:
    label="local.antseed.free."+name
    path=h/"Library/LaunchAgents"/(label+".plist")
    path.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(["launchctl","bootout",domain+"/"+label],stderr=subprocess.DEVNULL)
    path.write_bytes(plistlib.dumps(dict(Label=label,ProgramArguments=args,WorkingDirectory=str(ROOT),
      EnvironmentVariables=dict(HOME=str(home if name=="buyer" else h),PATH=str(Path(shutil.which("node")).parent)+":/usr/bin:/bin"),
      KeepAlive=True,ThrottleInterval=30,StandardErrorPath=str(ROOT/(name+".log")))))
    subprocess.run(["launchctl","bootstrap",domain,str(path)],check=True)
