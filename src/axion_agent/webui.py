"""Loopback-only web interface for Axion."""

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
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Axion</title>
<style>
:root {
  color-scheme: dark;
  --bg: #0f0f10;
  --surface: #18181b;
  --surface-2: #202024;
  --surface-hover: #27272a;
  --border: #27272a;
  --border-strong: #3f3f46;
  --text: #f4f4f5;
  --text-secondary: #a1a1aa;
  --text-muted: #71717a;
  --white: #fafafa;
  --black: #09090b;
  --err-bg: #1c1214;
  --err-border: #4c1d24;
  --err-text: #fda4af;
  --sans: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  --mono: "SF Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
}
* { box-sizing: border-box; }
html, body {
  height: 100%;
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 14.5px/1.65 var(--sans);
  -webkit-font-smoothing: antialiased;
}
body {
  display: flex;
  flex-direction: column;
}
header {
  height: 52px;
  padding: 0 20px;
  border-bottom: 1px solid var(--border);
  background: rgba(15, 15, 16, 0.88);
  backdrop-filter: blur(12px);
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
  z-index: 10;
}
.brand-group {
  display: flex;
  align-items: center;
  gap: 10px;
}
.brand-mark {
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: var(--white);
  color: var(--black);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 12px;
  letter-spacing: -0.03em;
}
.brand {
  font-size: 14.5px;
  font-weight: 600;
  letter-spacing: -0.015em;
  color: var(--text);
}
.model-tag {
  font-family: var(--mono);
  font-size: 11.5px;
  color: var(--text-muted);
  background: var(--surface);
  border: 1px solid var(--border);
  padding: 2px 8px;
  border-radius: 6px;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 10px;
}
.status-text {
  font-family: var(--mono);
  font-size: 12px;
  color: var(--text-secondary);
}
.new-btn {
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--text-secondary);
  font: 12.5px/1 var(--sans);
  font-weight: 500;
  padding: 7px 12px;
  border-radius: 8px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}
