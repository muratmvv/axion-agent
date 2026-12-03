"""Small loopback-only web chat for a locally running Axion agent."""

from __future__ import annotations

import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit


class WebUIState:
    def __init__(self, agent: Any):
        self.agent = agent
        self.lock = threading.RLock()
        self.busy = False
        self.events: list[dict[str, Any]] = []
        self.sequence = 0
        self.pending: dict[str, dict[str, Any]] = {}

    def emit(self, event_type: str, content: str) -> None:
        with self.lock:
            self.sequence += 1
            self.events.append({"id": self.sequence, "type": event_type, "content": content})
            self.events = self.events[-200:]

    def request_confirmation(self, question: str) -> bool:
        confirmation_id = secrets.token_urlsafe(12)
        ready = threading.Event()
        item = {"id": confirmation_id, "question": question, "ready": ready, "decision": False}
        with self.lock:
            self.pending[confirmation_id] = item
        ready.wait()
        with self.lock:
            self.pending.pop(confirmation_id, None)
        return bool(item["decision"])

    def resolve_confirmation(self, confirmation_id: str, decision: bool) -> bool:
        with self.lock:
            item = self.pending.get(confirmation_id)
            if item is None:
                return False
            item["decision"] = decision
            item["ready"].set()
            return True

    def start_task(self, task: str) -> bool:
        with self.lock:
            if self.busy:
                return False
            self.busy = True
            self.sequence += 1
            self.events.append({"id": self.sequence, "type": "task", "content": task})
            self.events = self.events[-200:]
        worker = threading.Thread(target=self._run_task, args=(task,), daemon=True)
        worker.start()
        return True

    def _run_task(self, task: str) -> None:
        try:
            answer = self.agent.run(task)
            self.emit("answer", answer)
        except Exception as exc:
            self.emit("error", f"{type(exc).__name__}: {exc}")
        finally:
            with self.lock:
                self.busy = False

    def snapshot(self, after: int = 0) -> dict[str, Any]:
        with self.lock:
            pending = next(iter(self.pending.values()), None)
            return {
                "busy": self.busy,
                "events": [event for event in self.events if event["id"] > after],
                "pending": {"id": pending["id"], "question": pending["question"]} if pending else None,
                "sequence": self.sequence,
            }

    def reset(self) -> bool:
        with self.lock:
            if self.busy:
                return False
            self.agent.reset()
            self.events.clear()
            self.sequence = 0
            return True


def _html(token: str) -> bytes:
    document = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Axion · Local Agent</title>
