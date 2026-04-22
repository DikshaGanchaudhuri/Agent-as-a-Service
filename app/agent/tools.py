"""
Agent tool library — all tools the specialist agents can call.

Tools are grouped by agent type:
  RESEARCH_TOOLS  →  web_search, fetch_url_content, get_current_datetime
  CODER_TOOLS     →  calculate, python_executor
  SQL_TOOLS       →  sql_query, list_db_tables
  SHARED_TOOLS    →  available to all agents
"""
from __future__ import annotations

import ast
import io
import json
import operator as op
import re
import sys
import textwrap
from contextlib import redirect_stdout, redirect_stderr
from datetime import datetime

import httpx
import sqlalchemy as sa
from duckduckgo_search import DDGS
from langchain_core.tools import tool
from sqlalchemy import text as sql_text

from app.core.config import settings
from app.core.logger import logger

@tool
def web_search(query: str) -> str:
    """
    Search the web for up-to-date information using DuckDuckGo.
    Returns top 5 results with title, snippet, and source URL.
    Use for current events, facts, news, or any external knowledge.
    """
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=5))
        if not results:
            return "No results found."
        lines = []
        for i, r in enumerate(results, 1):
            lines.append(
                f"{i}. **{r['title']}**\n   {r['body']}\n   Source: {r['href']}"
            )
        return "\n\n".join(lines)
    except Exception as exc:
        logger.error("tool.web_search.failed", error=str(exc))
        return f"Search failed: {exc}"

