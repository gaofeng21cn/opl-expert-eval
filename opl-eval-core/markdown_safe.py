"""Zero-dependency safe Markdown renderer tailored for clinical evaluation cases.

Security guarantees:
- All raw HTML input is escaped before controlled structural rendering (zero XSS vectors).
- Only strictly allowlisted tags are emitted: h3-h6, p, br, hr, blockquote, pre, code,
  ul, ol, li, strong, em, a (http/https only with rel="noopener noreferrer"),
  div.md-table-wrap, table.md-table, thead, tbody, tr, th, td.
- Underscores inside identifiers (e.g. case_id, arm_a, stage_iii) are never converted to <em>.
"""

from __future__ import annotations

import html
import re
from typing import Callable

_FENCE_RE = re.compile(r"^```([A-Za-z0-9_+-]*)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_HR_RE = re.compile(r"^\s*(?:---+|\*\*\*+)\s*$")
_UL_RE = re.compile(r"^\s*[-*+]\s+(.+)$")
_OL_RE = re.compile(r"^\s*\d+[.)]\s+(.+)$")
_BQ_RE = re.compile(r"^\s*>\s?(.*)$")
_ALIGN_CELL_RE = re.compile(r"^:?-{3,}:?$")

_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_LINK_RE = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
_STRONG_RE = re.compile(r"\*\*([^*\n]+?)\*\*")
_EM_RE = re.compile(r"(?<!\*)\*([^*\n]+?)\*(?!\*)")


def _split_table_row(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith(r"\|"):
        stripped = stripped[:-1]
    cells: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in stripped:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    if escaped:
        buf.append("\\")
    cells.append("".join(buf).strip())
    return cells


def _parse_table_alignments(sep_line: str, expected_cols: int) -> list[str] | None:
    if "|" not in sep_line:
        return None
    cells = _split_table_row(sep_line)
    if len(cells) != expected_cols or expected_cols == 0:
        return None
    aligns: list[str] = []
    for c in cells:
        token = c.strip()
        if not _ALIGN_CELL_RE.match(token):
            return None
        left = token.startswith(":")
        right = token.endswith(":")
        if left and right:
            aligns.append("center")
        elif right:
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _is_safe_http_url(raw_url: str) -> bool:
    u = raw_url.strip()
    lower = u.lower()
    if not (lower.startswith("https://") or lower.startswith("http://")):
        return False
    # Reject control characters or whitespace inside URL
    return not any(ord(ch) < 33 for ch in u)


def _render_inline(raw_text: str) -> str:
    # Step 1: Extract inline code spans before escaping/emphasis so raw code stays verbatim.
    placeholders: list[str] = []

    def _stash(fragment: str) -> str:
        idx = len(placeholders)
        placeholders.append(fragment)
        return f"\x00PH{idx}\x00"

    def _replace_code(match: re.Match[str]) -> str:
        return _stash(f"<code>{html.escape(match.group(1), quote=True)}</code>")

    def _replace_link(match: re.Match[str]) -> str:
        label_raw = match.group(1)
        url_raw = match.group(2).strip()
        label_html = _render_inline_formatting_only(html.escape(label_raw, quote=True))
        if not _is_safe_http_url(url_raw):
            return _stash(html.escape(match.group(0), quote=True))
        safe_href = html.escape(url_raw, quote=True)
        return _stash(f'<a href="{safe_href}" target="_blank" rel="noopener noreferrer">{label_html}</a>')

    working = _INLINE_CODE_RE.sub(_replace_code, raw_text)
    working = _LINK_RE.sub(_replace_link, working)
    escaped = html.escape(working, quote=True)
    formatted = _render_inline_formatting_only(escaped)

    def _restore(match: re.Match[str]) -> str:
        return placeholders[int(match.group(1))]

    # Two passes are not needed because _stash creates unique top-level tokens.
    return re.sub(r"\x00PH(\d+)\x00", _restore, formatted)


def _render_inline_formatting_only(escaped_text: str) -> str:
    out = _STRONG_RE.sub(r"<strong>\1</strong>", escaped_text)
    out = _EM_RE.sub(r"<em>\1</em>", out)
    return out


def _starts_special_block(lines: list[str], idx: int) -> bool:
    line = lines[idx]
    if not line.strip():
        return True
    if _FENCE_RE.match(line) or _HEADING_RE.match(line) or _HR_RE.match(line):
        return True
    if _UL_RE.match(line) or _OL_RE.match(line) or _BQ_RE.match(line):
        return True
    if "|" in line and idx + 1 < len(lines):
        hdr_cells = _split_table_row(line)
        if len(hdr_cells) >= 1 and _parse_table_alignments(lines[idx + 1], len(hdr_cells)) is not None:
            return True
    return False


def render_safe_markdown(text: str) -> str:
    """Render clinical case/output Markdown into safe allowlisted HTML."""
    if not text:
        return ""
    norm = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = norm.split("\n")
    blocks: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        # 1. Fenced code block
        fm = _FENCE_RE.match(line)
        if fm:
            code_lines: list[str] = []
            i += 1
            while i < n and not _FENCE_RE.match(lines[i]):
                code_lines.append(lines[i])
                i += 1
            if i < n:
                i += 1
            escaped_code = html.escape("\n".join(code_lines), quote=True)
            blocks.append(f"<pre><code>{escaped_code}</code></pre>")
            continue

        # 2. Heading (mapped to h3-h6 so card hierarchy stays balanced)
        hm = _HEADING_RE.match(line)
        if hm:
            level = min(6, max(3, len(hm.group(1)) + 2))
            blocks.append(f"<h{level}>{_render_inline(hm.group(2))}</h{level}>")
            i += 1
            continue

        # 3. Horizontal rule
        if _HR_RE.match(line):
            blocks.append("<hr>")
            i += 1
            continue

        # 4. GFM pipe table
        if "|" in line and i + 1 < n:
            hdr_cells = _split_table_row(line)
            aligns = _parse_table_alignments(lines[i + 1], len(hdr_cells))
            if aligns is not None:
                i += 2
                thead_cells = [
                    f'<th style="text-align:{aligns[col]}">{_render_inline(hdr_cells[col])}</th>'
                    for col in range(len(hdr_cells))
                ]
                body_rows: list[str] = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    row_cells = _split_table_row(lines[i])
                    if len(row_cells) < len(hdr_cells):
                        row_cells.extend([""] * (len(hdr_cells) - len(row_cells)))
                    row_cells = row_cells[: len(hdr_cells)]
                    tds = [
                        f'<td style="text-align:{aligns[col]}">{_render_inline(row_cells[col])}</td>'
                        for col in range(len(hdr_cells))
                    ]
                    body_rows.append(f"<tr>{''.join(tds)}</tr>")
                    i += 1
                tbody_html = f"<tbody>{''.join(body_rows)}</tbody>" if body_rows else ""
                blocks.append(
                    '<div class="md-table-wrap" tabindex="0" role="region" aria-label="数据表"><table class="md-table">'
                    f"<thead><tr>{''.join(thead_cells)}</tr></thead>{tbody_html}</table></div>"
                )
                continue

        # 5. Blockquote
        if _BQ_RE.match(line):
            bq_lines: list[str] = []
            while i < n:
                bm = _BQ_RE.match(lines[i])
                if not bm:
                    break
                bq_lines.append(bm.group(1))
                i += 1
            inner_html = render_safe_markdown("\n".join(bq_lines))
            blocks.append(f"<blockquote>{inner_html}</blockquote>")
            continue

        # 6. Unordered / Ordered list
        if _UL_RE.match(line):
            items: list[str] = []
            while i < n:
                um = _UL_RE.match(lines[i])
                if not um:
                    break
                items.append(f"<li>{_render_inline(um.group(1))}</li>")
                i += 1
            blocks.append(f"<ul>{''.join(items)}</ul>")
            continue

        if _OL_RE.match(line):
            items = []
            while i < n:
                om = _OL_RE.match(lines[i])
                if not om:
                    break
                items.append(f"<li>{_render_inline(om.group(1))}</li>")
                i += 1
            blocks.append(f"<ol>{''.join(items)}</ol>")
            continue

        # 7. Paragraph (join contiguous plain lines with <br>)
        para_lines: list[str] = [line]
        i += 1
        while i < n and not _starts_special_block(lines, i):
            para_lines.append(lines[i])
            i += 1
        rendered_lines = [_render_inline(pl) for pl in para_lines]
        blocks.append(f"<p>{'<br>'.join(rendered_lines)}</p>")

    return "\n".join(blocks)
