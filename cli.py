"""Simple CLI for the annotation guideline RAG chatbot."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from eval.run_eval import format_report, run_evaluation
from rag.chatbot import GuidelineChatbot
from rag.ingest import IngestionError, load_or_build_index

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_GUIDELINES_DIR = BASE_DIR / "data" / "guidelines"
DEFAULT_INDEX_PATH = BASE_DIR / "index" / "guideline_index.json"
DEFAULT_EVAL_PATH = BASE_DIR / "eval" / "test_questions.json"


def _build_chatbot(guidelines_dir: Path, index_path: Path, rebuild: bool = False) -> GuidelineChatbot:
    sections = load_or_build_index(guidelines_dir, index_path=index_path, rebuild=rebuild)
    return GuidelineChatbot(sections)


def _print_response(bot: GuidelineChatbot, query: str, debug: bool = False) -> None:
    resp = bot.ask(query)
    print(f"\nAnswer:\n{resp.answer}")
    if resp.citations:
        print(f"Citations: {', '.join(resp.citations)}")
    if debug:
        print(f"Debug: covered={resp.is_covered} | reason={resp.reason}")
        for idx, res in enumerate(resp.results, start=1):
            print(
                f"  #{idx} {res.section.citation} "
                f"(score={res.score:.3f}, bm25={res.bm25:.2f}, "
                f"idf_cov={res.idf_coverage:.2f}, char={res.char_sim:.2f}, "
                f"matched={list(res.matched_terms)})"
            )


def _run_chat(bot: GuidelineChatbot, debug: bool = False) -> int:
    print("Annotation Guideline RAG Chatbot")
    print(f"Loaded {len(bot.sections)} sections. Ask a question (type 'exit' or 'quit' to stop).\n")
    while True:
        try:
            query = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            return 0

        if not query:
            print("Please enter a question (or type 'exit' to quit).")
            continue
        if query.lower() in {"exit", "quit", "q"}:
            print("Goodbye.")
            return 0

        _print_response(bot, query, debug=debug)
        print()


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="RAG chatbot over annotation guideline documents (read-only inputs)."
    )
    parser.add_argument(
        "--guidelines",
        type=Path,
        default=DEFAULT_GUIDELINES_DIR,
        help="Path to guideline directory (read-only; default: data/guidelines).",
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=DEFAULT_INDEX_PATH,
        help="Path to generated index JSON (default: index/guideline_index.json).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Show retrieval scores and abstention reasons.",
    )

    subparsers = parser.add_subparsers(dest="command")

    subparsers.add_parser("chat", help="Start interactive chat mode (default).")

    ask_parser = subparsers.add_parser("ask", help="Ask a single question.")
    ask_parser.add_argument("question", type=str, help="Question about the guidelines.")

    eval_parser = subparsers.add_parser("eval", help="Run the 30-question accuracy evaluation.")
    eval_parser.add_argument(
        "--questions",
        type=Path,
        default=DEFAULT_EVAL_PATH,
        help="Path to evaluation JSON file (default: eval/test_questions.json).",
    )
    eval_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print per-question pass/fail details.",
    )

    subparsers.add_parser("reindex", help="Rebuild the separate JSON index from input files.")

    ui_parser = subparsers.add_parser("ui", help="Launch the local web UI in your browser.")
    ui_parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1).")
    ui_parser.add_argument("--port", type=int, default=8842, help="Port to bind (default: 8842).")
    ui_parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the browser.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command or "chat"

    try:
        if command == "ui":
            from ui import serve

            return serve(
                host=args.host,
                port=args.port,
                guidelines_dir=args.guidelines,
                index_path=args.index,
                eval_path=DEFAULT_EVAL_PATH,
                open_browser=not args.no_browser,
            )

        if command == "reindex":
            sections = load_or_build_index(args.guidelines, index_path=args.index, rebuild=True)
            print(f"Rebuilt index with {len(sections)} sections at: {args.index}")
            return 0

        bot = _build_chatbot(args.guidelines, args.index)

        if command == "ask":
            _print_response(bot, args.question, debug=args.debug)
            return 0

        if command == "eval":
            report = run_evaluation(bot, args.questions)
            print(format_report(report, verbose=args.verbose))
            return 0

        return _run_chat(bot, debug=args.debug)
    except (IngestionError, FileNotFoundError, ValueError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
