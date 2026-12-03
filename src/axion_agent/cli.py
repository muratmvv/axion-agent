from __future__ import annotations

from .config import load_or_init_user_config

import argparse
import sys

from .agent import AxionAgent
from .config import Settings


def safe_terminal_text(text: str) -> str:
    """Escape terminal control characters from model, tool, and file content."""
    rendered = []
    for char in text:
        codepoint = ord(char)
        if char in "\n\t":
            rendered.append(char)
        elif codepoint < 32 or 0x7F <= codepoint <= 0x9F:
            rendered.append(f"\\u{codepoint:04x}")
        else:
            rendered.append(char)
    return "".join(rendered)


def main() -> int:
    load_or_init_user_config()
    parser = argparse.ArgumentParser(description="Run Axion locally. Model prompts are sent to the configured model runtime.")
    parser.add_argument("task", nargs="*", help="Task for Axion; omit to start an interactive prompt")
    parser.add_argument("--web", action="store_true", help="Start the loopback-only local web chat")
    parser.add_argument("--port", type=int, default=8765, help="Local web chat port (default: 8765)")
    args = parser.parse_args()
    settings = Settings.from_environment()

    def confirm(question: str) -> bool:
        print(f"\n[Permission required] {safe_terminal_text(question)}")
        return input("Approve? [y/N] ").strip().lower() in {"y", "yes"}

    def progress(message: str) -> None:
        print(f"\n{safe_terminal_text(message)}")

    agent = AxionAgent(settings, confirm=confirm, on_step=progress)
    if args.web:
        from .webui import serve

        try:
            serve(agent, port=args.port)
        except OSError as exc:
            print(f"Local UI could not start: {safe_terminal_text(str(exc))}", file=sys.stderr)
            return 1
        return 0

    def run_task(task: str) -> int:
        if not task:
            print("Task cannot be empty.", file=sys.stderr)
            return 2
        try:
            print("\nAxion is running. Prompts and file contents stay within your configured runtime.")
            print(f"\nAxion> {safe_terminal_text(agent.run(task))}")
            return 0
        except Exception as exc:
            print(f"Axion execution failed: {type(exc).__name__}: {safe_terminal_text(str(exc))}", file=sys.stderr)
            return 1

    if args.task:
        return run_task(" ".join(args.task).strip())

    print("Axion interactive session started. Type /exit to quit or /clear to reset context.")
    while True:
        try:
            task = input("\nYou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAxion session closed.")
            break
        if task == "/exit":
            break
        if task == "/clear":
            agent.reset()
            print("Conversation context cleared.")
            continue
        if task:
            run_task(task)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
