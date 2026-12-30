"""Command line interface.

``ominis search "acme corp"``           one web search, proxies off
``ominis verify acme``                  identity verification across sources
``ominis search "acme corp" --web``     explicitly web-search only
``ominis search acme --usr``            username search using the query
``ominis search acme --usr bob``        username search for bob only
``ominis search acme --web --usr bob``  run both lanes
``ominis username acme --format json``  profile check across platforms
``ominis proxy harvest --validate``     opt in to a fresh proxy pool
``ominis doctor``                       check the local install
``ominis --update`` / ``ominis -up``    check for and install the latest release
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

from . import (__version__, branding, config, email_intel as email_mod,
               engines, report, search, styxnet, username as username_mod)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_ERROR = 1


def _configure_stdio() -> None:
    """Make console output survive titles that are not in the local code page.

    Windows still defaults a redirected console to cp1252. A real result titled
    with an emoji then raised ``UnicodeEncodeError`` and killed the run after
    the work was already done, so the report was never written. Reconfigure
    with ``errors="replace"`` instead: an unprintable glyph becomes ``?`` and
    the search keeps going.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            # A wrapped stream (pytest, an IDE) may refuse; printing still
            # works through its own encoder.
            pass
    if _color_enabled():
        _enable_vt()


# ANSI styling for interactive terminals. Output is plain text whenever the
# stream is redirected (tests, pipes, logs) unless OMINIS_COLOR=always is set.
_ANSI = {
    "reset": "\x1b[0m",
    "bold": "\x1b[1m",
    "dim": "\x1b[2m",
    "gold": "\x1b[38;5;179m",
    "cyan": "\x1b[38;5;80m",
    "green": "\x1b[38;5;78m",
    "blue": "\x1b[38;5;111m",
    "grey": "\x1b[38;5;244m",
    "slate": "\x1b[38;5;109m",
    "amber": "\x1b[38;5;215m",
    "violet": "\x1b[38;5;141m",
    "red": "\x1b[38;5;203m",
}


def _color_enabled(stream=None) -> bool:
    env = os.environ.get("OMINIS_COLOR", "").strip().lower()
    if env in {"0", "false", "no", "off", "never"}:
        return False
    if env in {"1", "true", "yes", "on", "always", "force"}:
        return True
    if os.environ.get("NO_COLOR"):
        return False
    stream = sys.stdout if stream is None else stream
    try:
        if not stream.isatty():
            return False
    except Exception:
        return False
    return os.environ.get("TERM", "").strip().lower() != "dumb"


