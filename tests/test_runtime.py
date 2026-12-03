import json
import http.client
import re
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from pathlib import Path
import urllib.parse
from unittest.mock import patch

from axion_agent.agent import AxionAgent
from axion_agent.config import Settings
from axion_agent.cli import safe_terminal_text
from axion_agent.model import parse_tool_calls
from axion_agent.tools import ToolBox
from axion_agent.webui import WebUIState, make_server


class FakeModel:
    def __init__(self):
        self.calls = 0

    def generate(self, messages):
        self.calls += 1
        if self.calls == 1:
            return '<tool_call>{"name":"calculate","arguments":{"expression":"2+2"}}</tool_call>'
        self.assert_tool_result(messages)
        return "Result is 4."

    @staticmethod
    def assert_tool_result(messages):
        assert any("[Axion tool result: calculate]" in message["content"] for message in messages)


class ConversationReplyModel:
    def __init__(self, answer):
        self.answer = answer

    def generate(self, messages):
        return self.answer


class AxionRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.settings = Settings(workspace=self.root, max_steps=3)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_tool_loop_returns_answer_after_calculation(self):
        agent = AxionAgent(self.settings, model=FakeModel())
        self.assertEqual(agent.run("2+2"), "Result is 4.")

    def test_agent_keeps_recent_turns_and_can_reset(self):
        class ConversationModel:
            def __init__(self):
                self.calls = 0
            def generate(self, messages):
                self.calls += 1
                if self.calls == 1:
                    return "First response."
                self.assert_previous_turn(messages)
                return "Second response."
            @staticmethod
            def assert_previous_turn(messages):
                assert any(item["content"] == "First task" for item in messages)
                assert any(item["content"] == "First response." for item in messages)

        agent = AxionAgent(self.settings, model=ConversationModel())
        self.assertEqual(agent.run("First task"), "First response.")
        self.assertEqual(agent.run("Second task"), "Second response.")
        agent.reset()
        self.assertEqual(len(agent.messages), 1)

    def test_run_history_is_off_by_default_and_local_when_enabled(self):
        default_agent = AxionAgent(self.settings, model=ConversationReplyModel("local answer"))
        default_agent.run("private prompt")
        self.assertFalse((self.root / "axion_runs").exists())
        enabled = Settings(workspace=self.root, max_steps=2, save_runs=True)
        agent = AxionAgent(enabled, model=ConversationReplyModel("saved answer"))
        agent.run("audited local task")
        log = next((self.root / "axion_runs").glob("*.jsonl"))
        events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(events[0]["task"], "audited local task")
        self.assertEqual(events[-1]["type"], "task_finished")

    def test_file_access_is_confined_to_workspace(self):
        outside = self.root.parent / (self.root.name + "-outside.txt")
        outside.write_text("private", encoding="utf-8")
        try:
            toolbox = ToolBox(self.settings)
            result = toolbox.execute("read_file", {"path": "../" + outside.name})
            self.assertIn("error", result)
        finally:
            outside.unlink(missing_ok=True)

    def test_large_source_files_can_be_read_in_line_ranges(self):
        source = self.root / "app.ts"
        source.write_text("".join(f"line {number}\n" for number in range(1, 401)), encoding="utf-8")
        toolbox = ToolBox(self.settings)
        result = toolbox.read_file("app.ts", start_line=101, max_lines=3)
        self.assertEqual(result["start_line"], 101)
        self.assertIn("line 101", result["content"])
        self.assertIn("line 103", result["content"])
        self.assertNotIn("line 100", result["content"])

    def test_file_listing_skips_dependency_and_build_folders(self):
        source = self.root / "src" / "main.ts"
        source.parent.mkdir()
        source.write_text("const answer = 42", encoding="utf-8")
        dependency = self.root / "node_modules" / "sample" / "README.md"
        dependency.parent.mkdir(parents=True)
        dependency.write_text("third party", encoding="utf-8")
        git_file = self.root / ".git" / "notes.md"
        git_file.parent.mkdir()
        git_file.write_text("git metadata", encoding="utf-8")
        result = ToolBox(self.settings).list_files()
        self.assertIn("src/main.ts", result["files"])
        self.assertNotIn("node_modules/sample/README.md", result["files"])
        self.assertNotIn(".git/notes.md", result["files"])

    def test_large_csv_is_listed_and_can_be_selected_for_local_sandbox(self):
        source = self.root / "large.csv"
        source.write_text("x" * 300_000, encoding="utf-8")
        toolbox = ToolBox(self.settings, confirm=lambda _: False)
        self.assertIn("large.csv", toolbox.list_files()["files"])
        with patch("axion_agent.tools.shutil.which", return_value="/usr/bin/docker"), patch(
            "axion_agent.tools.subprocess.run",
            return_value=SimpleNamespace(returncode=0, stderr="", stdout="[]"),
        ):
            result = toolbox.run_python("print('analyze')", input_paths=["large.csv"])
        self.assertTrue(result["cancelled"])

    def test_report_requires_approval_and_never_overwrites(self):
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or True)
        result = toolbox.write_report("summary", "Exact reviewable content")
        self.assertTrue(Path(result["created"]).exists())
        self.assertIn("Exact reviewable content", prompts[0])
        with self.assertRaises(FileExistsError):
            toolbox.write_report("summary.md", "replacement")

    def test_code_file_write_shows_diff_and_confines_path(self):
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or True)
        result = toolbox.write_file("src/hello.py", "print('hello')\n")
        self.assertEqual(result["created"], "src/hello.py")
        self.assertIn("print('hello')", prompts[0])
        with self.assertRaises(ValueError):
            toolbox.write_file("../../outside.py", "print('unsafe')")

    def test_existing_file_change_requires_full_diff_approval(self):
        source = self.root / "app.py"
        source.write_text("print('old')\n", encoding="utf-8")
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or True)
        result = toolbox.write_file("app.py", "print('new')\n")
        self.assertEqual(result["updated"], "app.py")
        self.assertIn("-print('old')", prompts[0])
        self.assertIn("+print('new')", prompts[0])
        self.assertEqual(source.read_text(encoding="utf-8"), "print('new')\n")

    def test_external_search_shows_exact_query_before_network_use(self):
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or False)
        result = toolbox.web_search("private-safe search")
        self.assertTrue(result["cancelled"])
        self.assertIn("private-safe search", prompts[0])

    def test_search_result_parser_unwraps_duckduckgo_redirects(self):
        from axion_agent.tools import _SearchResults
        target = "https://example.org/research?a=1&b=2"
        redirect = "https://duckduckgo.com/l/?uddg=" + urllib.parse.quote(target, safe="")
        parser = _SearchResults()
        parser.feed(f'<a href="{redirect}" rel="nofollow" class="result__a">Research <b>source</b></a>')
        self.assertEqual(parser.results[0]["title"], "Research source")
        self.assertEqual(ToolBox._unwrap_search_url(parser.results[0]["href"]), target)

    def test_page_read_requires_exact_url_approval_and_https(self):
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or False)
        result = toolbox.read_webpage("https://example.com/research")
        self.assertTrue(result["cancelled"])
        self.assertIn("https://example.com/research", prompts[0])
        with self.assertRaises(ValueError):
            toolbox.read_webpage("http://127.0.0.1/")

    def test_page_reader_rejects_private_ip_addresses(self):
        with self.assertRaises(ValueError):
            ToolBox._public_addresses("127.0.0.1")

    def test_deep_research_reads_capped_https_sources_and_keeps_citations(self):
        toolbox = ToolBox(self.settings)
        toolbox.web_search = lambda query: {"query": query, "results": [
            {"title": "One", "url": "https://one.example/a"},
            {"title": "Duplicate", "url": "https://one.example/a"},
            {"title": "Insecure", "url": "http://two.example/"},
            {"title": "Two", "url": "https://two.example/b"},
        ]}
        visited = []

        def read(url):
            visited.append(url)
            return {"url": url, "title": "Verified title", "content": "Page text"}

        toolbox.read_webpage = read
        result = toolbox.deep_research("research question", max_sources=2)
        self.assertEqual(visited, ["https://one.example/a", "https://two.example/b"])
        self.assertEqual(result["sources_read"], 2)
        self.assertEqual([source["title"] for source in result["sources"]], ["Verified title", "Verified title"])
        self.assertEqual([source["search_title"] for source in result["sources"]], ["One", "Two"])

    def test_deep_research_respects_source_limit(self):
        toolbox = ToolBox(self.settings)
        with self.assertRaises(ValueError):
            toolbox.deep_research("question", max_sources=5)

    def test_arithmetic_rejects_code_and_traversal(self):
        toolbox = ToolBox(self.settings)
        self.assertIn("error", toolbox.execute("calculate", {"expression": '__import__("os")'}))
        self.assertIn("error", toolbox.execute("read_file", {"path": "../../etc/passwd"}))

    def test_code_runner_strict_docker_mode_blocks_host_fallback(self):
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or True)
        with patch.dict("os.environ", {"AXION_SANDBOX_MODE": "docker"}), patch(
            "axion_agent.tools.shutil.which", return_value=None
        ):
            result = toolbox.run_python("print('must not run on host')")
        self.assertIn("error", result)
        self.assertEqual(prompts, [])

    def test_code_runner_auto_mode_runs_in_isolated_temp_dir_after_approval(self):
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or True)
        with patch("axion_agent.tools.shutil.which", return_value=None):
            result = toolbox.run_python("print('hello_isolated_host')")
        self.assertEqual(result["exit_code"], 0)
        self.assertIn("hello_isolated_host", result["output"])
        self.assertEqual(len(prompts), 1)

    def test_code_runner_rejects_traversing_input_file_names(self):
        toolbox = ToolBox(self.settings)
        with self.assertRaises(ValueError):
            toolbox.run_python("print('x')", input_files={"../secret.txt": "private"})

    def test_sandbox_workspace_files_are_named_and_hashed_before_approval(self):
        source = self.root / "data.csv"
        source.write_text("account,secret\n1,private-value\n", encoding="utf-8")
        prompts = []
        toolbox = ToolBox(self.settings, confirm=lambda prompt: prompts.append(prompt) or False)
        with patch("axion_agent.tools.shutil.which", return_value="/usr/bin/docker"), patch(
            "axion_agent.tools.subprocess.run",
            return_value=SimpleNamespace(returncode=0, stderr="", stdout="[]"),
        ):
            result = toolbox.run_python("print('count rows')", input_paths=["data.csv"])
        self.assertTrue(result["cancelled"])
        self.assertIn("data.csv", prompts[0])
        self.assertIn("sha256", prompts[0])
        self.assertNotIn("private-value", prompts[0])

    def test_parser_handles_json_braces_inside_string(self):
        text = '<tool_call>{"name":"write_report","arguments":{"name":"x","content":"{a}"}}</tool_call>'
        calls = parse_tool_calls(text)
        self.assertEqual(calls[0]["arguments"]["content"], "{a}")

    def test_terminal_output_escapes_control_characters(self):
        self.assertEqual(safe_terminal_text("hello\x1b[31m\x07"), "hello\\u001b[31m\\u0007")

    def test_web_ui_confirmation_waits_for_an_explicit_choice(self):
        state = WebUIState(ConversationReplyModel("unused"))
        decision = []
        worker = threading.Thread(target=lambda: decision.append(state.request_confirmation("Review this exact action")))
        worker.start()
        deadline = time.monotonic() + 1
        while state.snapshot()["pending"] is None and time.monotonic() < deadline:
            time.sleep(0.005)
        pending = state.snapshot()["pending"]
        self.assertIsNotNone(pending)
        self.assertEqual(pending["question"], "Review this exact action")
        self.assertTrue(state.resolve_confirmation(pending["id"], False))
        worker.join(timeout=1)
        self.assertEqual(decision, [False])

    def test_web_ui_binds_only_to_loopback(self):
        state = WebUIState(ConversationReplyModel("unused"))
        server = make_server(state, port=0)
        try:
            self.assertEqual(server.server_address[0], "127.0.0.1")
        finally:
            server.server_close()

    def test_web_ui_http_chat_and_approval_flow(self):
        class ApprovalAgent:
            def run(self, task):
                self.task = task
                if not self.state.request_confirmation("Allow this verified test action?"):
                    return "Declined"
                return "Completed locally"
            def reset(self):
                self.task = None

        agent = ApprovalAgent()
        state = WebUIState(agent)
        agent.state = state
        server = make_server(state, port=0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=2)
        try:
            connection.request("GET", "/")
            page = connection.getresponse()
            self.assertEqual(page.status, 200)
            document = page.read().decode("utf-8")
            token = re.search(r"const TOKEN='([^']+)'", document).group(1)

            connection.request("POST", "/api/task", body='{"task":"inspect local files"}', headers={"Content-Type":"application/json"})
            self.assertEqual(connection.getresponse().status, 403)

            headers = {
                "Content-Type": "application/json",
                "Origin": f"http://127.0.0.1:{server.server_port}",
                "X-Axion-Token": token,
                "Sec-Fetch-Site": "same-origin",
            }
            connection.request("POST", "/api/task", body='{"task":"inspect local files"}', headers=headers)
            self.assertEqual(connection.getresponse().status, 202)

            deadline = time.monotonic() + 2
            pending = None
            while pending is None and time.monotonic() < deadline:
                pending = state.snapshot()["pending"]
                time.sleep(0.01)
            self.assertIsNotNone(pending)
            approval_body = json.dumps({"id": pending["id"], "approved": True})
            connection.request("POST", "/api/approval", body=approval_body, headers=headers)
            self.assertEqual(connection.getresponse().status, 200)

            deadline = time.monotonic() + 2
            while state.snapshot()["busy"] and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertFalse(state.snapshot()["busy"])
            events = state.snapshot()["events"]
            self.assertEqual(events[-1]["content"], "Completed locally")
        finally:
            connection.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=1)


if __name__ == "__main__":
    unittest.main()