.new-btn:hover:not(:disabled) {
  background: var(--surface-hover);
  border-color: var(--border-strong);
  color: var(--text);
}
.new-btn:disabled {
  opacity: 0.4;
  cursor: default;
}
.scroll-container {
  flex: 1;
  overflow-y: auto;
  padding: 24px 20px 36px;
  scroll-behavior: smooth;
}
.thread {
  max-width: 780px;
  margin: 0 auto;
  min-height: 100%;
  display: flex;
  flex-direction: column;
}
.empty-state {
  margin: auto;
  text-align: center;
  padding: 36px 16px 64px;
  max-width: 460px;
}
.empty-logo {
  width: 38px;
  height: 38px;
  margin: 0 auto 16px;
  border-radius: 10px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  color: var(--white);
  display: flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 16px;
}
.empty-title {
  font-size: 22px;
  font-weight: 600;
  letter-spacing: -0.025em;
  color: var(--text);
  margin: 0 0 8px;
}
.empty-sub {
  font-size: 13.5px;
  color: var(--text-secondary);
  margin: 0;
  line-height: 1.6;
}
.messages {
  display: flex;
  flex-direction: column;
  gap: 24px;
}
/* User turn */
.user-turn {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 6px;
}
.user-card {
  max-width: 82%;
  background: var(--surface-2);
  border: 1px solid var(--border);
  color: var(--text);
  padding: 12px 16px;
  border-radius: 16px 16px 4px 16px;
  font-size: 14px;
  line-height: 1.6;
  overflow-wrap: anywhere;
  position: relative;
}
.user-card.collapsed .user-content {
  max-height: 190px;
  overflow: hidden;
  mask-image: linear-gradient(to bottom, #000 68%, transparent 100%);
  -webkit-mask-image: linear-gradient(to bottom, #000 68%, transparent 100%);
}
.user-content {
  white-space: pre-wrap;
}
.user-meta {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-right: 4px;
}
.meta-link {
  background: none;
  border: none;
  padding: 0;
  color: var(--text-muted);
  font: 11.5px var(--sans);
  cursor: pointer;
}
.meta-link:hover {
  color: var(--text);
}
/* Execution timeline */
.step-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 12px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 9px;
  width: fit-content;
  max-width: 100%;
  font-family: var(--mono);
  font-size: 12px;
  color: var(--text-secondary);
}
.step-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--text-muted);
  flex-shrink: 0;
}
.step-row.active {
  border-color: var(--border-strong);
  color: var(--text);
}
.step-row.active .step-dot {
  background: var(--white);
  animation: pulse 1.3s infinite ease-in-out;
}
@keyframes pulse {
  0%, 100% { opacity: 0.3; }
  50% { opacity: 1; }
}
/* Assistant turn */
.assistant-turn {
  display: flex;
  gap: 14px;
  align-items: flex-start;
}
.assistant-avatar {
  width: 26px;
  height: 26px;
  border-radius: 7px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  color: var(--white);
  font-size: 11.5px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: 2px;
}
.assistant-body {
  flex: 1;
  min-width: 0;
  color: var(--text);
  overflow-wrap: anywhere;
}
.assistant-body p {
  margin: 0 0 13px;
  white-space: pre-wrap;
}
.assistant-body p:last-child {
  margin-bottom: 0;
}
.assistant-body h1,
.assistant-body h2,
.assistant-body h3 {
  margin: 18px 0 8px;
  font-weight: 600;
  letter-spacing: -0.015em;
  color: var(--white);
}
.assistant-body h1 { font-size: 18px; }
.assistant-body h2 { font-size: 16px; }
.assistant-body h3 { font-size: 14.5px; }
.assistant-body ul,
.assistant-body ol {
  margin: 0 0 13px;
  padding-left: 20px;
}
.assistant-body li {
  margin: 4px 0;
}
.assistant-body blockquote {
  margin: 12px 0;
  padding: 2px 0 2px 14px;
  border-left: 2px solid var(--border-strong);
  color: var(--text-secondary);
}
.inline-code {
  font-family: var(--mono);
  font-size: 0.86em;
  background: var(--surface-2);
  border: 1px solid var(--border);
  padding: 1.5px 5.5px;
  border-radius: 5px;
  color: #e4e4e7;
}
/* Code block */
.code-block {
  margin: 14px 0;
  border: 1px solid var(--border);
  border-radius: 10px;
  background: #121214;
  overflow: hidden;
}
.code-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 14px;
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  font-family: var(--mono);
  font-size: 11.5px;
  color: var(--text-secondary);
}
.copy-btn {
  background: transparent;
  border: 1px solid transparent;
  color: var(--text-secondary);
  font: 11.5px var(--sans);
  cursor: pointer;
  padding: 3px 8px;
  border-radius: 6px;
}
.copy-btn:hover {
  background: var(--surface-hover);
  border-color: var(--border);
  color: var(--text);
}
.code-block pre {
  margin: 0;
  padding: 14px 16px;
  overflow-x: auto;
  font: 13px/1.6 var(--mono);
  color: #e4e4e7;
}
.tok-kw { color: #c4b5fd; }
.tok-str { color: #86efac; }
.tok-num { color: #93c5fd; }
.tok-com { color: #71717a; font-style: italic; }
.tok-fn { color: #f4f4f5; font-weight: 600; }

.turn-actions {
  margin-top: 8px;
  display: flex;
  gap: 8px;
}
.error-card {
  background: var(--err-bg);
  border: 1px solid var(--err-border);
  color: var(--err-text);
  border-radius: 10px;
  padding: 12px 14px;
  font-family: var(--mono);
  font-size: 12.5px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
/* Bottom dock & monochrome permission modal */
.dock {
  padding: 8px 20px 18px;
  background: linear-gradient(to top, var(--bg) 78%, rgba(15, 15, 16, 0));
  flex-shrink: 0;
}
.dock-inner {
  max-width: 780px;
  margin: 0 auto;
}
.approval-drawer {
  display: none;
  margin-bottom: 12px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: 14px;
  padding: 14px 16px;
  box-shadow: 0 12px 32px rgba(0, 0, 0, 0.55);
}
.approval-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.approval-head {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--white);
}
.approval-badge {
  font-family: var(--mono);
  font-size: 11px;
  color: var(--text-secondary);
  background: var(--surface-2);
  border: 1px solid var(--border);
  padding: 2px 7px;
  border-radius: 5px;
}
.approval-drawer pre {
  margin: 0 0 12px;
  max-height: 190px;
  overflow: auto;
  background: #0c0c0e;
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 10px 12px;
  font: 12px/1.5 var(--mono);
  color: #d4d4d8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.approval-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.btn-decline {
  background: var(--surface-2);
  border: 1px solid var(--border);
  color: var(--text);
  border-radius: 8px;
  padding: 7px 14px;
  font: 12.5px var(--sans);
  font-weight: 500;
  cursor: pointer;
}
.btn-decline:hover {
  background: var(--surface-hover);
  border-color: var(--border-strong);
}
.btn-approve {
  background: var(--white);
  border: 1px solid var(--white);
  color: var(--black);
  border-radius: 8px;
  padding: 7px 16px;
  font: 12.5px var(--sans);
  font-weight: 600;
  cursor: pointer;
}
.btn-approve:hover {
  opacity: 0.9;
}
.composer {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 10px 12px 10px 16px;
  display: flex;
  align-items: flex-end;
  gap: 10px;
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25);
  transition: border-color 0.15s ease;
}
.composer:focus-within {
  border-color: var(--border-strong);
}
.composer textarea {
  flex: 1;
  background: transparent;
  border: 0;
  color: var(--text);
  font: 14.5px/1.55 var(--sans);
  resize: none;
  min-height: 24px;
  max-height: 200px;
  outline: none;
  padding: 3px 0;
}
.composer textarea::placeholder {
  color: var(--text-muted);
}
.send-btn {
  width: 32px;
  height: 32px;
  border-radius: 9px;
  border: none;
  background: var(--white);
  color: var(--black);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: opacity 0.15s ease;
}
.send-btn:hover:not(:disabled) {
  opacity: 0.88;
}
.send-btn:disabled {
  background: var(--surface-2);
  color: var(--text-muted);
  cursor: default;
}
.disclaimer {
  text-align: center;
  font-size: 11.5px;
  color: var(--text-muted);
  margin-top: 8px;
}
@media (max-width: 640px) {
  header { padding: 0 14px; }
  .scroll-container { padding: 16px 14px 28px; }
  .dock { padding: 6px 14px 14px; }
  .user-card { max-width: 92%; }
}
</style>
</head>
<body>
<header>
  <div class="brand-group">
    <div class="brand-mark">A</div>
    <span class="brand">Axion</span>
    <span class="model-tag">axion-14b</span>
  </div>
  <div class="header-right">
    <span id="status" class="status-text"></span>
    <button id="clear" type="button" class="new-btn">
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"></line><line x1="5" y1="12" x2="19" y2="12"></line></svg>
      New chat
    </button>
  </div>
</header>

<main id="scroll-area" class="scroll-container">
  <div class="thread">
    <div id="empty-state" class="empty-state">
      <div class="empty-logo">A</div>
      <h1 class="empty-title">What are we building?</h1>
      <p class="empty-sub">Autonomous code generation, isolated test execution, and technical research with explicit step-by-step approval.</p>
    </div>
    <div id="messages" class="messages" aria-live="polite"></div>
  </div>
</main>

<div class="dock">
  <div class="dock-inner">
    <section id="approval" class="approval-drawer" role="dialog" aria-modal="true" aria-labelledby="approval-title">
      <div class="approval-top">
        <div id="approval-title" class="approval-head">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="11" rx="2" ry="2"></rect><path d="M7 11V7a5 5 0 0 1 10 0v4"></path></svg>
          Permission required
        </div>
        <span class="approval-badge">Local execution</span>
      </div>
      <pre id="question"></pre>
      <div class="approval-actions">
        <button id="deny" type="button" class="btn-decline">Decline</button>
        <button id="allow" type="button" class="btn-approve">Approve</button>
      </div>
    </section>

    <form id="form" class="composer">
      <textarea id="task" rows="1" maxlength="12000" placeholder="Describe a task or paste code requirements..." required></textarea>
      <button id="send" type="submit" class="send-btn" aria-label="Send message">
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
          <line x1="12" y1="19" x2="12" y2="5"></line>
          <polyline points="5 12 12 5 19 12"></polyline>
        </svg>
      </button>
    </form>
    <div class="disclaimer">Axion requests explicit approval before writing files or executing code.</div>
  </div>
</div>

<script>
const TOKEN='__AXION_TOKEN__';
const scrollArea = document.getElementById('scroll-area');
const emptyState = document.getElementById('empty-state');
const messages = document.getElementById('messages');
const task = document.getElementById('task');
const send = document.getElementById('send');
const clearButton = document.getElementById('clear');
const approval = document.getElementById('approval');
const question = document.getElementById('question');
const statusText = document.getElementById('status');

let cursor = 0;
let pendingId = null;
let activeStepEl = null;

function autoResize() {
  task.style.height = 'auto';
  task.style.height = Math.min(task.scrollHeight, 200) + 'px';
}
task.addEventListener('input', autoResize);

async function api(path, body) {
  const response = await fetch(path, {
    method: body ? 'POST' : 'GET',
    headers: {
      'X-Axion-Token': TOKEN,
      ...(body ? { 'Content-Type': 'application/json' } : {})
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: 'no-store'
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Request failed');
  return data;
}

function appendInlineFormatted(parent, text) {
  const tokenRegex = /(\*\*[^*\n]+\*\*|`[^`\n]+`)/g;
  let last = 0;
  let m;
  while ((m = tokenRegex.exec(text)) !== null) {
    if (m.index > last) {
      parent.appendChild(document.createTextNode(text.slice(last, m.index)));
    }
    const token = m[0];
    if (token.startsWith('**') && token.endsWith('**')) {
      const strong = document.createElement('strong');
      strong.textContent = token.slice(2, -2);
      parent.appendChild(strong);
    } else if (token.startsWith('`') && token.endsWith('`')) {
      const code = document.createElement('code');
      code.className = 'inline-code';
      code.textContent = token.slice(1, -1);
      parent.appendChild(code);
    }
    last = tokenRegex.lastIndex;
  }
  if (last < text.length) {
    parent.appendChild(document.createTextNode(text.slice(last)));
  }
}

function renderCodeHighlighted(preEl, codeText) {
  const tokenRegex = /(#.*$|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:def|class|import|from|return|if|elif|else|for|while|in|is|not|and|or|try|except|finally|with|as|raise|assert|pass|break|continue|lambda|yield|True|False|None|self)\b|\b\d+(?:\.\d+)?\b)/gm;
  let last = 0;
  let m;
  while ((m = tokenRegex.exec(codeText)) !== null) {
    if (m.index > last) {
      preEl.appendChild(document.createTextNode(codeText.slice(last, m.index)));
    }
    const tok = m[0];
    const span = document.createElement('span');
    if (tok.startsWith('#')) {
      span.className = 'tok-com';
    } else if (tok.startsWith('"') || tok.startsWith("'")) {
      span.className = 'tok-str';
    } else if (/^\d/.test(tok)) {
      span.className = 'tok-num';
    } else {
      span.className = 'tok-kw';
    }
    span.textContent = tok;
    preEl.appendChild(span);
    last = tokenRegex.lastIndex;
  }
  if (last < codeText.length) {
    preEl.appendChild(document.createTextNode(codeText.slice(last)));
  }
}

function renderMarkdownBlock(container, text) {
  const lines = text.split('\n');
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    const headingMatch = line.match(/^(#{1,3})\s+(.*)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const h = document.createElement('h' + level);
      appendInlineFormatted(h, headingMatch[2]);
      container.appendChild(h);
      i++;
      continue;
    }
    if (/^[-*]\s+/.test(line)) {
      const ul = document.createElement('ul');
      while (i < lines.length && /^[-*]\s+/.test(lines[i])) {
        const li = document.createElement('li');
        appendInlineFormatted(li, lines[i].replace(/^[-*]\s+/, ''));
        ul.appendChild(li);
        i++;
      }
      container.appendChild(ul);
      continue;
    }
    if (/^\d+\.\s+/.test(line)) {
      const ol = document.createElement('ol');
      while (i < lines.length && /^\d+\.\s+/.test(lines[i])) {
        const li = document.createElement('li');
        appendInlineFormatted(li, lines[i].replace(/^\d+\.\s+/, ''));
        ol.appendChild(li);
        i++;
      }
      container.appendChild(ol);
      continue;
    }
    if (line.startsWith('> ')) {
      const bq = document.createElement('blockquote');
      const quoteLines = [];
      while (i < lines.length && lines[i].startsWith('> ')) {
        quoteLines.push(lines[i].slice(2));
        i++;
      }
      appendInlineFormatted(bq, quoteLines.join('\n'));
      container.appendChild(bq);
      continue;
    }
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{1,3})\s+/.test(lines[i]) &&
      !/^[-*]\s+/.test(lines[i]) &&
      !/^\d+\.\s+/.test(lines[i]) &&
      !lines[i].startsWith('> ')
    ) {
      paraLines.push(lines[i]);
      i++;
    }
    const p = document.createElement('p');
    appendInlineFormatted(p, paraLines.join('\n'));
    container.appendChild(p);
  }
}

function renderAssistantContent(container, rawText) {
  const fenceRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  let lastIndex = 0;
  let match;

  while ((match = fenceRegex.exec(rawText)) !== null) {
    const before = rawText.slice(lastIndex, match.index).trim();
    if (before) {
      renderMarkdownBlock(container, before);
    }

    const lang = match[1] || 'text';
    const codeText = match[2].replace(/\n$/, '');

    const card = document.createElement('div');
    card.className = 'code-block';

    const bar = document.createElement('div');
    bar.className = 'code-bar';

    const langLabel = document.createElement('span');
    langLabel.textContent = lang;

    const copyBtn = document.createElement('button');
    copyBtn.type = 'button';
    copyBtn.className = 'copy-btn';
    copyBtn.textContent = 'Copy';
    copyBtn.addEventListener('click', () => {
      navigator.clipboard.writeText(codeText);
      copyBtn.textContent = 'Copied';
      setTimeout(() => { copyBtn.textContent = 'Copy'; }, 1500);
    });

    bar.append(langLabel, copyBtn);
    const pre = document.createElement('pre');
    renderCodeHighlighted(pre, codeText);
    card.append(bar, pre);
    container.appendChild(card);

    lastIndex = fenceRegex.lastIndex;
  }

  const remaining = rawText.slice(lastIndex).trim();
  if (remaining) {
    renderMarkdownBlock(container, remaining);
  }
}

function finalizeActiveStep() {
  if (activeStepEl) {
    activeStepEl.classList.remove('active');
    activeStepEl = null;
  }
}

function addEvent(item) {
  emptyState.style.display = 'none';

  if (item.type === 'task') {
    finalizeActiveStep();
    const turn = document.createElement('div');
    turn.className = 'user-turn';

    const card = document.createElement('div');
    card.className = 'user-card';
    const isLong = item.content.split('\n').length > 10 || item.content.length > 650;
    if (isLong) card.classList.add('collapsed');

    const content = document.createElement('div');
    content.className = 'user-content';
    appendInlineFormatted(content, item.content);
    card.appendChild(content);

    const meta = document.createElement('div');
    meta.className = 'user-meta';

    if (isLong) {
      const toggle = document.createElement('button');
      toggle.type = 'button';
      toggle.className = 'meta-link';
      toggle.textContent = 'Show more';
      toggle.addEventListener('click', () => {
        const collapsed = card.classList.toggle('collapsed');
        toggle.textContent = collapsed ? 'Show more' : 'Show less';
      });
      meta.appendChild(toggle);
    }

    const copyPrompt = document.createElement('button');
    copyPrompt.type = 'button';
    copyPrompt.className = 'meta-link';
    copyPrompt.textContent = 'Copy';
    copyPrompt.addEventListener('click', () => {
      navigator.clipboard.writeText(item.content);
      copyPrompt.textContent = 'Copied';
      setTimeout(() => { copyPrompt.textContent = 'Copy'; }, 1400);
    });
    meta.appendChild(copyPrompt);

    turn.append(card, meta);
    messages.appendChild(turn);
  } else if (item.type === 'progress') {
    finalizeActiveStep();
    const row = document.createElement('div');
    row.className = 'step-row active';
    const dot = document.createElement('span');
    dot.className = 'step-dot';
    const text = document.createElement('span');
    text.textContent = item.content;
    row.append(dot, text);
    messages.appendChild(row);
    activeStepEl = row;
  } else if (item.type === 'answer') {
    finalizeActiveStep();
    const turn = document.createElement('div');
    turn.className = 'assistant-turn';

    const avatar = document.createElement('div');
    avatar.className = 'assistant-avatar';
    avatar.textContent = 'A';

    const body = document.createElement('div');
    body.className = 'assistant-body';
    renderAssistantContent(body, item.content);

    const actions = document.createElement('div');
    actions.className = 'turn-actions';
    const copyAns = document.createElement('button');
    copyAns.type = 'button';
    copyAns.className = 'meta-link';
    copyAns.textContent = 'Copy response';
    copyAns.addEventListener('click', () => {
      navigator.clipboard.writeText(item.content);
      copyAns.textContent = 'Copied';
      setTimeout(() => { copyAns.textContent = 'Copy response'; }, 1400);
    });
    actions.appendChild(copyAns);
    body.appendChild(actions);

    turn.append(avatar, body);
    messages.appendChild(turn);
  } else if (item.type === 'error') {
    finalizeActiveStep();
    const err = document.createElement('div');
    err.className = 'error-card';
    err.textContent = item.content;
    messages.appendChild(err);
  }

  scrollArea.scrollTop = scrollArea.scrollHeight;
}

async function poll() {
  try {
    const state = await api('/api/state?after=' + cursor);
    for (const item of state.events) {
      addEvent(item);
      cursor = Math.max(cursor, item.id);
    }
    if (!state.busy) {
      finalizeActiveStep();
    }
    send.disabled = state.busy;
    clearButton.disabled = state.busy;
    if (state.pending) {
      pendingId = state.pending.id;
      question.textContent = state.pending.question;
      approval.style.display = 'block';
    } else {
      pendingId = null;
      approval.style.display = 'none';
    }
    statusText.textContent = state.busy ? 'Running' : '';
  } catch (error) {
    statusText.textContent = error.message;
  }
  setTimeout(poll, 700);
}

document.getElementById('form').addEventListener('submit', async event => {
  event.preventDefault();
  const value = task.value.trim();
  if (!value) return;
  try {
    await api('/api/task', { task: value });
    task.value = '';
    autoResize();
  } catch (error) {
    statusText.textContent = error.message;
  }
});

async function decide(approved) {
  if (!pendingId) return;
  try {
    await api('/api/approval', { id: pendingId, approved });
    approval.style.display = 'none';
    pendingId = null;
  } catch (error) {
    statusText.textContent = error.message;
  }
}

document.getElementById('allow').addEventListener('click', () => decide(true));
document.getElementById('deny').addEventListener('click', () => decide(false));

clearButton.addEventListener('click', async () => {
  try {
    await api('/api/reset', {});
    messages.replaceChildren();
    emptyState.style.display = 'block';
    activeStepEl = null;
    cursor = 0;
    statusText.textContent = '';
  } catch (error) {
    statusText.textContent = error.message;
  }
});

task.addEventListener('keydown', event => {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault();
    document.getElementById('form').requestSubmit();
  }
});

poll();
</script>
</body>
</html>'''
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