def _enable_vt() -> None:
    """Turn on ANSI escape processing for the Windows console."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


def _style(text: object, *codes: str, stream=None) -> str:
    value = str(text)
    if not _color_enabled(stream):
        return value
    prefix = "".join(_ANSI[code] for code in codes if code in _ANSI)
    return prefix + value + _ANSI["reset"]


def _print_report_paths(paths: dict) -> None:
    for name, path in paths.items():
        print(f"{_style(name, 'bold', 'gold')}: {_style(path, 'cyan')}")


def _engine_list(value: str) -> tuple[str, ...]:
    return config.parse_engines(value)


def _formats(value: str) -> tuple[str, ...]:
    formats = tuple(part.strip() for part in value.split(",") if part.strip())
    if formats in (("none",), ("raw",)):
        return ()
    allowed = set(config.OUTPUT_FORMATS) | {"all"}
    unknown = [name for name in formats if name not in allowed]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown format(s): {', '.join(unknown)} (use txt,json,csv,md,html,jsonl,all or none)")
    return config.expand_formats(formats)


def _env(name: str, fallback: str = "") -> str:
    return os.environ.get(name, fallback).strip()


def _env_flag(name: str) -> bool:
    return _env(name).lower() in {"1", "true", "yes", "on"}


def _env_flag_default(name: str, fallback: bool) -> bool:
    value = _env(name).lower()
    if not value:
        return fallback
    return value in {"1", "true", "yes", "on"}


def _env_int(name: str, fallback: int) -> int:
    try:
        return int(_env(name) or fallback)
    except ValueError:
        return fallback


def _env_float(name: str, fallback: float) -> float:
    try:
        return float(_env(name) or fallback)
    except ValueError:
        return fallback


def _env_engines() -> tuple[str, ...]:
    try:
        return config.parse_engines(_env("OMINIS_ENGINES") or None)
    except ValueError:
        return config.DEFAULT_ENGINES


def _env_formats() -> tuple[str, ...]:
    try:
        return _formats(_env("OMINIS_FORMATS") or "txt,json")
    except argparse.ArgumentTypeError:
        return ("txt", "json")


def _env_scopes() -> tuple[str, ...]:
    try:
        return _styxnet_scopes(_env("OMINIS_STYXNET_SCOPES")
                               or ",".join(styxnet.DEFAULT_SCOPES))
    except argparse.ArgumentTypeError:
        return styxnet.DEFAULT_SCOPES


def _env_proxies() -> tuple[str, ...]:
    return tuple(part.strip() for part in
                 _env("OMINIS_PROXY_POOL").split(",") if part.strip())


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def _styxnet_engines(value: str) -> int:
    number = int(value)
    if not 1 <= number <= styxnet.MAX_ENGINES:
        raise argparse.ArgumentTypeError(
            f"must be between 1 and {styxnet.MAX_ENGINES}")
    return number


def _styxnet_scopes(value: str) -> tuple[str, ...]:
    chosen = tuple(part.strip() for part in value.split(",") if part.strip())
    unknown = [scope for scope in chosen
               if scope not in styxnet.DEFAULT_SCOPES]
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown scope(s): {', '.join(unknown)} "
            f"(choose from {', '.join(styxnet.DEFAULT_SCOPES)})")
    return chosen or styxnet.DEFAULT_SCOPES


def _email_options(p: argparse.ArgumentParser) -> None:
    p.add_argument("--no-dns", action="store_true",
                   help="skip MX/DNS mail-provider lookup for email checks")
    p.add_argument("--no-gravatar", action="store_true",
                   help="skip public Gravatar profile lookup for email checks")
    p.add_argument("--no-probes", action="store_true",
                   help="skip registration/account-link probes (GitHub commit "
                        "search, Proton keyserver)")
    p.add_argument("--hibp-key", default=_env("HIBP_API_KEY"), metavar="KEY",
                   help="optional Have I Been Pwned API key for breach lookup "
                        "(or HIBP_API_KEY)")


def _source_filters(p: argparse.ArgumentParser) -> None:
    p.add_argument("--platform", action="append", default=None,
                   metavar="NAME_OR_HOST",
                   help="limit username sources to platforms matching a name "
                        "or host (repeatable)")
    p.add_argument("--category", action="append", default=None, metavar="CAT",
                   help="limit username sources to a category (repeatable)")
    p.add_argument("--reliable-only", action="store_true",
                   help="only check the curated reliable platform sources")
    p.add_argument("--max-pages", type=_positive,
                   default=_env_int("OMINIS_MAX_PAGES", 10), metavar="N",
                   help="maximum deduplicated result pages to inspect "
                        "(default: 10)")


class OminisArgumentParser(argparse.ArgumentParser):
    """ArgumentParser that prints the branded banner before every help."""

    def print_help(self, file=None) -> None:  # type: ignore[override]
        if file is None:
            file = sys.stdout
        print(branding.help_banner(__version__), file=file)
        print(file=file)
        super().print_help(file)
        print(file=file)
        print(branding.help_footer(), file=file)


def _styxnet_options(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--styxnet", action=argparse.BooleanOptionalAction,
        default=_env_flag("OMINIS_STYXNET"),
        help="search through WinterGate's StyxNet engine pool instead of "
             "scraping DuckDuckGo/Bing")
    p.add_argument(
        "--styxnet-key", default="", metavar="KEY",
        help="StyxNet sgn_ key or WIC Account API key (64 hex); also "
             "STYXNET_ACCESS_KEY, OMINIS_STYXNET_KEY, "
             "~/.config/ominis/styxnet-key.txt "
             "(%%USERPROFILE%%\\.config\\ominis\\styxnet-key.txt on Windows), "
             "or %%APPDATA%%\\ominis\\styxnet-key.txt")
    p.add_argument(
        "--styxnet-engines", type=_styxnet_engines,
        default=_env_int("OMINIS_STYXNET_ENGINES", 35), metavar="N",
        help=f"engines per StyxNet search, 1-{styxnet.MAX_ENGINES} "
             "(default: 35)")
    p.add_argument(
        "--styxnet-scopes", type=_styxnet_scopes,
        default=_env_scopes(), metavar="LIST",
        help="comma-separated: surface,onion,deep (default: all)")


def build_parser() -> argparse.ArgumentParser:
    parser = OminisArgumentParser(
        prog="ominis",
        description="Ominis OSINT Identity Verification Engine: discover "
                    "online mentions, verify usernames and profiles across "
                    "over 12,500 platform sources, inspect page evidence, and "
                    "build investigation cases. Proxies are off unless you "
                    "ask for them.",
        epilog="Start with 'ominis doctor' and 'ominis search \"example\"'. "
               "Full command reference: docs/COMMANDS.md (CSV: "
               "docs/COMMANDS.csv).")
    parser.add_argument("--version", action="version",
                        version=f"Ominis OSINT Identity Verification Engine {__version__}")
    parser.add_argument(
        "--update", "-up", action="store_true", dest="update",
        help="check PyPI and the GitHub release feed for a newer Ominis-OSINT "
             "and upgrade this install automatically with pip "
             "(same as 'ominis update')")
    sub = parser.add_subparsers(dest="command",
                                parser_class=OminisArgumentParser)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--proxy", action="append", default=None, metavar="URL",
                       help="proxy endpoint (repeatable); off by default")
        p.add_argument("--proxy-file", metavar="FILE",
                       help="read proxy endpoints from a file")
        p.add_argument("--timeout", type=float,
                       default=_env_float("OMINIS_TIMEOUT", 15.0),
                       help="seconds per request (default: 15)")
        p.add_argument("--no-verify", action="store_true",
                       help="skip TLS verification (not recommended)")
        p.add_argument("--use-env-proxy", action="store_true",
                       help="honour HTTP_PROXY/HTTPS_PROXY/ALL_PROXY; off by default")
        p.add_argument("--format", type=_formats, default=_env_formats(),
                       help="comma-separated: txt,json,csv,md, or none for no files")
        p.add_argument("--out", default=_env("OMINIS_OUTPUT_DIR") or "Results",
                       metavar="DIR",
                       help="results directory (default: Results)")
        p.add_argument("--case", default=_env("OMINIS_CASE", ""), metavar="PATH",
                       help="import JSON report into a local investigation case")

    search_cmd = sub.add_parser(
        "search", help="search the web, a username or an email address",
        description="Run the local web-search lane, the username lane, or "
                    "both. Email-only runs need no query. StyxNet is opt-in "
                    "with --styxnet.")
    search_cmd.add_argument("query", nargs="*",
                            help="query text (optional when --email or "
                                 "--username is used alone)")
    search_cmd.add_argument(
        "--web", action=argparse.BooleanOptionalAction, default=None,
        help="run the web search lane (default when no username/email flag is "
             "given; combine with --username/--email to run both lanes)")
    search_cmd.add_argument(
        "--username", "--usr", "--verify", dest="username", nargs="?",
        const="", default=None, metavar="USERNAME",
        help="check a username across platforms; if no value is given the "
             "input query is used. Runs username-only unless --web is also "
             "given")
    search_cmd.add_argument(
        "--email", action="append", nargs="+", default=None, metavar="ADDRESS",
        help="validate/resolve one or more email addresses (repeatable, "
             "comma-separated or space-separated). Can be used by itself "
             "without a query or web search")
    _email_options(search_cmd)
    search_cmd.add_argument("--engine", type=_engine_list,
                            default=_env_engines(),
                            help="comma-separated engines: duckduckgo,bing,serpbase")
    search_cmd.add_argument("--lang", default=_env("OMINIS_LANGUAGE"),
                            metavar="CODE", help="language code, e.g. en")
    search_cmd.add_argument("--country", default=_env("OMINIS_COUNTRY"),
                            metavar="CODE", help="country code, e.g. US")
    search_cmd.add_argument("--since", default=_env("OMINIS_SINCE"),
                            metavar="YYYY-MM-DD")
    search_cmd.add_argument("--until", default=_env("OMINIS_UNTIL"),
                            metavar="YYYY-MM-DD")
    search_cmd.add_argument("--max-results", type=_positive,
                            default=_env_int("OMINIS_MAX_RESULTS", 50))
    search_cmd.add_argument("--serpbase-key", default="",
                            help="SerpBase API key (or SERPBASE_API_KEY)")
    _styxnet_options(search_cmd)
    search_cmd.add_argument(
        "--scan-pages", action=argparse.BooleanOptionalAction,
        default=_env_flag_default("OMINIS_SCAN_PAGES", True),
        help="read result pages and record page-level evidence (default: on)")
    search_cmd.add_argument(
        "--scan-limit", type=_positive,
        default=_env_int("OMINIS_SCAN_LIMIT", 10), metavar="N",
        help="number of result pages to inspect (default: 10)")
    search_cmd.add_argument("--quiet", action="store_true",
                            help="do not print each result")
    _source_filters(search_cmd)
    common(search_cmd)

    user_cmd = sub.add_parser(
        "username", aliases=["usr", "verify"],
        help="verify a username across platforms",
        description="Sweep the platform catalog, then inspect web results "
                    "with the optional StyxNet-first lane. Proxies are off "
                    "unless explicitly requested.")
    user_cmd.add_argument("username")
    user_cmd.add_argument("--urls", metavar="FILE",
                          help="platform URL template list")
    user_cmd.add_argument("--concurrency", type=_positive,
                          default=username_mod.DEFAULT_CONCURRENCY)
    user_cmd.add_argument("--all", action="store_true",
                          help="write every checked URL, not only matches")
    user_cmd.add_argument("--quiet", action="store_true")
    user_cmd.add_argument("--max-results", type=_positive,
                          default=_env_int("OMINIS_MAX_RESULTS", 50),
                          metavar="N",
                          help="maximum deduplicated web results to keep "
                               "(default: 50)")
    _styxnet_options(user_cmd)
    _source_filters(user_cmd)
    common(user_cmd)

    email_cmd = sub.add_parser(
        "email", aliases=["eml"],
        help="validate and resolve email addresses",
        description="Validate syntax, IDN/type, typo suggestions, MX/mail "
                    "provider, optional Gravatar, HIBP and read-only probes.")
    email_cmd.add_argument("addresses", nargs="*",
                           help="email address(es); space, comma or newline separated")
    email_cmd.add_argument("--json", action="store_true", dest="as_json",
                           help="print machine-readable JSON")
    email_cmd.add_argument("--out", default=_env("OMINIS_OUTPUT_DIR") or "Results",
                           metavar="DIR", help="results directory (default: Results)")
    email_cmd.add_argument("--format", type=_formats, default=_env_formats(),
                           help="comma-separated report formats, or none")
    email_cmd.add_argument("--timeout", type=float,
                           default=_env_float("OMINIS_TIMEOUT", 15.0),
                           help="seconds per request (default: 15)")
    _email_options(email_cmd)

    proxy_cmd = sub.add_parser("proxy", help="proxy pool tools (opt-in)")
    proxy_sub = proxy_cmd.add_subparsers(
        dest="proxy_action", required=True,
        parser_class=OminisArgumentParser)
    harvest = proxy_sub.add_parser(
        "harvest", help="download and validate proxies",
        description="Download free proxy candidates, optionally validate "
                    "them, and save the working pool. Off unless you run it.")
    harvest.add_argument("--limit", type=_positive, default=200)
    harvest.add_argument("--out", default="config/valid_proxies.txt")
    harvest.add_argument("--no-validate", action="store_true",
                         help="save candidates without checking them")

    doctor = sub.add_parser(
        "doctor", help="check the local installation, StyxNet key and quota",
        description="Check the install, platform catalog, TLS bundle, direct "
                    "HTTPS, StyxNet key source/kind and local courtesy quota.")
    doctor.add_argument("--json", action="store_true", dest="as_json",
                        help="print machine-readable doctor output")

    update_cmd = sub.add_parser(
        "update", help="check for a newer release and update automatically",
        description="Compare the installed Ominis-OSINT version with PyPI and "
                    "the GitHub release feed, then upgrade this Python "
                    "environment with pip when a newer release exists. "
                    "Shortcut: 'ominis --update' or 'ominis -up'.")
    update_cmd.add_argument("--timeout", type=float, default=15.0,
                            help="seconds per release lookup (default: 15)")
    update_cmd.add_argument("--use-env-proxy", action="store_true",
                            help="honour HTTP_PROXY/HTTPS_PROXY/ALL_PROXY for "
                                 "the release lookup; off by default")

    case_cmd = sub.add_parser("case", help="manage a local investigation case workspace")
    case_sub = case_cmd.add_subparsers(
        dest="case_action", required=True,
        parser_class=OminisArgumentParser)
    case_init = case_sub.add_parser("init", help="create a new case directory/file")
    case_init.add_argument("path", help="case directory or case.json path")
    case_init.add_argument("--name", default="", help="case name (default: directory name)")
    case_add = case_sub.add_parser("add", help="import a JSON report into a case")
    case_add.add_argument("case", help="case directory or case.json path")
    case_add.add_argument("report", help="path to an Ominis JSON report")
    case_add.add_argument("--label", default="", help="optional source label")
    case_note = case_sub.add_parser("note", help="add an investigator note to a case")
    case_note.add_argument("case", help="case directory or case.json path")
    case_note.add_argument("--text", required=True, help="note text")
    case_show = case_sub.add_parser("show", help="show case summary")
    case_show.add_argument("case", help="case directory or case.json path")
    case_show.add_argument("--json", action="store_true", dest="as_json", help="print machine-readable summary")
    case_report = case_sub.add_parser("report", help="export a merged case report")
    case_report.add_argument("case", help="case directory or case.json path")
    case_report.add_argument("--format", type=_formats, default=("json","md","html"),
                             help="comma-separated: txt,json,csv,md,html,jsonl,all")
    case_report.add_argument("--out", default="", help="output directory (default: <case>/exports)")
    case_pivots = case_sub.add_parser("pivots", help="suggest next pivots from case entities")
    case_pivots.add_argument("case", help="case directory or case.json path")
    case_pivots.add_argument("--limit", type=int, default=25, help="max pivots to show")
    case_pivots.add_argument("--json", action="store_true", dest="as_json", help="print machine-readable pivots")
    case_export = case_sub.add_parser("export", help="export full case JSON (metadata + merged observations)")
    case_export.add_argument("case", help="case directory or case.json path")
    case_export.add_argument("--out", default="", help="output file path (default: <case>/exports/<name>.case.json)")
    case_bundle = case_sub.add_parser("bundle", help="package a case and its original reports")
    case_bundle.add_argument("case", help="case directory or case.json path")
    case_bundle.add_argument("--out", required=True, help="output ZIP path")
    case_verify = case_sub.add_parser("verify", help="check an exported case bundle")
    case_verify.add_argument("bundle", help="bundle ZIP path")
    case_open = case_sub.add_parser("open", help="re-open a case and show its summary")
    case_open.add_argument("case", help="case directory or case.json path")
    case_open.add_argument("--json", action="store_true", dest="as_json", help="print machine-readable summary")
    case_list = case_sub.add_parser("list", help="list cases under a workspace root")
    case_list.add_argument("root", nargs="?", default=".", help="workspace root to scan (default: current directory)")
    case_list.add_argument("--json", action="store_true", dest="as_json", help="print machine-readable list")
    case_graph = case_sub.add_parser("graph", help="export an interactive entity-link graph for a case")
    case_graph.add_argument("case", help="case directory or case.json path")
    case_graph.add_argument("--format", choices=("html", "json"), default="html",
                            help="graph output format (default: html)")
    case_graph.add_argument("--out", default="", help="output file (default: <case>/exports/<name>-graph.<format>)")
    case_graph.add_argument("--max-records", type=int, default=80,
                            help="maximum web-record nodes to include (default: 80)")
    case_timeline = case_sub.add_parser("timeline", help="show a case activity timeline")
    case_timeline.add_argument("case", help="case directory or case.json path")
    case_timeline.add_argument("--json", action="store_true", dest="as_json", help="print machine-readable timeline")
    case_timeline.add_argument("--limit", type=int, default=200, help="maximum events to show (default: 200)")

    help_cmd = sub.add_parser(
        "help", help="show branded help for a command or subcommand",
        description="Example: 'ominis help search' or 'ominis help case init'.")
    help_cmd.add_argument("topic", nargs="*", metavar="COMMAND",
                          help="command path to explain (omit for top-level help)")
    return parser


def _help_parser_for(parser: argparse.ArgumentParser,
                     topic: list[str]) -> argparse.ArgumentParser | None:
    current = parser
    for name in topic:
        action = next((item for item in current._actions
                       if isinstance(item, argparse._SubParsersAction)), None)
        if action is None:
            return None
        choices = action.choices or {}
        if name in choices:
            current = choices[name]
            continue
        matches = [choices[key] for key in choices if key.startswith(name)]
        if len(matches) != 1:
            return None
        current = matches[0]
    return current


def _gather_proxies(args: argparse.Namespace) -> tuple[str, ...]:
    entries = list(getattr(args, "proxy", None) or [])
    proxy_file = getattr(args, "proxy_file", None)
    if not entries and not proxy_file:
        entries.extend(_env_proxies())
    if proxy_file:
        entries.extend(config.load_proxy_file(proxy_file))
    return tuple(entries)


def _check_out_dir(path: str | Path) -> None:
    """Fail before the network when reports cannot be written.

    Without this, ``--out`` pointing at an existing file ran the whole search
    and then crashed with a raw ``FileExistsError`` traceback.
    """
    target = Path(path)
    if target.exists() and not target.is_dir():
        raise ValueError(f"output path is not a directory: {target}")


def _check_proxies(proxies: tuple[str, ...]) -> None:
    """Reject a malformed endpoint before a request is attempted.

    Search used to hand the bad value to each engine and finish with exit 1
    and a generic warning, while username exited 2 with a clear message.
    Validate once so both commands fail the same way.
    """
    from .tools_handler import _normalize_proxy_pool

    _normalize_proxy_pool(proxies)


def _print_record(record: engines.Result) -> None:
    tag = _style(f"[{record.engine}]", "bold", "gold")
    print(f"{tag} {_style(record.title, 'bold')}")
    print(f"  {_style(record.url, 'cyan')}")
    if record.snippet:
        print(f"  {_style(record.snippet[:200], 'dim')}")


def _print_correlation(outcome: object) -> None:
    """Print identity clusters and suggested pivots for a username report."""
    clusters = list(getattr(outcome, "clusters", None) or [])
    pivots = list(getattr(outcome, "pivots", None) or [])
    if clusters:
        print(f"{_style('Identity clusters:', 'bold', 'violet')} {len(clusters)}")
        for cluster in clusters:
            members = ", ".join(
                str(member.get("platform") or member.get("profile_url") or "")
                for member in cluster.get("profiles", []))
            reasons = ", ".join(
                f"{reason.get('kind')}={reason.get('value')}"
                for reason in cluster.get("reasons", []))
            print(f"  cluster {cluster.get('cluster_id')} "
                  f"(confidence {cluster.get('confidence')}): {members} "
                  f"[{reasons}]")
    if pivots:
        shown = ", ".join(
            f"{pivot.get('kind')}:{pivot.get('value')}"
            for pivot in pivots[:12])
        more = f" (+{len(pivots) - 12} more)" if len(pivots) > 12 else ""
        print(f"{_style('Suggested pivots:', 'bold', 'gold')} {_style(shown, 'cyan')}{more}")


def _username_lane(args: argparse.Namespace, username: str,
                   proxies: tuple[str, ...],
                   *, header: bool = False) -> int:
    """Run the username search lane (platform catalog + live pipeline)."""
    if header:
        print(f"Username search: {username}")
    try:
        use_styxnet = bool(getattr(args, "styxnet", False))
        key_arg = getattr(args, "styxnet_key", "") or (
            username_mod.config_styxnet_key() if use_styxnet else "")
        early = username_mod.run  # keep monkeypatch surface on username_mod
        filters = {
            "categories": getattr(args, "category", None),
            "platform_filter": getattr(args, "platform", None),
            "reliable_only": bool(getattr(args, "reliable_only", False)),
        }
        if getattr(args, "urls", None):
            raise ValueError("--urls cannot be combined with --platform/"
                             "--category/--reliable-only")
        outcome = asyncio.run(early(
            username, platforms=None,
            concurrency=username_mod.DEFAULT_CONCURRENCY,
            timeout=args.timeout, proxies=proxies,
            verify_tls=not args.no_verify,
            use_env_proxy=args.use_env_proxy,
            progress=None if args.quiet else _print_hit,
            use_styxnet=use_styxnet,
            styxnet_key=key_arg,
            styxnet_endpoint=(_env("OMINIS_STYXNET_ENDPOINT")
                              or styxnet.DEFAULT_ENDPOINT),
            styxnet_engines=int(getattr(args, "styxnet_engines", 35) or 35),
            styxnet_scopes=tuple(getattr(args, "styxnet_scopes", None)
                                 or styxnet.DEFAULT_SCOPES),
            max_pages=int(getattr(args, "max_pages", 10) or 10),
            max_results=int(getattr(args, "max_results", 50) or 50),
            **filters,
        ))
    except ValueError:
        raise
    except Exception as exc:
        print(f"error: username search failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    shown = outcome.found
    if shown:
        print(_style(f"{len(outcome.found)} match(es) out of {len(outcome.hits)} checked.", "bold", "green"))
    else:
        print(f"No matches across {len(outcome.hits)} platforms.")
    detections = outcome.detections()
    if detections["matched_signals"]:
        print(_style("Detection signals:", "bold", "cyan") + " " + ", ".join(
            f"{username_mod.STATE_LABELS.get(signal, signal)} x{count}"
            for signal, count in detections["matched_signals"].items()))
    if detections["handles"]:
        print(_style("Identifiers:", "bold", "gold") + " " + ", ".join(detections["handles"]))
    if detections["strengths"]:
        print(_style("Lead strength:", "bold", "violet") + " " + ", ".join(
            f"{name} {count}"
            for name, count in detections["strengths"].items()))
    if detections["leads"]:
        print(f"Matched leads: {detections['verified']} of "
              f"{detections['leads']} profile(s).")
    counts = outcome.signal_counts()
    if any(counts.values()):
        print(_style("Signals:", "bold", "violet") + " " + ", ".join(f"{key}={value}"
                                      for key, value in counts.items()))
    _print_correlation(outcome)
    for note in (outcome.notes or []):
        print(f"note: {note}", file=sys.stderr)
    for failure in (outcome.failures or []):
        print(f"warning: {failure}", file=sys.stderr)
    try:
        paths = username_mod.write(outcome, args.out, args.format,
                                   include_all=False)
    except OSError as exc:
        print(f"error: could not write reports: {exc}", file=sys.stderr)
        return EXIT_ERROR
    _print_report_paths(paths)
    case_arg = getattr(args, "case", "")
    if case_arg:
        from . import case as case_mod
        json_path = paths.get("json")
        if json_path is None:
            try:
                extra = username_mod.write(outcome, args.out, ("json",),
                                           include_all=False)
                json_path = extra.get("json")
                if json_path:
                    print(f"json: {json_path}")
            except OSError as exc:
                print(f"error: could not write json for case: {exc}",
                      file=sys.stderr)
                return EXIT_ERROR
        if json_path:
            try:
                result = case_mod.add_report(
                    case_arg, json_path, label=f"username:{outcome.username}")
                print(f"case: imported into {case_mod.case_path(case_arg)} "
                      f"(+{result['added_records']} records, "
                      f"+{result['added_profiles']} profiles, "
                      f"+{result['added_entities']} entities)")
            except Exception as exc:
                print(f"error: could not import into case: {exc}",
                      file=sys.stderr)
                return EXIT_ERROR
    if outcome.hits and all(hit.error for hit in outcome.hits):
        print("Every checked platform failed; see the errors above.",
              file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


def _email_lane(args: argparse.Namespace, addresses: list[str], *,
                header: bool = False) -> int:
    """Validate and resolve one or more email addresses."""
    values = email_mod.split_email_inputs(addresses)
    if not values:
        print("error: no email address supplied", file=sys.stderr)
        return EXIT_USAGE
    if header:
        print(f"Email verification: {', '.join(values)}")
    try:
        reports = email_mod.verify_emails(
            values,
            check_dns=not bool(getattr(args, "no_dns", False)),
            check_gravatar=not bool(getattr(args, "no_gravatar", False)),
            check_probes=not bool(getattr(args, "no_probes", False)),
            check_hibp=bool(getattr(args, "hibp_key", "")),
            hibp_api_key=str(getattr(args, "hibp_key", "") or ""),
            timeout=float(getattr(args, "timeout", 15.0) or 15.0),
            batch_concurrency=min(4, max(1, len(values))),
        )
    except Exception as exc:
        print(f"error: email verification failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if getattr(args, "as_json", False):
        import json as _json
        print(_json.dumps({"emails": [report.to_dict() for report in reports]},
                          indent=2, ensure_ascii=False))
        return EXIT_OK
    for report in reports:
        state = "valid" if report.valid else "invalid"
        print(f"{report.address or report.input}: {state} ({report.kind})")
        if report.flags:
            print("  flags: " + ", ".join(report.flags))
        if report.typo_suggestion:
            print("  typo suggestion: " + report.typo_suggestion)
        if report.reasons:
            print("  reasons: " + " | ".join(report.reasons))
        if report.mail_provider:
            print("  mail provider: " + report.mail_provider
                  + (f" ({report.mail_provider_url})" if report.mail_provider_url else ""))
        if report.mx_records:
            print("  mx: " + ", ".join(report.mx_records[:5]))
        if report.gravatar_checked:
            print("  gravatar: " + ("found" if report.gravatar_found else "not found"))
        checks = report.registration_checks or []
        if checks:
            print(f"  registration probes: {len(checks)}")
            for check in checks:
                print(f"    {check.get('platform') or check.get('name')}: "
                      f"{check.get('status')} (exists={check.get('exists')})"
                      + (f" - {check.get('details')}" if check.get("details") else ""))
        if report.platform_links:
            print("  platform links: " + ", ".join(
                f"{link.get('platform')} ({link.get('url')})"
                for link in report.platform_links))
    formats = tuple(getattr(args, "format", ()) or ())
    if formats:
        out_dir = getattr(args, "out", "") or "Results"
        try:
            for report in reports:
                paths = email_mod.write_reports([report], out_dir, formats)
                for name, path in paths.items():
                    print(f"{name}: {path}")
        except Exception as exc:
            print(f"error: could not write email reports: {exc}", file=sys.stderr)
            return EXIT_ERROR
    return EXIT_OK


def cmd_email(args: argparse.Namespace) -> int:
    return _email_lane(args, list(getattr(args, "addresses", None) or []))


def cmd_search(args: argparse.Namespace) -> int:
    query = " ".join(args.query).strip()
    usr_flag = getattr(args, "username", None)
    want_username = usr_flag is not None
    raw_email_groups = getattr(args, "email", None) or []
    email_values = email_mod.split_email_inputs(
        [value for group in raw_email_groups
         for value in (group if isinstance(group, list) else [group])])
    want_email = bool(email_values)
    web_choice = getattr(args, "web", None)
    if web_choice is None:
        want_web = not (want_username or want_email)
    else:
        want_web = bool(web_choice)
    if not want_web and not want_username and not want_email:
        raise ValueError(
            "nothing to search: enable --web, --username/--usr or --email")
    if want_web and not query:
        raise ValueError("web search needs a query")
    if want_username and not usr_flag and not query:
        raise ValueError("--username needs a username or a query")
    usr_name = ""
    if want_username:
        usr_name = username_mod._valid_username(
            (str(usr_flag).strip() if usr_flag else query))
    if want_email and not want_web and not want_username:
        # Email-only lane: no query or Ominis web-search settings are needed.
        return _email_lane(args, email_values)
    settings = config.Settings(
        query=query or usr_name or (email_values[0] if email_values else ""),
        engines=args.engine,
        language=args.lang,
        country=args.country,
        since=config.parse_date(args.since),
        until=config.parse_date(args.until),
        max_results=args.max_results,
        proxies=_gather_proxies(args),
        use_env_proxy=args.use_env_proxy,
        serpbase_key=args.serpbase_key or config.env_secret(
            "SERPBASE_API_KEY", "OMINIS_SERPBASE_KEY"),
        serpbase_endpoint=config.serpbase_endpoint_from_env(),
        out_dir=Path(args.out),
        formats=args.format,
        scan_pages=args.scan_pages,
        scan_limit=args.scan_limit,
        timeout=args.timeout,
        verify_tls=not args.no_verify,
        styxnet=args.styxnet,
        styxnet_key=styxnet.load_key(args.styxnet_key),
        styxnet_endpoint=(_env("OMINIS_STYXNET_ENDPOINT")
                          or styxnet.DEFAULT_ENDPOINT),
        styxnet_engines=args.styxnet_engines,
        styxnet_scopes=args.styxnet_scopes,
    )
    if settings.proxies:
        _check_proxies(settings.proxies)
    if settings.formats:
        _check_out_dir(settings.out_dir)
    if settings.proxy_enabled:
        if settings.proxies:
            print(f"Using {len(settings.proxies)} proxy endpoint(s).")
        else:
            print("Using the system proxy environment.")
    codes: list[int] = []
    if want_web:
        if settings.styxnet:
            print(_style("Searching via StyxNet (WinterGate).", "bold", "gold"))
        if settings.scan_pages:
            print(_style(f"Inspecting up to {settings.scan_limit} result page(s).", "dim"))
        outcome = asyncio.run(search.run(
            settings, None if args.quiet else _print_record))
        try:
            paths = search.write(outcome, settings)
        except OSError as exc:
            print(f"error: could not write reports: {exc}", file=sys.stderr)
            return EXIT_ERROR
        _print_report_paths(paths)
        case_arg = getattr(args, "case", "")
        if case_arg:
            from . import case as case_mod
            json_path = paths.get("json")
            if json_path is None:
                settings.out_dir.mkdir(parents=True, exist_ok=True)
                json_path = report.write_json(outcome, report.results_path(settings.out_dir, settings.query, "json"))
                print(f"json: {json_path}")
            try:
                result = case_mod.add_report(case_arg, json_path, label=f"search:{settings.query}")
                print(f"case: imported into {case_mod.case_path(case_arg)} (+{result['added_records']} records, +{result['added_profiles']} profiles, +{result['added_entities']} entities)")
            except Exception as exc:
                print(f"error: could not import into case: {exc}", file=sys.stderr)
                return EXIT_ERROR
        for error in outcome.errors:
            print(f"warning: {error}", file=sys.stderr)
        print(_style(f"{len(outcome.records)} result(s), "
                     f"{len(outcome.profiles)} social profile(s), "
                     f"{sum(1 for record in outcome.records if record.matched)} "
                     f"page match(es).", "bold", "green"))
        detections = outcome.detections()
        if detections["matched_signals"]:
            print(_style("Detection signals:", "bold", "cyan") + " " + ", ".join(
                f"{report.SIGNAL_LABELS.get(signal, signal)} x{count}"
                for signal, count in detections["matched_signals"].items()))
        if detections["handles"]:
            print(_style("Identifiers:", "bold", "gold") + " " + ", ".join(detections["handles"]))
        if detections["strengths"]:
            print(_style("Lead strength:", "bold", "violet") + " " + ", ".join(
                f"{name} {count}"
                for name, count in detections["strengths"].items()))
        if detections["leads"]:
            print(f"Matched leads: {detections['verified']} of "
                  f"{detections['leads']} profile(s).")
        if outcome.records:
            print(f"Results resolving to a profile: {detections['resolved']} of "
                  f"{len(outcome.records)}.")
        if not outcome.records and not outcome.profiles:
            print("No results. Check the warnings above; if a proxy is set, "
                  "retry without --use-env-proxy or without a proxy pool.",
                  file=sys.stderr)
        codes.append(EXIT_OK if outcome.records or not outcome.errors else EXIT_ERROR)
    if want_username:
        # Reuse the username lane; StyxNet settings from this command apply.
        class _LaneArgs:
            pass
        lane = _LaneArgs()
        for attr in ("timeout", "no_verify", "use_env_proxy", "quiet", "out",
                     "format", "case", "styxnet", "styxnet_engines",
                     "styxnet_scopes", "max_pages", "max_results", "platform",
                     "category", "reliable_only"):
            setattr(lane, attr, getattr(args, attr, None))
        lane.styxnet_key = (settings.styxnet_key
                            if getattr(args, "styxnet", False) else "")
        codes.append(_username_lane(
            lane, usr_name, settings.proxies, header=want_web))
    if want_email:
        codes.append(_email_lane(args, email_values,
                                 header=want_web or want_username))
    return EXIT_OK if all(code == EXIT_OK for code in codes) else EXIT_ERROR


def cmd_username(args: argparse.Namespace) -> int:
    if args.format:
        _check_out_dir(args.out)
    settings_proxies = _gather_proxies(args)
    if settings_proxies:
        _check_proxies(settings_proxies)
    try:
        platforms = (username_mod.load_platforms(args.urls)
                     if args.urls else None)
    except OSError as exc:
        # A missing or unreadable --urls file used to raise FileNotFoundError
        # straight through main and print a traceback.
        raise ValueError(
            f"could not read platform list at {args.urls}: "
            f"{exc.strerror or exc}") from exc
    if platforms is not None and not platforms:
        raise ValueError(f"no platform URLs in {args.urls}")

    def progress(hit: username_mod.Hit) -> None:
        _print_hit(hit, show_all=args.all)

    filters = {
        "categories": getattr(args, "category", None),
        "platform_filter": getattr(args, "platform", None),
        "reliable_only": bool(getattr(args, "reliable_only", False)),
    }
    if platforms is not None and any(filters.values()):
        raise ValueError("--urls cannot be combined with --platform/"
                         "--category/--reliable-only")
    use_styxnet = bool(getattr(args, "styxnet", False))
    styxnet_key = getattr(args, "styxnet_key", "") or (
        username_mod.config_styxnet_key() if use_styxnet else "")
    if use_styxnet:
        if not styxnet_key:
            raise ValueError(styxnet.ACCESS_NOTE)
        if not styxnet.is_valid_key_format(styxnet_key):
            raise ValueError(
                "that does not look like a StyxNet access key (expected "
                "sgn_...) or a WIC Account API key (64 hex characters); "
                + styxnet.ACCESS_NOTE)
        if not args.quiet:
            print(_style("Searching via StyxNet (WinterGate).", "bold", "gold"))
    outcome = asyncio.run(username_mod.run(
        args.username, platforms, concurrency=args.concurrency,
        timeout=args.timeout, proxies=settings_proxies,
        verify_tls=not args.no_verify,
        use_env_proxy=args.use_env_proxy,
        use_styxnet=use_styxnet,
        styxnet_key=styxnet_key,
        styxnet_endpoint=(_env("OMINIS_STYXNET_ENDPOINT")
                          or styxnet.DEFAULT_ENDPOINT),
        styxnet_engines=int(getattr(args, "styxnet_engines", 35) or 35),
        styxnet_scopes=tuple(getattr(args, "styxnet_scopes", None)
                             or styxnet.DEFAULT_SCOPES),
        max_pages=int(getattr(args, "max_pages", 10) or 10),
        max_results=int(getattr(args, "max_results", 50) or 50),
        progress=None if args.quiet else progress, **filters))
    shown = outcome.hits if args.all else outcome.found
    if shown:
        print(_style(f"{len(outcome.found)} match(es) out of {len(outcome.hits)} checked.", "bold", "green"))
    else:
        print(f"No matches across {len(outcome.hits)} platforms.")
    detections = outcome.detections()
    if detections["matched_signals"]:
        print(_style("Detection signals:", "bold", "cyan") + " " + ", ".join(
            f"{username_mod.STATE_LABELS.get(signal, signal)} x{count}"
            for signal, count in detections["matched_signals"].items()))
    if detections["handles"]:
        print(_style("Identifiers:", "bold", "gold") + " " + ", ".join(detections["handles"]))
    if detections["strengths"]:
        print(_style("Lead strength:", "bold", "violet") + " " + ", ".join(
            f"{name} {count}"
            for name, count in detections["strengths"].items()))
    if detections["leads"]:
        print(f"Matched leads: {detections['verified']} of "
              f"{detections['leads']} profile(s).")
    counts = outcome.signal_counts()
    if any(counts.values()):
        print(_style("Signals:", "bold", "violet") + " " + ", ".join(f"{key}={value}"
                                      for key, value in counts.items()))
    _print_correlation(outcome)
    for note in (getattr(outcome, "notes", None) or []):
        print(f"note: {note}", file=sys.stderr)
    for failure in (getattr(outcome, "failures", None) or []):
        print(f"warning: {failure}", file=sys.stderr)
    try:
        paths = username_mod.write(outcome, args.out, args.format,
                                   include_all=args.all)
    except OSError as exc:
        print(f"error: could not write reports: {exc}", file=sys.stderr)
        return EXIT_ERROR
    _print_report_paths(paths)
    case_arg = getattr(args, "case", "")
    if case_arg:
        from . import case as case_mod
        json_path = paths.get("json")
        if json_path is None:
            try:
                extra = username_mod.write(outcome, args.out, ("json",),
                                           include_all=args.all)
                json_path = extra.get("json")
                if json_path:
                    print(f"json: {json_path}")
            except OSError as exc:
                print(f"error: could not write json for case: {exc}",
                      file=sys.stderr)
                return EXIT_ERROR
        if json_path:
            try:
                result = case_mod.add_report(
                    case_arg, json_path, label=f"username:{outcome.username}")
                print(f"case: imported into {case_mod.case_path(case_arg)} "
                      f"(+{result['added_records']} records, "
                      f"+{result['added_profiles']} profiles, "
                      f"+{result['added_entities']} entities)")
            except Exception as exc:
                print(f"error: could not import into case: {exc}",
                      file=sys.stderr)
                return EXIT_ERROR
    # A dead proxy used to look successful because the command always
    # returned zero. If no platform produced a response, say so with a
    # failing exit code so scripts can notice.
    if outcome.hits and all(hit.error for hit in outcome.hits):
        print("Every checked platform failed; see the errors above.",
              file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


def _print_hit(hit: username_mod.Hit, *, show_all: bool = False) -> None:
    if hit.found:
        label = f" ({hit.platform})" if hit.platform else ""
        detail = []
        if hit.handle:
            detail.append(hit.handle)
        if hit.confidence:
            detail.append(f"confidence {hit.confidence}")
        if hit.match:
            detail.append(username_mod.STATE_LABELS.get(hit.match, hit.match))
        suffix = f" - {', '.join(detail)}" if detail else ""
        print(f"{_style('[found]', 'bold', 'green')} "
              f"{_style(hit.url, 'bold', 'blue')}"
              f"{_style(label, 'gold')}"
              f"{_style(suffix, 'dim')}")
    elif hit.error:
        # Quiet slate for errors, matching the desktop Results table.
        print(f"{_style('[error]', 'slate')} {_style(hit.url, 'grey')}"
              f"{_style(f': {hit.error}', 'dim')}")
    elif show_all:
        status = hit.status or "no response"
        print(f"{_style('[checked]', 'dim')} {_style(hit.url, 'grey')}"
              f"{_style(f' - HTTP {status}', 'dim')}")


def cmd_proxy(args: argparse.Namespace) -> int:
    from . import proxy_handler

    if args.proxy_action != "harvest":
        return EXIT_USAGE
    target = Path(args.out)
    if target.exists() and target.is_dir():
        raise ValueError(f"output path is not a file: {target}")
    try:
        valid = asyncio.run(proxy_handler.scrape_proxies(
            output=args.out, validate=not args.no_validate, limit=args.limit))
    except OSError as exc:
        print(f"error: could not save proxies: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(f"{len(valid)} endpoint(s) saved to {args.out}")
    return EXIT_OK if valid else EXIT_ERROR


def cmd_doctor(args: argparse.Namespace) -> int:
    ok = True
    checks = []
    def add(name, passed, detail):
        nonlocal ok
        checks.append({"name": name, "ok": bool(passed), "detail": str(detail)})
        if not passed:
            ok = False

    pyver = sys.version.split()[0]
    add("version", True, __version__)
    add("python", True, pyver)
    try:
        catalog = username_mod.load_catalog()
        add("platform_catalog", bool(catalog),
            f"{len(catalog)} sources across "
            f"{len(username_mod.catalog_categories())} categories")
    except Exception as exc:
        add("platform_catalog", False, str(exc))
    for module in ("httpx", "bs4", "colorama", "validators"):
        try:
            __import__(module)
            add(f"import:{module}", True, "ok")
        except Exception as exc:
            add(f"import:{module}", False, str(exc))
    import ssl

    paths = ssl.get_default_verify_paths()
    ca = paths.cafile or paths.capath or "system store"
    add("tls_ca", True, ca)
    key, source = styxnet.key_source()
    if key:
        valid_key = styxnet.is_valid_key_format(key)
        if valid_key:
            note = " (" + styxnet.key_kind(key) + ")"
        else:
            note = (" (warning: expected a sgn_... StyxNet key or a "
                    "64-character WIC Account key)")
        add("styxnet_key", valid_key, f"found via {source}{note}")
    else:
        add("styxnet_key", True, "not set (only needed for --styxnet)")
    add("styxnet_endpoint", True,
        _env("OMINIS_STYXNET_ENDPOINT") or styxnet.DEFAULT_ENDPOINT)
    try:
        quota = styxnet.usage_status()
        detail = (f"{quota['hour_used']}/{quota['hour_limit']} hourly, "
                  f"{quota['day_used']}/{quota['day_limit']} daily")
        if quota["cooldown_seconds"]:
            detail += f", cooldown {quota['cooldown_seconds']}s"
        if quota["lease_seconds"]:
            detail += f", lease {quota['lease_seconds']}s"
        add("styxnet_quota", True, detail)
    except Exception as exc:
        add("styxnet_quota", False, f"{type(exc).__name__}: {exc}")
    try:
        import httpx

        # Check the direct route. Environment proxies are opt-in everywhere
        # else, and a stale variable must not make a healthy install look bad.
        with httpx.Client(timeout=8.0, follow_redirects=True,
                          trust_env=False) as client:
            response = client.get("https://example.com/")
        add("https_direct", response.status_code < 500, f"HTTP {response.status_code}")
    except Exception as exc:
        add("https_direct", False, f"{type(exc).__name__}: {exc}")

    if getattr(args, "as_json", False):
        import json as _json
        print(_json.dumps({"ok": ok, "checks": checks}, indent=2))
    else:
        for c in checks:
            label = c["name"]
            if label == "version":
                print(f"Version: {c['detail']}")
            elif label == "python":
                print(f"Python: {c['detail']}")
            elif label == "platform_catalog":
                print(f"Platform catalog: {c['detail']}" if c['ok']
                      else f"Platform catalog: FAILED ({c['detail']})")
            elif label.startswith("import:"):
                mod = label.split(":",1)[1]
                print(f"import {mod}: {'ok' if c['ok'] else 'FAILED (' + c['detail'] + ')'}")
            elif label == "tls_ca":
                print(f"TLS CA bundle: {c['detail']}")
            elif label == "styxnet_key":
                print(f"StyxNet key: {c['detail']}")
            elif label == "styxnet_endpoint":
                print(f"StyxNet endpoint: {c['detail']}")
            elif label == "styxnet_quota":
                print(f"StyxNet local quota: {c['detail']}")
            elif label == "https_direct":
                print(f"HTTPS check (direct): {c['detail']}" if c['ok'] else f"HTTPS check: FAILED ({c['detail']})")
            else:
                print(f"{label}: {c['detail']}")
    return EXIT_OK if ok else EXIT_ERROR


def cmd_update(args: argparse.Namespace) -> int:
    """Check the release feeds and upgrade this environment with pip."""
    from . import updater

    timeout = float(getattr(args, "timeout", 15.0) or 15.0)
    use_env_proxy = bool(getattr(args, "use_env_proxy", False))
    try:
        info = updater.check_cli_update(
            __version__, timeout=timeout, use_env_proxy=use_env_proxy)
    except updater.UpdateError as exc:
        print(f"error: could not check for updates: {exc}", file=sys.stderr)
        return EXIT_ERROR
    if not info.available:
        print(f"Ominis-OSINT {__version__} is up to date "
              f"(latest: {info.latest}).")
        return EXIT_OK
    print(f"Update available: Ominis-OSINT {info.current} -> {info.latest} "
          f"({info.source or 'release'}).")
    if getattr(sys, "frozen", False):
        print("error: this is a frozen/standalone build and cannot update "
              "itself. Download the latest release from "
              f"https://github.com/AnonCatalyst/Ominis-OSINT/releases",
              file=sys.stderr)
        return EXIT_ERROR
    try:
        return updater.run_pip_upgrade(info)
    except Exception as exc:  # pragma: no cover - defensive boundary
        print(f"error: update failed: {exc}", file=sys.stderr)
        return EXIT_ERROR


def cmd_case(args: argparse.Namespace) -> int:
    from . import case as case_mod

    action = args.case_action
    if action == "bundle":
        from .case_bundle import create_bundle
        try:
            output = create_bundle(args.case, args.out)
        except (OSError, ValueError) as exc:
            print(f"error: could not create bundle: {exc}", file=sys.stderr)
            return EXIT_ERROR
        print(f"bundle: {output}")
        return EXIT_OK
    if action == "verify":
        from .case_bundle import verify_bundle
        result = verify_bundle(args.bundle)
        for problem in result["problems"]:
            print(problem)
        if result["ok"]:
            print("bundle verified")
        return EXIT_OK if result["ok"] else EXIT_ERROR
    if action == "init":
        data = case_mod.init_case(args.path, name=args.name)
        print(f"case: {case_mod.case_path(args.path)}")
        print(f"name: {data['name']}")
        return EXIT_OK
    if action == "add":
        result = case_mod.add_report(args.case, args.report, label=args.label)
        print(f"case: {case_mod.case_path(args.case)}")
        print(f"imported: {result['source']['path']}")
        print(f"+{result['added_records']} records, +{result['added_profiles']} profiles, "
              f"+{result['added_entities']} entities, "
              f"+{result.get('added_clusters', 0)} clusters, "
              f"+{result.get('added_pivots', 0)} pivots")
        return EXIT_OK
    if action == "note":
        case_mod.add_note(args.case, args.text)
        print(f"note added: {case_mod.case_path(args.case)}")
        return EXIT_OK
    if action == "show":
        data = case_mod.load_case(args.case)
        summ = case_mod.summary(data)
        if getattr(args, "as_json", False):
            import json as _json
            print(_json.dumps(summ, indent=2, ensure_ascii=False))
        else:
            print(f"Case: {summ['name']}")
            print(f"Path: {case_mod.case_path(args.case)}")
            print(f"Sources: {summ['sources']}  Notes: {summ['notes']}  Timeline: {summ['timeline']}")
            print(f"Records: {summ['records']}  Profiles: {summ['profiles']}  Entities: {summ['entities']}")
            print(f"Clusters: {summ.get('clusters', 0)}  Pivots: {summ.get('pivots', 0)}")
            if summ['entity_types']:
                print("Entity types: " + ", ".join(f"{k}={v}" for k,v in summ['entity_types'].items()))
        return EXIT_OK
    if action == "report":
        data = case_mod.load_case(args.case)
        merged = case_mod.build_report(data)
        out_dir = Path(args.out) if args.out else case_mod.case_path(args.case).parent / "exports"
        formats = args.format or ("json", "md", "html")
        try:
            paths = report.write_all(merged, out_dir, formats)
        except OSError as exc:
            print(f"error: could not write case report: {exc}", file=sys.stderr)
            return EXIT_ERROR
        _print_report_paths(paths)
        summ = case_mod.summary(data)
        print(f"case: {summ['name']} ({summ['records']} records, {summ['profiles']} profiles, {summ['entities']} entities)")
        return EXIT_OK
    if action == "pivots":
        data = case_mod.load_case(args.case)
        pivots = case_mod.suggest_pivots(data, limit=max(1, int(args.limit)))
        if getattr(args, "as_json", False):
            import json as _json
            print(_json.dumps({"case": data.get("name"), "pivots": pivots}, indent=2, ensure_ascii=False))
        else:
            if not pivots:
                print("No pivots suggested (case has no entities yet).")
            for p in pivots:
                print(f"[{p['kind']}] {p['value']}  ({p['reason']})")
        return EXIT_OK
    if action == "export":
        import json as _json
        data = case_mod.load_case(args.case)
        payload = case_mod.case_report_payload(data)
        out = Path(args.out) if args.out else case_mod.case_path(args.case).parent / "exports" / (report.slug(str(data.get("name") or "case")) + ".case.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"json: {out}")
        return EXIT_OK
    if action == "open":
        data = case_mod.open_case(args.case)
        summ = case_mod.summary(data)
        if getattr(args, "as_json", False):
            import json as _json
            print(_json.dumps(summ, indent=2, ensure_ascii=False))
        else:
            print(f"Case: {summ['name']}")
            print(f"Path: {case_mod.case_path(args.case)}")
            print(f"Sources: {summ['sources']}  Notes: {summ['notes']}  Timeline: {summ['timeline']}")
            print(f"Records: {summ['records']}  Profiles: {summ['profiles']}  Entities: {summ['entities']}")
            print(f"Clusters: {summ.get('clusters', 0)}  Pivots: {summ.get('pivots', 0)}")
            if summ['entity_types']:
                print("Entity types: " + ", ".join(f"{k}={v}" for k,v in summ['entity_types'].items()))
            print("Next: case add/report/pivots/note")
        return EXIT_OK
    if action == "list":
        items = case_mod.list_cases(args.root)
        if getattr(args, "as_json", False):
            import json as _json
            print(_json.dumps({"root": str(args.root), "cases": items}, indent=2, ensure_ascii=False))
        else:
            if not items:
                print(f"No cases found under {args.root}")
            for item in items:
                print(f"- {item.get('name')}  records={item.get('records',0)} profiles={item.get('profiles',0)} entities={item.get('entities',0)} clusters={item.get('clusters',0)} pivots={item.get('pivots',0)}  {item.get('path')}")
        return EXIT_OK
    if action == "graph":
        import json as _json
        data = case_mod.load_case(args.case)
        graph = case_mod.build_graph(data, max_records=max(0, int(args.max_records)))
        fmt = str(args.format or "html").lower()
        default_name = report.slug(str(data.get("name") or "case")) + "-graph"
        out = Path(args.out) if args.out else case_mod.case_path(args.case).parent / "exports" / f"{default_name}.{fmt}"
        out.parent.mkdir(parents=True, exist_ok=True)
        if fmt == "json":
            out.write_text(_json.dumps(graph, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        else:
            from .case_graph_html import render_graph_html
            out.write_text(render_graph_html(graph, case_name=str(data.get("name") or "")),
                           encoding="utf-8")
        print(f"{fmt}: {out}")
        print(f"graph: {graph['stats']['nodes']} nodes, {graph['stats']['edges']} edges")
        return EXIT_OK
    if action == "timeline":
        import json as _json
        data = case_mod.load_case(args.case)
        events = list(data.get("timeline") or [])
        limit = max(1, int(args.limit))
        if getattr(args, "as_json", False):
            print(_json.dumps({"case": data.get("name"), "timeline": events[-limit:]},
                              indent=2, ensure_ascii=False))
        else:
            if not events:
                print("No timeline events yet.")
            for ev in events[-limit:]:
                print(f"{ev.get('time','')}  {ev.get('event','')}  {ev.get('detail','')}")
        return EXIT_OK
    print(f"error: unknown case action: {action}", file=sys.stderr)
    return EXIT_USAGE


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "update", False) or args.command == "update":
        logging.basicConfig(level=logging.WARNING,
                            format="%(levelname)s: %(message)s")
        return cmd_update(args)
    if args.command == "help":
        target = _help_parser_for(parser, list(getattr(args, "topic", None) or []))
        if target is None:
            print("error: unknown help topic: "
                  + " ".join(getattr(args, "topic", None) or []),
                  file=sys.stderr)
            return EXIT_USAGE
        target.print_help()
        return EXIT_OK
    if not args.command:
        if sys.stdin.isatty() and sys.stdout.isatty():
            from . import wizard

            return wizard.run()
        parser.print_help()
        return EXIT_USAGE
    # Errors and warnings go to stderr; per-request HTTP chatter does not.
    logging.basicConfig(level=logging.WARNING,
                        format="%(levelname)s: %(message)s")
    handlers = {
        "search": cmd_search,
        "username": cmd_username,
        "usr": cmd_username,
        "verify": cmd_username,
        "email": cmd_email,
        "eml": cmd_email,
        "proxy": cmd_proxy,
        "doctor": cmd_doctor,
        "update": cmd_update,
        "case": cmd_case,
    }
    try:
        return handlers[args.command](args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
