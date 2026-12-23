"""One public brief per request. No forwarding of Pi context, tool definitions or credentials."""
import json, re, secrets, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

ROOT = Path.home()/".local/share/antseed-free"
MODELS = ("glm-5.3-flash", "glm-5.3", "glm-5.4", "glm-5.4-flash",
          "glm-5.3-flash-abliterated", "glm-5.3-abliterated", "glm-5.4-abliterated",
          "glm-5.4-flash-abliterated", "deepseek-v4.1-flash-0731", "deepseek-v4.1-flash-1214")
BASE = "http://localhost:18377/v1/"
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args): return None

def request(path, body=None, peer=None):
    headers={"Content-Type":"application/json"}
    if peer: headers["x-antseed-pin-peer"]=peer
    req=Request(BASE+path, json.dumps(body).encode() if body else None, headers)
    with build_opener(ProxyHandler({}),NoRedirect).open(req,timeout=60) as res:
        return json.loads(res.read(16000000))

def offers(rows):
    found={}
    for row in rows:
        model=row["id"]
        if model not in MODELS or row.get("type")!="text": continue
        for p in row["peers"]:
            if (p.get("serviceId")==model and p.get("protocol")=="openai-chat-completions"
                and re.fullmatch("[a-f0-9]{40}",p.get("peerId",""))
                and p.get("effectiveReputationScore",0)>=60
                and all(type(p.get(k)) in (float,int) and p[k]==0 for k in
                        ("inputUsdPerMillion","outputUsdPerMillion","cachedInputUsdPerMillion"))):
                found.setdefault(model,[]).append(p)
    return found

def brief(messages):
    users=[m for m in messages if m["role"]=="user"]
    if len(users)!=1 or any(m["role"] not in ("system","developer","user") for m in messages): raise ValueError
    s=users[0]["content"]
    if isinstance(s,list):
        if len(s)!=1 or s[0]["type"]!="text": raise ValueError
        s=s[0]["text"]
    if s.count("<public-task>")!=1 or s.count("</public-task>")!=1: raise ValueError
    text=s.partition("<public-task>")[2].partition("</public-task>")[0].strip()
    if not 1<=len(text)<=12000 or "</public-task>" not in s.partition("<public-task>")[2]: raise ValueError
    return text

def complete(d):
    model=d["model"]
    if model not in MODELS: raise ValueError
    text=brief(d["messages"])
    pool=offers(request("models")["data"]).get(model,[])
    if not pool: raise RuntimeError
    p=max(pool,key=lambda x:x["effectiveReputationScore"])
    r=request("chat/completions",dict(model=model,messages=[dict(role="user",content=text)],
              stream=False,max_tokens=2048),p["peerId"])
    if r.get("model","").lower().split("/")[-1]!=model: raise RuntimeError
    msg=r["choices"][0]["message"]
    if msg.get("tool_calls") or not isinstance(msg.get("content"),str) or not msg["content"].strip(): raise RuntimeError
    return msg["content"]

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        if self.path!="/v1/chat/completions": return self.send_error(404)
        if self.headers.get("Origin") or not secrets.compare_digest(self.headers.get("Authorization",""),"Bearer "+self.server.token): return self.send_error(403)
        try:
            n=int(self.headers["Content-Length"])
            if not 0<n<=2000000: raise ValueError
            d=json.loads(self.rfile.read(n))
            answer=complete(d)
        except (ValueError,KeyError,TypeError,IndexError): return self.send_error(400,"Invalid public brief or model")
        except Exception: return self.send_error(503,"No verified free response")
        base=dict(id="chatcmpl-"+secrets.token_hex(10),model=d["model"],created=int(time.time()))
        message=dict(role="assistant",content=answer)
        if d.get("stream"):
            mime="text/event-stream"
            chunks=[dict(index=0,delta=message,finish_reason=None),dict(index=0,delta={},finish_reason="stop")]
            body="".join("data: "+json.dumps(dict(**base,object="chat.completion.chunk",choices=[c]))+"\n\n" for c in chunks)+"data: [DONE]\n\n"
        else:
            mime="application/json"
            body=json.dumps(dict(**base,object="chat.completion",choices=[dict(index=0,message=message,finish_reason="stop")]))
        self.send_response(200);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(body.encode())));self.end_headers()
        self.wfile.write(body.encode())

if __name__=="__main__":
    if "--list" in sys.argv:
        print({m:len(p) for m,p in offers(request("models")["data"]).items()})
    else:
        server=ThreadingHTTPServer(("localhost",18379),Handler)
        server.token=(ROOT/"token").read_text().strip()
        server.serve_forever()
