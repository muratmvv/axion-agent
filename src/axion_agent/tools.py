from __future__ import annotations
import sys

import ast
import base64
import difflib
import hashlib
import html
import http.client
import ipaddress
import json
import math
import os
import re
import shlex
import socket
import ssl
import shutil
import subprocess
import tempfile
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable

from .config import Settings


ALLOWED_SUFFIXES = {
    ".txt", ".md", ".markdown", ".mdx", ".csv", ".tsv", ".json", ".jsonl", ".ipynb",
    ".py", ".pyi", ".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx",
    ".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf", ".sql", ".sh", ".bash", ".zsh",
    ".go", ".rs", ".java", ".kt", ".swift", ".c", ".h", ".cc", ".cpp", ".hpp", ".cs",
    ".rb", ".php", ".r", ".rmd", ".tex", ".xml", ".log",
}
ALLOWED_WRITE_SUFFIXES = ALLOWED_SUFFIXES - {".csv", ".tsv", ".jsonl", ".log"}
MAX_SEARCH_RESULTS = 5
MAX_RESEARCH_SOURCES = 4
MAX_FILE_CHARS = 6_000
MAX_WRITE_CHARS = 12_000
MAX_WEB_BYTES = 1_000_000
MAX_CODE_INPUT_CHARS = 16_000
MAX_CODE_INPUT_FILE_BYTES = 5_000_000
SANDBOX_IMAGE = "python:3.12-alpine"
IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "dist", "build", "__pycache__", ".mypy_cache", ".pytest_cache"}


class _PageText(HTMLParser):
    """Extract visible page text while dropping active and non-content elements."""

    BLOCKED = {"script", "style", "noscript", "svg", "nav", "header", "footer", "form"}
    BREAKS = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocked = 0
        self.in_title = False
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.BLOCKED:
            self.blocked += 1
        if tag == "title":
            self.in_title = True
        if not self.blocked and tag in self.BREAKS:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        if tag in self.BLOCKED and self.blocked:
            self.blocked -= 1
        if not self.blocked and tag in self.BREAKS:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if not self.blocked:
            cleaned = " ".join(data.split())
            if cleaned:
                self.text_parts.append(cleaned)


