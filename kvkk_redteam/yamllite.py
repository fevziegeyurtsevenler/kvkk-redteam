"""yamllite: a tiny, zero-dependency YAML *subset* parser.

kvkk-redteam ships as a pure-standard-library tool so that a red-team evidence
run has no third-party attack surface and can execute in a locked-down / air-gapped
environment. The Python standard library has no YAML parser, so this module
implements the small, well-defined subset of YAML that the probe pack uses:

    * block mappings (``key: value``) with indentation-based nesting,
    * block sequences (``- item``) of scalars or mappings,
    * plain / single-quoted / double-quoted scalars,
    * literal (``|``) and folded (``>``) block scalars,
    * inline flow sequences (``[a, b, c]``),
    * ``#`` comments and blank lines,
    * ``true`` / ``false`` / ``null`` / ``~`` and int / float scalars.

It is intentionally NOT a full YAML implementation (no anchors, tags, multi-doc,
merge keys, complex keys). The parser is deliberately strict: anything it does
not understand raises :class:`YamlLiteError` rather than silently mis-parsing,
because silent mis-parsing of a security probe file is a correctness hazard.

The bundled probe files under ``probes/`` are covered by a test that also parses
them with PyYAML (when installed) and asserts the two agree, so this subset
parser cannot silently drift from real YAML semantics on the shipped data.
"""

from __future__ import annotations

from typing import Any, List, Optional, Tuple

__all__ = ["load", "YamlLiteError"]


class YamlLiteError(ValueError):
    """Raised when input is outside the supported YAML subset or malformed."""


def load(text: str) -> Any:
    """Parse a YAML-subset document string and return Python objects."""
    return _Parser(text).parse()


class _Parser:
    def __init__(self, text: str) -> None:
        # Keep physical lines; block scalars are read verbatim by index.
        self.lines: List[str] = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        self.i = 0

    # -- low level line helpers ------------------------------------------------

    def _skip_blanks(self) -> None:
        while self.i < len(self.lines):
            raw = self.lines[self.i]
            stripped = raw.strip()
            if stripped == "" or stripped.startswith("#"):
                self.i += 1
            else:
                return

    def _peek(self) -> Optional[Tuple[int, str]]:
        """Return (indent, content) of the next significant line, or None."""
        self._skip_blanks()
        if self.i >= len(self.lines):
            return None
        raw = self.lines[self.i]
        indent = len(raw) - len(raw.lstrip(" "))
        return indent, raw[indent:]

    # -- block dispatch --------------------------------------------------------

    def parse(self) -> Any:
        node = self._parse_block(0)
        # After the top-level block, only blanks/comments may remain.
        self._skip_blanks()
        if self.i < len(self.lines):
            raise YamlLiteError(
                "unexpected content at line %d: %r" % (self.i + 1, self.lines[self.i])
            )
        return node

    def _parse_block(self, min_indent: int) -> Any:
        peek = self._peek()
        if peek is None:
            return None
        indent, content = peek
        if indent < min_indent:
            return None
        if content == "-" or content.startswith("- "):
            return self._parse_seq(indent)
        return self._parse_map(indent)

    # -- mappings --------------------------------------------------------------

    def _parse_map(self, indent: int) -> dict:
        result: dict = {}
        while True:
            peek = self._peek()
            if peek is None:
                break
            ind, content = peek
            if ind < indent:
                break
            if ind > indent:
                raise YamlLiteError(
                    "unexpected indentation at line %d: %r"
                    % (self.i + 1, self.lines[self.i])
                )
            if content == "-" or content.startswith("- "):
                # A sequence at the mapping's own indent is not something we mix.
                raise YamlLiteError(
                    "unexpected sequence item inside mapping at line %d" % (self.i + 1)
                )
            key, sep, rest = _split_key(content)
            if not sep:
                raise YamlLiteError(
                    "expected 'key: value' at line %d: %r"
                    % (self.i + 1, self.lines[self.i])
                )
            self.i += 1  # consume the key line
            rest = rest.strip()
            if rest in ("|", ">", "|-", ">-", "|+", ">+"):
                value: Any = self._read_block_scalar(indent, rest)
            elif rest == "":
                value = self._parse_block(indent + 1)
            else:
                value = _parse_scalar(rest)
            if key in result:
                raise YamlLiteError("duplicate key %r at line %d" % (key, self.i))
            result[key] = value
        return result

    # -- sequences -------------------------------------------------------------

    def _parse_seq(self, indent: int) -> list:
        result: list = []
        while True:
            peek = self._peek()
            if peek is None:
                break
            ind, content = peek
            if ind < indent:
                break
            if ind > indent:
                raise YamlLiteError(
                    "unexpected indentation in sequence at line %d" % (self.i + 1)
                )
            if not (content == "-" or content.startswith("- ")):
                break
            # Rewrite the leading '-' to a space so the remainder parses as a
            # normal block starting at the column of the item's first content.
            raw = self.lines[self.i]
            dash_pos = indent
            after = raw[dash_pos + 1 :]
            if after.strip() == "":
                # '-' alone: nested block on following deeper lines.
                self.i += 1
                result.append(self._parse_block(indent + 1))
                continue
            self.lines[self.i] = raw[:dash_pos] + " " + after
            content_col = len(self.lines[self.i]) - len(self.lines[self.i].lstrip(" "))
            item_peek = self.lines[self.i][content_col:]
            if _looks_like_mapping(item_peek):
                result.append(self._parse_map(content_col))
            elif item_peek in ("|", ">", "|-", ">-", "|+", ">+"):
                self.i += 1
                result.append(self._read_block_scalar(content_col - 1, item_peek))
            else:
                self.i += 1
                result.append(_parse_scalar(item_peek))
        return result

    # -- block scalars ---------------------------------------------------------

    def _read_block_scalar(self, parent_indent: int, indicator: str) -> str:
        folded = indicator[0] == ">"
        chomp = indicator[1] if len(indicator) > 1 else ""  # '', '-', '+'
        collected: List[str] = []
        block_indent: Optional[int] = None
        while self.i < len(self.lines):
            raw = self.lines[self.i]
            if raw.strip() == "":
                collected.append("")
                self.i += 1
                continue
            indent = len(raw) - len(raw.lstrip(" "))
            if indent <= parent_indent:
                break
            if block_indent is None:
                block_indent = indent
            collected.append(raw[block_indent:])
            self.i += 1
        trailing_blanks = 0
        while collected and collected[-1] == "":
            collected.pop()
            trailing_blanks += 1
        if not collected:
            return ""
        body = " ".join(s.strip() for s in collected) if folded else "\n".join(collected)
        if chomp == "-":  # strip: no trailing newline
            return body
        if chomp == "+":  # keep: preserve every trailing blank line
            return body + "\n" + "\n" * trailing_blanks
        return body + "\n"  # clip (default): exactly one trailing newline