@tool
def fetch_url_content(url: str) -> str:
    """
    Fetch and return the text content of a URL (up to 3000 chars).
    Use this to read the full content of a page found via web_search.
    """
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            r = client.get(url, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
        text = re.sub(
            r"<(script|style)[^>]*>.*?</(script|style)>", "", r.text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        text = re.sub(r"<[^>]+>", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text[:3000] + ("\n[truncated]" if len(text) > 3000 else "")
    except Exception as exc:
        return f"Failed to fetch URL: {exc}"


@tool
def get_current_datetime() -> str:
    """Return the current UTC date and time in ISO-8601 format."""
    return datetime.utcnow().isoformat() + "Z"

_ALLOWED_OPS = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul,
    ast.Div: op.truediv, ast.Pow: op.pow, ast.Mod: op.mod,
    ast.UAdd: op.pos, ast.USub: op.neg,
}

def _safe_eval(node: ast.expr) -> float:
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.BinOp):
        return _ALLOWED_OPS[type(node.op)](
            _safe_eval(node.left), _safe_eval(node.right)
        )
    if isinstance(node, ast.UnaryOp):
        return _ALLOWED_OPS[type(node.op)](_safe_eval(node.operand))
    raise ValueError(f"Unsupported operation: {type(node).__name__}")

@tool
def calculate(expression: str) -> str:
    """
    Safely evaluate a math expression. Supports +, -, *, /, **, %.
    Examples: "2 + 2", "(100 * 0.18)", "2 ** 10"
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        result = _safe_eval(tree.body)
        return f"{expression} = {result}"
    except Exception as exc:
        return f"Calculation error: {exc}"

_BLOCKED_IMPORTS = {
    "os", "sys", "subprocess", "shutil", "socket", "requests",
    "pathlib", "glob", "pickle", "importlib", "__builtins__",
}

def _is_safe_code(code: str) -> tuple[bool, str]:
    """
    Walk the AST of *code* and reject any import of blocked modules.
    Returns (is_safe, reason).
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"Syntax error: {exc}"

    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            module = ""
            if isinstance(node, ast.Import):
                module = node.names[0].name.split(".")[0]
            elif isinstance(node, ast.ImportFrom) and node.module:
                module = node.module.split(".")[0]
            if module in _BLOCKED_IMPORTS:
                return False, f"Import of '{module}' is not allowed."
    return True, ""

@tool
def python_executor(code: str) -> str:
    """
    Execute a small Python snippet in a sandboxed environment.
    The sandbox blocks dangerous imports (os, sys, subprocess, socket, etc.).
    Allowed: math, json, re, datetime, collections, itertools, string, random.
    Returns: stdout output and/or the last expression's value.
    Use for data processing, text manipulation, or calculations too complex
    for the calculate tool.

    Example:
        import math
        result = [math.factorial(n) for n in range(1, 8)]
        print(result)
    """
    safe, reason = _is_safe_code(code)
    if not safe:
        return f"Code blocked for safety: {reason}"

    import math, json as _json, re as _re, random, collections, itertools, string
    sandbox_globals = {
        "__builtins__": {
            "print": print, "len": len, "range": range, "enumerate": enumerate,
            "zip": zip, "map": map, "filter": filter, "sorted": sorted,
            "list": list, "dict": dict, "set": set, "tuple": tuple,
            "int": int, "float": float, "str": str, "bool": bool,
            "abs": abs, "round": round, "min": min, "max": max, "sum": sum,
            "isinstance": isinstance, "type": type,
        },
        "math": math, "json": _json, "re": _re, "random": random,
        "collections": collections, "itertools": itertools, "string": string,
    }

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()
    try:
        with redirect_stdout(stdout_buf), redirect_stderr(stderr_buf):
            exec(textwrap.dedent(code), sandbox_globals)   # noqa: S102
    except Exception as exc:
        return f"Runtime error: {exc}\nstderr: {stderr_buf.getvalue()}"

    output = stdout_buf.getvalue()
    return output if output.strip() else "Code ran successfully (no output)."

def _get_engine():
    """Return a SQLAlchemy engine for the configured SQLite database."""
    return sa.create_engine(f"sqlite:///{settings.sqlite_db_path}", echo=False)


@tool
def list_db_tables() -> str:
    """
    List all tables in the connected database along with their column names
    and types. Always call this before sql_query to understand the schema.
    """
    try:
        engine = _get_engine()
        inspector = sa.inspect(engine)
        table_names = inspector.get_table_names()

        if not table_names:
            return "The database has no tables yet."

        output = []
        for table in table_names:
            cols = inspector.get_columns(table)
            col_info = ", ".join(f"{c['name']} ({c['type']})" for c in cols)
            output.append(f" **{table}**: {col_info}")
        return "\n".join(output)

    except Exception as exc:
        return f"Failed to inspect database: {exc}"


@tool
def sql_query(query: str) -> str:
    """
    Execute a READ-ONLY SQL SELECT query against the connected database
    and return up to 50 rows as formatted text.

    Rules:
    - Only SELECT statements are allowed (no INSERT, UPDATE, DELETE, DROP).
    - Always call list_db_tables first to know the schema.
    - Keep queries simple and well-formed.

    Example:
        SELECT name, age FROM users WHERE age > 25 ORDER BY age DESC LIMIT 10
    """
    # Reject anything that isn't a SELECT
    stripped = query.strip().upper()
    if not stripped.startswith("SELECT"):
        return "Only SELECT queries are permitted for safety."

    dangerous = ["DROP", "DELETE", "INSERT", "UPDATE", "CREATE", "ALTER", "EXEC"]
    for kw in dangerous:
        if kw in stripped:
            return f"Keyword '{kw}' is not allowed in queries."

    try:
        engine = _get_engine()
        with engine.connect() as conn:
            result = conn.execute(sql_text(query))
            rows = result.fetchmany(50)
            columns = list(result.keys())

        if not rows:
            return "Query returned no rows."

        header = " | ".join(columns)
        sep    = "-" * len(header)
        lines  = [header, sep]
        for row in rows:
            lines.append(" | ".join(str(v) for v in row))

        footer = f"\n({len(rows)} row(s) returned)"
        return "\n".join(lines) + footer

    except Exception as exc:
        return f"Query failed: {exc}"

@tool
def call_http_api(
    url: str,
    method: str = "GET",
    headers: str = "{}",
    body: str = "{}",
) -> str:
    """
    Make an HTTP request to any REST API and return the response.
    Use this to integrate with external APIs during workflow tasks.

    Parameters:
        url     : Full URL including query parameters.
        method  : HTTP method — GET, POST, PUT, DELETE (default: GET).
        headers : JSON string of request headers, e.g. '{"X-API-Key": "abc"}'.
        body    : JSON string of the request body (for POST/PUT).

    Returns the response status code and body (up to 2000 chars).

    Example:
        url="https://api.open-meteo.com/v1/forecast?latitude=52&longitude=13&current_weather=true"
        method="GET"
    """
    try:
        parsed_headers = json.loads(headers) if headers.strip() != "{}" else {}
        parsed_body    = json.loads(body)    if body.strip()    != "{}" else None
        method = method.upper()

        if method not in {"GET", "POST", "PUT", "DELETE", "PATCH"}:
            return f"Unsupported HTTP method: {method}"

        with httpx.Client(timeout=15, follow_redirects=True) as client:
            response = client.request(
                method=method,
                url=url,
                headers=parsed_headers,
                json=parsed_body,
            )

        body_text = response.text
        if len(body_text) > 2000:
            body_text = body_text[:2000] + "\n[response truncated]"

        return (
            f"Status: {response.status_code}\n"
            f"Headers: {dict(response.headers)}\n\n"
            f"Body:\n{body_text}"
        )

    except json.JSONDecodeError as exc:
        return f"Invalid JSON in headers or body: {exc}"
    except Exception as exc:
        return f"HTTP request failed: {exc}"

@tool
def read_file(file_path: str) -> str:
    """
    Read and return the contents of a text file (TXT, CSV, JSON, Markdown).
    The file must be in the ./uploads/ directory (security restriction).
    Returns up to 4000 characters of the file content.

    For CSV files, returns a formatted preview of the first 20 rows.
    For JSON files, returns pretty-printed JSON.
    """
    import pathlib
    import csv as csv_module

    base_dir = pathlib.Path("./uploads").resolve()
    file = (base_dir / file_path).resolve()

    if not str(file).startswith(str(base_dir)):
        return "Access denied: file must be in the ./uploads/ directory."

    if not file.exists():
        return f"File not found: {file_path}"

    suffix = file.suffix.lower()

    try:
        if suffix == ".csv":
            import pandas as pd
            df = pd.read_csv(file)
            return (
                f"CSV file: {file.name}\n"
                f"Shape: {df.shape[0]} rows × {df.shape[1]} columns\n"
                f"Columns: {list(df.columns)}\n\n"
                f"First 20 rows:\n{df.head(20).to_string(index=False)}"
            )

        elif suffix == ".json":
            raw = file.read_text(encoding="utf-8")
            parsed = json.loads(raw)
            pretty = json.dumps(parsed, indent=2)
            return pretty[:4000] + ("\n[truncated]" if len(pretty) > 4000 else "")

        else:
            text = file.read_text(encoding="utf-8")
            return text[:4000] + ("\n[truncated]" if len(text) > 4000 else "")

    except Exception as exc:
        return f"Failed to read file: {exc}"

RESEARCH_TOOLS = [web_search, fetch_url_content, get_current_datetime]

CODER_TOOLS    = [python_executor, calculate, get_current_datetime]

SQL_TOOLS      = [sql_query, list_db_tables, calculate]

ALL_TOOLS      = [
    web_search, fetch_url_content, get_current_datetime,
    calculate, python_executor,
    sql_query, list_db_tables,
    call_http_api,
    read_file,
]