class _SearchResults(HTMLParser):
    """Read result anchors independent of HTML attribute order."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.current: dict[str, Any] | None = None
        self.results: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        values = dict(attrs)
        if "result__a" in (values.get("class") or "").split():
            self.current = {"href": values.get("href") or "", "title_parts": []}

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.current["title_parts"].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self.current is not None:
            title = " ".join(" ".join(self.current["title_parts"]).split())
            self.results.append({"href": self.current["href"], "title": title})
            self.current = None


class ToolBox:
    def __init__(self, settings: Settings, confirm: Callable[[str], bool] | None = None):
        self.settings = settings
        self.confirm = confirm or (lambda _: False)
        self.root = settings.workspace.resolve()
        self.reports = (self.root / "reports").resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.reports.mkdir(parents=True, exist_ok=True)

    def _safe_file(self, relative_path: str, max_bytes: int | None = None) -> Path:
        candidate = (self.root / relative_path).resolve(strict=True)
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("Requested path is outside Axion's workspace") from exc
        if not candidate.is_file():
            raise ValueError("Requested path is not a file")
        if candidate.suffix.lower() not in ALLOWED_SUFFIXES:
            raise ValueError("This file type is not enabled")
        size_limit = max_bytes if max_bytes is not None else self.settings.max_file_bytes
        if candidate.stat().st_size > size_limit:
            raise ValueError(f"File exceeds the {size_limit}-byte limit")
        return candidate

    def list_files(self, query: str = "") -> dict[str, Any]:
        needle = query.casefold().strip()
        files: list[str] = []
        for current, directories, filenames in os.walk(self.root, topdown=True, followlinks=False):
            directories[:] = sorted(name for name in directories if name not in IGNORED_DIRS)
            for filename in sorted(filenames):
                item = Path(current) / filename
                if item.suffix.lower() not in ALLOWED_SUFFIXES:
                    continue
                try:
                    safe = self._safe_file(item.relative_to(self.root).as_posix(), max_bytes=MAX_CODE_INPUT_FILE_BYTES)
                except (OSError, ValueError):
                    continue
                rel = safe.relative_to(self.root).as_posix()
                if not needle or needle in rel.casefold():
                    files.append(rel)
                if len(files) >= 100:
                    return {"files": files, "workspace": str(self.root)}
        return {"files": files, "workspace": str(self.root)}

    def read_file(self, path: str, start_line: int = 1, max_lines: int = 250) -> dict[str, Any]:
        if start_line < 1:
            raise ValueError("start_line must be at least 1")
        if not 1 <= max_lines <= 300:
            raise ValueError("max_lines must be between 1 and 300")
        file_path = self._safe_file(path)
        try:
            content = file_path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("File is not valid UTF-8 text") from exc
        lines = content.splitlines(keepends=True)
        selected = lines[start_line - 1 : start_line - 1 + max_lines]
        if start_line > max(len(lines), 1):
            raise ValueError(f"start_line {start_line} is beyond the {len(lines)}-line file")
        content = "".join(selected)
        line_truncated = start_line - 1 + len(selected) < len(lines)
        char_truncated = len(content) > MAX_FILE_CHARS
        if char_truncated:
            content = content[:MAX_FILE_CHARS] + "\n… [file section truncated due to character limit]"
        elif line_truncated:
            content += "\n… [increase start_line to read more lines]"
        return {
            "path": file_path.relative_to(self.root).as_posix(),
            "content": content,
            "start_line": start_line,
            "end_line": start_line + len(selected) - 1,
            "truncated": line_truncated or char_truncated,
        }

    @staticmethod
    def calculate(expression: str) -> dict[str, Any]:
        if len(expression) > 200:
            raise ValueError("Expression is too long")
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 80:
            raise ValueError("Expression is too complex")
        allowed_binary = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow)
        allowed_unary = (ast.UAdd, ast.USub)

        def evaluate(node: ast.AST) -> float | int:
            if isinstance(node, ast.Expression):
                return evaluate(node.body)
            if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
                if abs(node.value) > 10**12:
                    raise ValueError("Numeric literal limit exceeded")
                return node.value
            if isinstance(node, ast.BinOp) and isinstance(node.op, allowed_binary):
                left, right = evaluate(node.left), evaluate(node.right)
                if isinstance(node.op, ast.Pow) and abs(right) > 100:
                    raise ValueError("Exponent limit exceeded")
                if isinstance(node.op, ast.Mult) and abs(left) > 10**12 and abs(right) > 10**12:
                    raise ValueError("Multiplication limit exceeded")
                return {
                    ast.Add: lambda: left + right,
                    ast.Sub: lambda: left - right,
                    ast.Mult: lambda: left * right,
                    ast.Div: lambda: left / right,
                    ast.FloorDiv: lambda: left // right,
                    ast.Mod: lambda: left % right,
                    ast.Pow: lambda: left**right,
                }[type(node.op)]()
            if isinstance(node, ast.UnaryOp) and isinstance(node.op, allowed_unary):
                value = evaluate(node.operand)
                return value if isinstance(node.op, ast.UAdd) else -value
            raise ValueError("Only basic arithmetic expressions are allowed")

        result = evaluate(tree)
        if not math.isfinite(float(result)):
            raise ValueError("Calculation result is not finite")
        return {"expression": expression, "result": result}

    def write_report(self, name: str, content: str) -> dict[str, Any]:
        if len(content) > 8_000:
            raise ValueError("Report exceeds 8,000 characters; split it into smaller reports to review before writing")
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).name).strip("._") or "report"
        if not safe_name.lower().endswith(".md"):
            safe_name += ".md"
        target = (self.reports / safe_name).resolve()
        target.relative_to(self.reports)
        if target.exists():
            raise FileExistsError("A report with that name already exists; choose a new name")
        approval = (
            f"Create this local report? Path: {target}\n"
            f"Content ({len(content)} characters):\n{content}\n"
            "This creates a new file inside the Axion workspace."
        )
        if not self.confirm(approval):
            return {"cancelled": True, "message": "User declined the report write"}
        with target.open("x", encoding="utf-8") as report_file:
            report_file.write(content)
        return {"created": str(target), "bytes": target.stat().st_size}

    def write_file(self, path: str, content: str) -> dict[str, Any]:
        """Create or replace one small text file after showing the full proposed diff."""
        if len(content) > MAX_WRITE_CHARS:
            raise ValueError(f"Content exceeds the {MAX_WRITE_CHARS}-character review limit")
        relative = Path(path)
        if relative.is_absolute() or not str(path).strip():
            raise ValueError("Use a relative path inside the Axion workspace")
        target = (self.root / relative).resolve()
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("Requested path is outside Axion's workspace") from exc
        if target.suffix.lower() not in ALLOWED_WRITE_SUFFIXES:
            raise ValueError("This output file type is not enabled")
        if target.exists() and not target.is_file():
            raise ValueError("Output path is not a regular file")

        old_bytes = None
        old_text = ""
        if target.exists():
            if target.stat().st_size > self.settings.max_file_bytes:
                raise ValueError("Existing file is too large to show a complete review diff")
            old_bytes = target.read_bytes()
            try:
                old_text = old_bytes.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("Existing file is not UTF-8 text; refusing to replace it") from exc
            if old_text == content:
                return {"unchanged": True, "path": target.relative_to(self.root).as_posix()}

        diff = "".join(difflib.unified_diff(
            old_text.splitlines(keepends=True),
            content.splitlines(keepends=True),
            fromfile=f"a/{target.relative_to(self.root).as_posix()}" if old_bytes is not None else "/dev/null",
            tofile=f"b/{target.relative_to(self.root).as_posix()}",
        ))
        if len(diff) > MAX_WRITE_CHARS * 2:
            raise ValueError("Proposed diff is too long to review safely; split the change into smaller edits")
        action = "Update" if old_bytes is not None else "Create"
        if not self.confirm(f"{action} {target}? Review the complete change below:\n{diff}"):
            return {"cancelled": True, "message": "User declined the file change"}

        target.parent.mkdir(parents=True, exist_ok=True)
        if old_bytes is None:
            with target.open("x", encoding="utf-8") as output_file:
                output_file.write(content)
            action_result = "created"
        else:
            if not target.exists() or target.read_bytes() != old_bytes:
                raise RuntimeError("File changed after the review; no update was applied")
            handle, temporary_name = tempfile.mkstemp(prefix=".axion-review-", dir=target.parent)
            try:
                with os.fdopen(handle, "w", encoding="utf-8") as output_file:
                    output_file.write(content)
                os.replace(temporary_name, target)
            except Exception:
                try:
                    os.unlink(temporary_name)
                except FileNotFoundError:
                    pass
                raise
            action_result = "updated"
        return {action_result: target.relative_to(self.root).as_posix(), "bytes": target.stat().st_size}

    def web_search(self, query: str) -> dict[str, Any]:
        if not query.strip():
            raise ValueError("Search query is empty")
        sent_query = query[:300]
        if not self.confirm(
            "Search DuckDuckGo? This exact query will leave this computer:\n"
            f"{sent_query}\nRemove any private data before approving."
        ):
            return {"cancelled": True, "message": "User declined the external web search"}
        url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": sent_query})
        request = urllib.request.Request(url, headers={"User-Agent": "AxionLocal/0.1 (user-initiated search)"})
        with urllib.request.urlopen(request, timeout=15) as response:
            page = response.read(1_000_000).decode("utf-8", errors="replace")
        # Parse result anchors without adding an API key or third-party SDK.
        results: list[dict[str, str]] = []
        parser = _SearchResults()
        parser.feed(page)
        for item in parser.results:
            clean_title = item["title"]
            clean_url = self._unwrap_search_url(item["href"])
            parsed_url = urllib.parse.urlsplit(clean_url)
            if clean_title and parsed_url.scheme in {"http", "https"} and parsed_url.hostname and not parsed_url.username:
                results.append({"title": clean_title[:300], "url": clean_url[:2000]})
            if len(results) >= MAX_SEARCH_RESULTS:
                break
        return {"query": query, "results": results}

    @staticmethod
    def _unwrap_search_url(href: str) -> str:
        candidate = urllib.parse.urljoin("https://duckduckgo.com/", html.unescape(href.strip()))
        parsed = urllib.parse.urlsplit(candidate)
        if parsed.hostname and parsed.hostname.lower() in {"duckduckgo.com", "www.duckduckgo.com"} and parsed.path == "/l/":
            destination = urllib.parse.parse_qs(parsed.query).get("uddg", [""])[0]
            if destination:
                return destination
        return candidate

    @staticmethod
    def _public_addresses(host: str) -> list[str]:
        try:
            literal = ipaddress.ip_address(host)
            addresses = [str(literal)]
        except ValueError:
            if host.lower() == "localhost" or host.lower().endswith(".local"):
                raise ValueError("Local hostnames are not permitted")
            try:
                answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            except OSError as exc:
                raise ValueError(f"Could not resolve public host: {exc}") from exc
            addresses = list(dict.fromkeys(answer[4][0] for answer in answers))
        public = []
        for address in addresses:
            parsed = ipaddress.ip_address(address)
            if parsed.is_global:
                public.append(address)
        if not public:
            raise ValueError("The host does not resolve to a public IP address")
        return public

    def read_webpage(self, url: str) -> dict[str, Any]:
        parsed = urllib.parse.urlsplit(url.strip())
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise ValueError("Only public HTTPS pages are supported")
        if parsed.username is not None or parsed.password is not None or parsed.port not in (None, 443):
            raise ValueError("Credentials and non-standard ports are not allowed in page URLs")
        host = parsed.hostname.encode("idna").decode("ascii")
        port = parsed.port or 443
        target_url = urllib.parse.urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))
        if not self.confirm(
            "Read this public web page? The URL will be requested from this computer:\n"
            f"{target_url}\nOnly the page response is returned to Axion; private workspace files are not sent."
        ):
            return {"cancelled": True, "message": "User declined the external page request"}

        addresses = self._public_addresses(host)
        address = addresses[0]
        context = ssl.create_default_context()
        secure_socket = None
        last_connection_error = None
        for address in addresses:
            raw_socket = None
            try:
                raw_socket = socket.create_connection((address, port), timeout=15)
                secure_socket = context.wrap_socket(raw_socket, server_hostname=host)
                break
            except OSError as exc:
                if raw_socket is not None:
                    raw_socket.close()
                last_connection_error = exc
        if secure_socket is None:
            raise OSError(f"Could not connect to the approved public host: {last_connection_error}")
        connection = http.client.HTTPSConnection(host, port=port, timeout=15, context=context)
        connection.sock = secure_socket  # Pin the connection to the public address checked above.
        path = urllib.parse.quote(parsed.path or "/", safe="/%:@!$&'()*+,;=-._~")
        if parsed.query:
            path += "?" + urllib.parse.quote(parsed.query, safe="/?:@!$&'()*+,;=%-._~")
        try:
            connection.request(
                "GET",
                path,
                headers={"Host": f"[{host}]" if ":" in host else host, "User-Agent": "AxionLocal/0.1 (user-approved page read)", "Accept": "text/html,text/plain,application/xhtml+xml"},
            )
            response = connection.getresponse()
            if 300 <= response.status < 400:
                return {"url": target_url, "error": "Redirect not followed for safety", "redirect_url": response.getheader("Location", "")}
            if response.status != 200:
                return {"url": target_url, "error": f"Page returned HTTP {response.status}"}
            content_type = response.getheader("Content-Type", "").lower()
            if not any(kind in content_type for kind in ("text/html", "text/plain", "application/xhtml+xml")):
                return {"url": target_url, "error": f"Unsupported page content type: {content_type or 'unknown'}"}
            raw = response.read(MAX_WEB_BYTES + 1)
            truncated = len(raw) > MAX_WEB_BYTES
            raw = raw[:MAX_WEB_BYTES]
            charset = response.headers.get_content_charset() or "utf-8"
            source_text = raw.decode(charset, errors="replace")
            if "html" in content_type or "xhtml" in content_type:
                parser = _PageText()
                parser.feed(source_text)
                title = " ".join(" ".join(parser.title_parts).split())[:300]
                source_text = "\n".join(
                    " ".join(line.split()) for line in "".join(parser.text_parts).splitlines() if line.strip()
                )
            else:
                title = ""
            return {"url": target_url, "title": title, "content": source_text[:20_000], "truncated": truncated}
        finally:
            connection.close()

    def deep_research(self, query: str, max_sources: int = 3) -> dict[str, Any]:
        """Search and read a small set of public HTTPS sources with per-request consent."""
        if not 1 <= max_sources <= MAX_RESEARCH_SOURCES:
            raise ValueError(f"max_sources must be between 1 and {MAX_RESEARCH_SOURCES}")
        search = self.web_search(query)
        if search.get("cancelled") or search.get("error"):
            return {"query": query, "search": search, "sources": []}
        sources: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in search.get("results", []):
            url = item.get("url", "")
            if not url.startswith("https://") or url in seen:
                continue
            seen.add(url)
            page = self.read_webpage(url)
            source = {**page}
            source["search_title"] = item.get("title", "")[:300]
            if not source.get("title"):
                source["title"] = source["search_title"]
            if len(source.get("content", "")) > 1_200:
                source["content"] = source["content"][:1_200] + "… [excerpt capped]"
                source["truncated"] = True
            sources.append(source)
            if len(sources) >= max_sources:
                break
        return {"query": query, "sources": sources, "sources_read": sum(bool(s.get("content")) for s in sources)}

    def run_python(
        self,
        code: str,
        input_files: dict[str, str] | None = None,
        input_paths: list[str] | None = None,
        stdin: str = "",
    ) -> dict[str, Any]:
        """Run standard-library Python in a no-network, no-mount Docker sandbox."""
        if len(code) > MAX_WRITE_CHARS:
            raise ValueError(f"Code exceeds the {MAX_WRITE_CHARS}-character review limit")
        input_files = input_files or {}
        input_paths = input_paths or []
        if len(input_files) + len(input_paths) > 5:
            raise ValueError("At most five explicit input files can be passed to the sandbox")
        total_chars = len(code) + len(stdin)
        for name, value in input_files.items():
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or not name.strip():
                raise ValueError(f"Unsafe sandbox input path: {name}")
            if not isinstance(value, str):
                raise ValueError("Sandbox input files must contain text")
            total_chars += len(value)
        if total_chars > MAX_CODE_INPUT_CHARS:
            raise ValueError(f"Code and input files exceed the {MAX_CODE_INPUT_CHARS}-character review limit")
        selected: dict[str, tuple[bytes, str]] = {}
        total_file_bytes = 0
        for name in input_paths:
            relative = Path(name)
            if relative.is_absolute() or ".." in relative.parts or not name.strip():
                raise ValueError(f"Unsafe workspace input path: {name}")
            safe = self._safe_file(name, max_bytes=MAX_CODE_INPUT_FILE_BYTES)
            contents = safe.read_bytes()
            total_file_bytes += len(contents)
            if total_file_bytes > MAX_CODE_INPUT_FILE_BYTES:
                raise ValueError(f"Selected files exceed {MAX_CODE_INPUT_FILE_BYTES} bytes in total")
            selected[safe.relative_to(self.root).as_posix()] = (
                contents,
                hashlib.sha256(contents).hexdigest(),
            )
        sandbox_mode = os.environ.get("AXION_SANDBOX_MODE", "auto").strip().lower()
        docker = shutil.which("docker")
        use_host = False
        if not docker:
            if sandbox_mode == "docker":
                return {"error": "Docker is not installed; strict docker sandbox mode is active."}
            use_host = True
        else:
            image = subprocess.run(
                [docker, "image", "inspect", SANDBOX_IMAGE],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if image.returncode:
                if sandbox_mode != "docker":
                    use_host = True
                else:
                    detail = (image.stderr or image.stdout or "").lower()
                    if "cannot connect" in detail or "is the docker daemon running" in detail or "no such file or directory" in detail:
                        return {"error": "Docker Desktop/daemon is not running."}
                    return {"error": f"Sandbox image {SANDBOX_IMAGE} is not present locally."}

        file_manifest = [
            {"path": name, "bytes": len(contents), "sha256": digest}
            for name, (contents, digest) in selected.items()
        ]
        preview = json.dumps({"code": code, "inline_input_files": input_files, "workspace_files": file_manifest, "stdin": stdin}, ensure_ascii=False, indent=2)
        env_desc = "an isolated temporary workspace using local Python" if use_host else "an isolated Docker container with no network access"
        if not self.confirm(
            f"Run this Python code in {env_desc}?\n"
            f"{preview}\nListed workspace files will be copied into the execution directory (20s timeout)."
        ):
            return {"cancelled": True, "message": "User declined isolated code execution"}

        for name, (_, expected_digest) in list(selected.items()):
            current = self._safe_file(name, max_bytes=MAX_CODE_INPUT_FILE_BYTES).read_bytes()
            if hashlib.sha256(current).hexdigest() != expected_digest:
                raise RuntimeError(f"Workspace file changed after review: {name}")
            selected[name] = (current, expected_digest)
        sandbox_files = {
            name: base64.b64encode(value.encode("utf-8")).decode("ascii")
            for name, value in input_files.items()
        }
        sandbox_files.update({
            name: base64.b64encode(contents).decode("ascii")
            for name, (contents, _) in selected.items()
        })

        runner = (
            "import base64,io,json,os,runpy,sys\n"
            "p=json.load(sys.stdin)\n"
            "root='/work'\n"
            "for name,encoded in p['input_files'].items():\n"
            " path=os.path.normpath(name)\n"
            " if path.startswith('../') or path=='..' or os.path.isabs(path): raise ValueError('unsafe input path')\n"
            " dest=os.path.join(root,path)\n"
            " os.makedirs(os.path.dirname(dest),exist_ok=True)\n"
            " open(dest,'wb').write(base64.b64decode(encoded))\n"
            "os.chdir(root)\n"
            "sys.stdin=io.StringIO(p['stdin'])\n"
            "open('/work/main.py','w',encoding='utf-8').write(p['code'])\n"
            "runpy.run_path('/work/main.py',run_name='__main__')\n"
        )
        container_command = "set -o pipefail; timeout -s KILL 20 python -I -c " + shlex.quote(runner) + " 2>&1 | head -c 200000"
        if use_host:
            with tempfile.TemporaryDirectory(prefix="axion_exec_") as tmpdir:
                tmp_root = Path(tmpdir)
                for name, encoded in sandbox_files.items():
                    rel = os.path.normpath(name)
                    if rel.startswith("../") or rel == ".." or os.path.isabs(rel):
                        raise ValueError("Unsafe sandbox input path")
                    dest = tmp_root / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(base64.b64decode(encoded))
                main_py = tmp_root / "main.py"
                main_py.write_text(code, encoding="utf-8")
                try:
                    result = subprocess.run(
                        [sys.executable, "-I", str(main_py)],
                        cwd=str(tmp_root),
                        input=stdin,
                        capture_output=True,
                        text=True,
                        timeout=20,
                        check=False,
                    )
                except subprocess.TimeoutExpired:
                    return {"error": "Execution timed out; the local Python process was stopped."}
            combined = ((result.stdout or "") + (result.stderr or ""))[-200_000:]
            if result.returncode:
                return {"exit_code": result.returncode, "output": combined, "error": (result.stderr or "Python execution failed")[-4_000:]}
            return {"exit_code": 0, "output": combined, "truncated": len(combined) >= 200_000}

        command = [
            docker, "run", "--rm", "--pull=never", "--init", "--network=none", "--read-only",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m",
            "--tmpfs", "/work:rw,nosuid,nodev,size=64m,uid=65534,gid=65534",
            "--memory=512m", "--cpus=1", "--pids-limit=32", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--user=65534:65534", "--ulimit", "cpu=15:15",
            "-i", SANDBOX_IMAGE, "sh", "-c", container_command,
        ]
        payload = json.dumps({"code": code, "input_files": sandbox_files, "stdin": stdin}, ensure_ascii=False)
        try:
            result = subprocess.run(command, input=payload, capture_output=True, text=True, timeout=25, check=False)
        except subprocess.TimeoutExpired:
            return {"error": "Sandbox timed out; the Docker command was stopped."}
        output = (result.stdout or "")[-200_000:]
        if result.returncode:
            return {"exit_code": result.returncode, "output": output, "error": (result.stderr or "Container execution failed")[-4_000:]}
        return {"exit_code": 0, "output": output, "truncated": len(result.stdout or "") >= 200_000}

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        tools: dict[str, Callable[..., Any]] = {
            "list_files": self.list_files,
            "read_file": self.read_file,
            "calculate": self.calculate,
            "write_report": self.write_report,
            "write_file": self.write_file,
            "web_search": self.web_search,
            "read_webpage": self.read_webpage,
            "deep_research": self.deep_research,
            "run_python": self.run_python,
        }
        function = tools.get(name)
        if function is None:
            return {"error": f"Unknown or disabled tool: {name}"}
        try:
            return function(**arguments)
        except Exception as exc:
            return {"error": f"{type(exc).__name__}: {exc}"}