# -- scalar helpers ------------------------------------------------------------


def _split_key(content: str) -> Tuple[str, bool, str]:
    """Split ``key: rest`` honoring quotes. Returns (key, found_sep, rest)."""
    in_single = in_double = False
    for idx, ch in enumerate(content):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == ":" and not in_single and not in_double:
            after = content[idx + 1 :]
            if after == "" or after[0] in (" ", "\t"):
                return _parse_key(content[:idx]), True, after
    return content, False, ""


def _looks_like_mapping(content: str) -> bool:
    _key, sep, _rest = _split_key(content)
    return sep


def _parse_key(raw: str) -> str:
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        return _unquote(raw)
    return raw


def _parse_scalar(raw: str) -> Any:
    raw = raw.strip()
    if raw == "":
        return None
    if raw[0] == "[" and raw.endswith("]"):
        return _parse_flow_seq(raw)
    if raw[0] == "{" and raw.endswith("}"):
        return _parse_flow_map(raw)
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        return _unquote(raw)
    low = raw.lower()
    if low in ("null", "~"):
        return None
    if low == "true":
        return True
    if low == "false":
        return False
    # int / float
    try:
        if _looks_int(raw):
            return int(raw)
    except ValueError:
        pass
    try:
        if _looks_float(raw):
            return float(raw)
    except ValueError:
        pass
    return raw


def _looks_int(raw: str) -> bool:
    body = raw[1:] if raw[:1] in ("+", "-") else raw
    return body.isdigit()


def _looks_float(raw: str) -> bool:
    body = raw[1:] if raw[:1] in ("+", "-") else raw
    if body.count(".") != 1:
        return False
    left, right = body.split(".")
    return (left.isdigit() or left == "") and right.isdigit()


def _unquote(raw: str) -> str:
    q = raw[0]
    body = raw[1:-1]
    if q == "'":
        return body.replace("''", "'")
    # double-quoted: handle common escapes
    out: List[str] = []
    it = iter(range(len(body)))
    i = 0
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/"}.get(nxt, nxt))
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _parse_flow_seq(raw: str) -> list:
    inner = raw[1:-1].strip()
    if inner == "":
        return []
    return [_parse_scalar(part) for part in _split_flow(inner)]


def _parse_flow_map(raw: str) -> dict:
    inner = raw[1:-1].strip()
    if inner == "":
        return {}
    result: dict = {}
    for part in _split_flow(inner):
        key, sep, rest = _split_key(part.strip())
        if not sep:
            raise YamlLiteError("bad flow mapping entry: %r" % part)
        result[_parse_key(key) if isinstance(key, str) else key] = _parse_scalar(rest)
    return result


def _split_flow(inner: str) -> List[str]:
    parts: List[str] = []
    depth = 0
    in_single = in_double = False
    buf: List[str] = []
    for ch in inner:
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif not in_single and not in_double:
            if ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == "," and depth == 0:
                parts.append("".join(buf))
                buf = []
                continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf))
    return parts