<style>
:root{color-scheme:dark;--bg:#0b1020;--panel:#121a2d;--line:#26324c;--text:#e8eefc;--muted:#a7b3ca;--accent:#77a9ff;--warn:#f4bd50}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at top,#172544,var(--bg) 60%);color:var(--text);font:16px/1.5 system-ui,-apple-system,sans-serif;min-height:100vh}
main{max-width:900px;margin:auto;padding:28px 18px 40px}.top{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:22px}.brand{font-size:25px;font-weight:750;letter-spacing:.02em}.local{font-size:13px;color:#a9f0ce;border:1px solid #28664b;background:#10271f;border-radius:999px;padding:5px 11px}
.intro,.feed,.composer,.approval{border:1px solid var(--line);background:rgba(18,26,45,.92);border-radius:18px;box-shadow:0 12px 40px #0003}.intro{padding:17px 20px;color:var(--muted);margin-bottom:16px}.feed{min-height:360px;max-height:58vh;overflow:auto;padding:18px;margin-bottom:14px}.event{padding:12px 14px;border-radius:12px;margin:8px 0;white-space:pre-wrap;overflow-wrap:anywhere}.event.task{background:#192744}.event.answer{background:#14291f;border:1px solid #274a39}.event.error{background:#321b24;border:1px solid #5f2d3b}.event.progress{color:var(--muted);font-size:14px;padding:5px 10px}.event label{display:block;font-size:12px;color:var(--muted);margin-bottom:4px;text-transform:uppercase;letter-spacing:.08em}
.composer{display:flex;gap:10px;padding:12px}.composer textarea{flex:1;resize:vertical;min-height:54px;max-height:180px;border:0;background:transparent;color:var(--text);font:inherit;outline:none;padding:8px}.actions{display:flex;gap:8px;align-items:flex-end}.button{border:1px solid var(--line);border-radius:11px;background:#1d2a45;color:var(--text);padding:10px 15px;font:inherit;cursor:pointer}.button.primary{background:#2864c2;border-color:#3978d5;font-weight:650}.button:disabled{opacity:.45;cursor:default}.hint{font-size:12px;color:var(--muted);margin:9px 4px}.approval{display:none;padding:17px;margin:12px 0;border-color:#856326;background:#2a2416}.approval h2{margin:0 0 8px;color:var(--warn);font-size:18px}.approval pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:45vh;overflow:auto;background:#171b20;border-radius:10px;padding:12px;color:#fff2d2;font:13px/1.45 ui-monospace,monospace}.approval .actions{justify-content:flex-end}.status{color:var(--muted);font-size:13px;min-height:20px}
@media(max-width:620px){main{padding:16px 12px}.top{align-items:flex-start;flex-direction:column}.feed{min-height:48vh}.composer{flex-direction:column}.actions{justify-content:space-between}.button{flex:1}}
</style></head><body><main>
<header class="top"><div class="brand">Axion</div><div id="local" class="local">● Local model · no model API fee</div></header>
<section id="intro" class="intro">Axion runs on this computer. It will ask before web requests, file changes, or code execution. Online searches and page reads send only the shown query or URL to that service.</section>
<section id="feed" class="feed" aria-live="polite"><div id="empty" class="event progress">Ready. Give Axion a task in your language.</div></section>
<section id="approval" class="approval" role="dialog" aria-modal="true" aria-labelledby="approval-title"><h2 id="approval-title">Permission needed</h2><pre id="question"></pre><div class="actions"><button id="deny" class="button">Decline</button><button id="allow" class="button primary">Approve</button></div></section>
<form id="form" class="composer"><textarea id="task" maxlength="12000" placeholder="Ask Axion to research, inspect files, write code, or solve a task…" required></textarea><div class="actions"><button id="clear" type="button" class="button">Clear chat</button><button id="send" class="button primary">Send</button></div></form>
<div id="status" class="hint">This page is served from 127.0.0.1 and is not available to other devices on your network.</div>
</main><script>
const TOKEN='__AXION_TOKEN__',feed=document.getElementById('feed'),task=document.getElementById('task'),send=document.getElementById('send'),clearButton=document.getElementById('clear'),approval=document.getElementById('approval'),question=document.getElementById('question'),statusText=document.getElementById('status');
const isTurkish=navigator.language.toLowerCase().startsWith('tr');
const labels={task:isTurkish?'Görev':'Task',answer:isTurkish?'Yanıt':'Answer',error:isTurkish?'Hata':'Error',progress:isTurkish?'İlerleme':'Progress'};
if(isTurkish){document.documentElement.lang='tr';document.title='Axion · Yerel Agent';document.getElementById('local').textContent='● Yerel model · model API ücreti yok';document.getElementById('intro').textContent='Axion bu bilgisayarda çalışır. Web isteği, dosya değişikliği veya kod çalıştırmadan önce izin ister. Çevrimiçi arama ve sayfa okuma yalnızca gösterilen sorguyu veya adresi ilgili hizmete gönderir.';document.getElementById('empty').textContent='Hazır. Axion’a istediğin dilde bir görev ver.';document.getElementById('approval-title').textContent='İzin gerekli';document.getElementById('deny').textContent='Reddet';document.getElementById('allow').textContent='Onayla';task.placeholder='Axion’dan araştırma yapmasını, dosyaları incelemesini, kod yazmasını veya bir işi çözmesini iste…';clearButton.textContent='Sohbeti temizle';send.textContent='Gönder';statusText.textContent='Bu sayfa 127.0.0.1 üzerinden sunulur ve ağındaki diğer cihazlara açık değildir.'}
let cursor=0,pendingId=null;
async function api(path,body){const response=await fetch(path,{method:body?'POST':'GET',headers:{'X-Axion-Token':TOKEN,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,cache:'no-store'});const data=await response.json();if(!response.ok)throw new Error(data.error||'Request failed');return data}
function addEvent(item){document.getElementById('empty')?.remove();const row=document.createElement('div');row.className='event '+item.type;const label=document.createElement('label');label.textContent=labels[item.type]||item.type;const content=document.createElement('div');content.textContent=item.content;row.append(label,content);feed.append(row);feed.scrollTop=feed.scrollHeight}
async function poll(){try{const state=await api('/api/state?after='+cursor);for(const item of state.events){addEvent(item);cursor=Math.max(cursor,item.id)}send.disabled=state.busy;clearButton.disabled=state.busy;if(state.pending){pendingId=state.pending.id;question.textContent=state.pending.question;approval.style.display='block'}else{pendingId=null;approval.style.display='none'}statusText.textContent=state.busy?(isTurkish?'Axion çalışıyor…':'Axion is working…'):(isTurkish?'Yerel sohbet hazır.':'Local conversation ready.')}catch(error){statusText.textContent=error.message}setTimeout(poll,800)}
document.getElementById('form').addEventListener('submit',async event=>{event.preventDefault();const value=task.value.trim();if(!value)return;try{await api('/api/task',{task:value});task.value=''}catch(error){statusText.textContent=error.message}});
async function decide(approved){if(!pendingId)return;try{await api('/api/approval',{id:pendingId,approved});approval.style.display='none';pendingId=null}catch(error){statusText.textContent=error.message}}
document.getElementById('allow').addEventListener('click',()=>decide(true));document.getElementById('deny').addEventListener('click',()=>decide(false));
clearButton.addEventListener('click',async()=>{try{await api('/api/reset',{});feed.replaceChildren();cursor=0;addEvent({type:'progress',content:isTurkish?'Hazır. Axion’a istediğin dilde bir görev ver.':'Ready. Give Axion a task in your language.'});statusText.textContent=isTurkish?'Konuşma bağlamı temizlendi.':'Conversation context cleared.'}catch(error){statusText.textContent=error.message}});
task.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();document.getElementById('form').requestSubmit()}});poll();
</script></body></html>'''
    return document.replace("__AXION_TOKEN__", token).encode("utf-8")


def make_server(state: WebUIState, port: int = 8765) -> ThreadingHTTPServer:
    token = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        server_version = "AxionLocal/0.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _write(self, status: int, payload: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(payload)

        def _json(self, status: int, data: dict[str, Any]) -> None:
            self._write(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def _valid_host(self) -> bool:
            return self.headers.get("Host", "") in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}

        def _authorized_post(self) -> bool:
            expected_origin = f"http://127.0.0.1:{self.server.server_port}"
            return (
                self._valid_host()
                and self.headers.get("Origin") == expected_origin
                and self.headers.get("X-Axion-Token") == token
                and self.headers.get("Sec-Fetch-Site", "same-origin") == "same-origin"
            )

        def do_GET(self) -> None:
            if not self._valid_host():
                self._json(403, {"error": "Invalid local Host header"})
                return
            path = urlsplit(self.path)
            if path.path == "/":
                self._write(200, _html(token), "text/html; charset=utf-8")
            elif path.path == "/api/state":
                try:
                    after = max(0, int(dict(part.split("=", 1) for part in path.query.split("&") if "=" in part).get("after", "0")))
                except ValueError:
                    after = 0
                self._json(200, state.snapshot(after))
            else:
                self._json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            if not self._authorized_post():
                self._json(403, {"error": "Request did not pass local origin/token checks"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length < 1 or length > 256_000:
                self._json(413, {"error": "Request body must be between 1 and 256,000 bytes"})
                return
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._json(400, {"error": "Invalid JSON body"})
                return
            if not isinstance(data, dict):
                self._json(400, {"error": "JSON body must be an object"})
                return
            path = urlsplit(self.path).path
            if path == "/api/task":
                task = data.get("task", "")
                if not isinstance(task, str) or not task.strip() or len(task) > 12_000:
                    self._json(400, {"error": "Task must contain 1 to 12,000 characters"})
                elif not state.start_task(task.strip()):
                    self._json(409, {"error": "Axion is already working on a task"})
                else:
                    self._json(202, {"started": True})
            elif path == "/api/approval":
                resolved = state.resolve_confirmation(str(data.get("id", "")), data.get("approved") is True)
                self._json(200 if resolved else 404, {"resolved": resolved})
            elif path == "/api/reset":
                reset = state.reset()
                self._json(200 if reset else 409, {"reset": reset})
            else:
                self._json(404, {"error": "Not found"})

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    return server


def serve(agent: Any, port: int = 8765) -> None:
    state = WebUIState(agent)
    agent.tools.confirm = state.request_confirmation
    agent.on_step = lambda message: state.emit("progress", message)
    server = make_server(state, port)
    print(f"Axion local UI: http://127.0.0.1:{server.server_port}")
    print("This server listens only on this computer. Press Ctrl+C to stop it.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAxion local UI stopped.")
    finally:
        server.server_close()
