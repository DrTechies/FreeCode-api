#!/usr/bin/env python3
"""FreeCode API: unauthenticated local Ollama gateway for trusted tunnel access."""
from __future__ import annotations
import base64, json, os, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
HOST = os.environ.get("FREECODE_API_HOST", "127.0.0.1")
PORT = int(os.environ.get("FREECODE_API_PORT", "8080"))
OLLAMA_BASE = os.environ.get("FREECODE_OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
MAX_BODY = 2 * 1024 * 1024
TIMEOUT = int(os.environ.get("FREECODE_PROVIDER_TIMEOUT", "120"))
DEFAULT_MODELS = {
    "llama3.2:3b": "llama3.2:3b",
    "qwen3:4b-q8_0": "qwen3:4b-q8_0",
    "qwen3:8b": "qwen3:8b",
    "gpt-4o-mini": "llama3.2:3b",
}
def load_models():
    raw = os.environ.get("FREECODE_MODEL_MAP", "").strip()
    if not raw: return DEFAULT_MODELS.copy()
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or not value: raise ValueError("expected a non-empty JSON object")
        result = {str(k): str(v) for k, v in value.items() if str(k).strip() and str(v).strip()}
        if not result: raise ValueError("no usable model mappings")
        return result
    except (ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("Invalid FREECODE_MODEL_MAP: " + str(exc)) from exc
MODELS = load_models()

def read_json(handler):
    try: length = int(handler.headers.get("Content-Length", "0"))
    except ValueError: raise ValueError("invalid Content-Length")
    if length <= 0 or length > MAX_BODY: raise ValueError("request body must be between 1 byte and 2 MB")
    value = json.loads(handler.rfile.read(length).decode("utf-8"))
    if not isinstance(value, dict): raise ValueError("JSON body must be an object")
    return value
def image_mime(encoded):
    try: data = base64.b64decode(encoded[:96] + "==", validate=False)
    except Exception: return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"): return "image/png"
    if data.startswith(b"GIF8"): return "image/gif"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP": return "image/webp"
    return "image/jpeg"
def convert_messages(messages):
    out, pending = [], {}
    for item in messages:
        if not isinstance(item, dict): continue
        role, content = str(item.get("role", "user")), item.get("content", "")
        if role == "tool":
            name = str(item.get("tool_name") or item.get("name") or "")
            ids = pending.get(name, [])
            if ids: out.append({"role":"tool","tool_call_id":ids.pop(0),"content":str(content)})
            else: out.append({"role":"user","content":"Tool result ("+name+"): "+str(content)})
            continue
        msg = {"role": role if role in {"system","user","assistant"} else "user"}
        images = item.get("images")
        if isinstance(images, list) and images:
            parts = [{"type":"text","text":str(content)}] if content else []
            for encoded in images[:4]:
                if isinstance(encoded, str) and encoded:
                    parts.append({"type":"image_url","image_url":{"url":"data:"+image_mime(encoded)+";base64,"+encoded}})
            msg["content"] = parts
        else: msg["content"] = content if isinstance(content, (str,list)) else str(content)
        calls = item.get("tool_calls")
        if role == "assistant" and isinstance(calls, list):
            converted = []
            for call in calls:
                fn = call.get("function", {}) if isinstance(call, dict) else {}
                name = str(fn.get("name", ""))
                if not name: continue
                call_id = "call_" + uuid.uuid4().hex[:20]
                args = fn.get("arguments", {})
                if not isinstance(args, str): args = json.dumps(args, separators=(",",":"))
                converted.append({"id":call_id,"type":"function","function":{"name":name,"arguments":args}})
                pending.setdefault(name, []).append(call_id)
            if converted: msg["tool_calls"] = converted
        out.append(msg)
    return out
def provider_request(payload):
    if not PROVIDER_KEY: raise RuntimeError("Provider is not configured. Set ALL_TOKEN in the API server process environment.")
    request = Request(OLLAMA_BASE+"/chat/completions", data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json","Accept":"application/json"}, method="POST")
    try:
        with urlopen(request, timeout=TIMEOUT) as response: raw = response.read(MAX_BODY+1)
    except HTTPError as exc: raise RuntimeError("Provider returned HTTP "+str(exc.code)+": "+exc.read(4096).decode("utf-8","replace")) from exc
    except (URLError, TimeoutError, OSError) as exc: raise RuntimeError("Could not reach local Ollama: "+str(exc)) from exc
    if len(raw) > MAX_BODY: raise RuntimeError("Provider response exceeded the response size limit")
    result = json.loads(raw.decode("utf-8"))
    if not isinstance(result, dict): raise RuntimeError("Provider returned an unexpected response")
    return result

class Handler(BaseHTTPRequestHandler):
    server_version = "FreeCodeAPI/1.0"
    def log_message(self, fmt, *args): print("[freecode-api] "+(fmt % args), flush=True)
    def common_headers(self, content_type="application/json; charset=utf-8"):
        self.send_header("Content-Type",content_type)
        self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Methods","GET, POST, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers","Content-Type")
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
    def send_json(self, status, value):
        raw=json.dumps(value,separators=(",",":")).encode()
        self.send_response(status); self.common_headers()
        self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_OPTIONS(self):
        self.send_response(204); self.common_headers(); self.send_header("Content-Length","0"); self.end_headers()
    def do_GET(self):
        path=urlparse(self.path).path
        if path in {"/","/index.html"}:
            try: raw=(PUBLIC/"index.html").read_bytes()
            except OSError: return self.send_json(500,{"error":"landing page is missing"})
            self.send_response(200); self.common_headers("text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw); return
        if path=="/health":
            return self.send_json(200,{"ok":True,"service":"FreeCode API","backend":"local-ollama","models":len(MODELS)})
        if path=="/v1/models":
            return self.send_json(200,{"object":"list","data":[{"id":name,"object":"model","owned_by":"freecode"} for name in MODELS]})
        return self.send_json(404,{"error":"not found"})
    def do_POST(self):
        path=urlparse(self.path).path
        if path not in {"/api/chat","/v1/chat/completions"}: return self.send_json(404,{"error":"not found"})
        try: payload=read_json(self)
        except (ValueError,UnicodeDecodeError,json.JSONDecodeError) as exc: return self.send_json(400,{"error":str(exc)})
        requested=str(payload.get("model","")) or (next(iter(MODELS)) if path=="/api/chat" else "")
        if requested not in MODELS: return self.send_json(400,{"error":"model is not available","available_models":list(MODELS)})
        payload["model"]=MODELS[requested]
        if path=="/api/chat":
            if not isinstance(payload.get("messages"),list): return self.send_json(400,{"error":"messages must be an array"})
            upstream={"model":payload["model"],"messages":convert_messages(payload["messages"]),"stream":False}
            if isinstance(payload.get("tools"),list): upstream["tools"]=payload["tools"]
            options=payload.get("options",{})
            if isinstance(options,dict):
                for key in ("temperature","top_p"):
                    if key in options: upstream[key]=options[key]
            try: result=provider_request(upstream)
            except (RuntimeError,ValueError) as exc:
                return self.send_json(503 if "not configured" in str(exc) else 502,{"error":str(exc)})
            choices=result.get("choices") or []
            if not choices: return self.send_json(502,{"error":"provider returned no choices"})
            message=choices[0].get("message") or {}
            answer={"role":"assistant","content":message.get("content") or ""}
            calls=message.get("tool_calls") or []
            if calls:
                answer["tool_calls"]=[]
                for call in calls:
                    fn=call.get("function") or {}
                    try: args=json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError: args={}
                    answer["tool_calls"].append({"function":{"name":fn.get("name",""),"arguments":args}})
            return self.send_json(200,{"model":requested,"message":answer,"done":True,"created_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())})
        try: result=provider_request(payload)
        except (RuntimeError,ValueError) as exc:
            return self.send_json(503 if "not configured" in str(exc) else 502,{"error":{"message":str(exc),"type":"upstream_error"}})
        return self.send_json(200,result)
def main():
    
    print("\nFREECODE API SERVER\n-------------------")
    print("Local origin : http://%s:%s"%(HOST,PORT))
    print("Model backend: "+OLLAMA_BASE)
    print("Authentication: disabled; protect access at the tunnel/network layer)
    print("Models       : "+", ".join(MODELS))
    print("\nStart the second tunnel in another terminal:")
    print("cloudflared tunnel --url http://127.0.0.1:%s"%PORT)
    print("Keep both terminals open. ALL_TOKEN is server-side only; never put it in browser code, client tokens, or committed files.\n")
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
if __name__=="__main__":
    try: main()
    except KeyboardInterrupt: print("\n[freecode-api] stopped")
