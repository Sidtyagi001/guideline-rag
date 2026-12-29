"""Read-only multi-format guideline ingestion and separate JSON index persistence.

Supported input formats:
- Markdown / plain text: .md, .markdown, .txt
- PDF documents: .pdf (via pypdf / PyMuPDF)
- Word documents: .docx (via python-docx, with stdlib zipfile/XML fallback)
- Claude artifacts / web exports: .html, .htm (via BeautifulSoup, with stdlib fallback), .json
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from xml.etree import ElementTree as ET

SUPPORTED_EXTENSIONS = {".md", ".markdown", ".txt", ".pdf", ".docx", ".html", ".htm", ".json"}
HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
SECTION_NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+(.+)$")
PDF_HEADING_RE = re.compile(r"^(\d+\.\d+(?:\.\d+)*)\s+([A-Z][^\n]{2,80})$")
INDEX_SCHEMA_VERSION = 2

EXTENSION_TO_TYPE = {
    ".md": "md",
    ".markdown": "md",
    ".txt": "txt",
    ".pdf": "pdf",
    ".docx": "docx",
    ".html": "artifact",
    ".htm": "artifact",
    ".json": "json",
}


class IngestionError(Exception):
    """Raised when guideline documents or the index cannot be loaded safely."""


@dataclass(frozen=True)
class Section:
    """One retrievable section extracted from an annotation guideline file."""

    chunk_id: str
    doc_name: str
    doc_title: str
    section_id: str
    heading: str
    text: str
    source_path: str
    source_type: str = "md"

    @property
    def citation(self) -> str:
        """Canonical human-readable citation tag."""
        return f"{self.doc_name} §{self.section_id}"

    @property
    def full_citation(self) -> str:
        """Citation tag including the section heading."""
        return f"{self.doc_name} §{self.section_id}: {self.heading}"


def _list_supported_files(directory: Path) -> list[Path]:
    if not directory.exists():
        raise IngestionError(f"Guidelines directory does not exist: {directory}")
    if not directory.is_dir():
        raise IngestionError(f"Guidelines path is not a directory: {directory}")
    return sorted(
        p for p in directory.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def compute_file_hashes(
    guidelines_dir: str | Path,
    extra_dirs: Iterable[str | Path] | None = None,
) -> dict[str, str]:
    """Return SHA-256 hex digests for all supported input files (read-only)."""
    dirs = [Path(guidelines_dir)]
    if extra_dirs:
        for d in extra_dirs:
            dp = Path(d)
            if dp.exists() and dp.is_dir():
                dirs.append(dp)

    hashes: dict[str, str] = {}
    for directory in dirs:
        if not directory.exists() or not directory.is_dir():
            if directory == dirs[0]:
                raise IngestionError(f"Guidelines directory not found: {directory}")
            continue
        for path in _list_supported_files(directory):
            key = f"{directory.name}/{path.name}" if len(dirs) > 1 else path.name
            hashes[key] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def _read_text_readonly(path: Path) -> str:
    """Read a UTF-8 text file safely without modifying it."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise IngestionError(f"Cannot decode '{path.name}' as UTF-8: {exc}") from exc
    except OSError as exc:
        raise IngestionError(f"Cannot read '{path.name}': {exc}") from exc


def _split_heading(raw_heading: str, fallback_num: int) -> tuple[str, str]:
    """Extract a section number (e.g. '1.2') and clean heading title."""
    cleaned = raw_heading.strip()
    match = SECTION_NUM_RE.match(cleaned)
    if match:
        return match.group(1), match.group(2).strip()
    return f"S{fallback_num}", cleaned


def _parse_markdown_text(content: str, path: Path, source_type: str = "md") -> list[Section]:
    """Parse Markdown-structured text into titled sections."""
    if not content.strip():
        raise IngestionError(f"Guideline file is empty: {path.name}")

    lines = content.splitlines()
    doc_title = path.stem.replace("_", " ").replace("-", " ").title()
    sections: list[Section] = []

    current_sec_id: str | None = None
    current_heading: str | None = None
    buffer: list[str] = []
    auto_num = 0
    resolved_path = str(path.resolve())

    def flush() -> None:
        nonlocal buffer
        body = "\n".join(buffer).strip()
        if current_sec_id is not None and current_heading is not None and body:
            chunk_id = f"{path.name}::§{current_sec_id}"
            sections.append(
                Section(
                    chunk_id=chunk_id,
                    doc_name=path.name,
                    doc_title=doc_title,
                    section_id=current_sec_id,
                    heading=current_heading,
                    text=body,
                    source_path=resolved_path,
                    source_type=source_type,
                )
            )
        buffer = []

    for line in lines:
        heading_match = HEADING_RE.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            raw_title = heading_match.group(2).strip()
            if level == 1 and current_sec_id is None and not sections:
                doc_title = raw_title
                continue
            flush()
            auto_num += 1
            current_sec_id, current_heading = _split_heading(raw_title, auto_num)
        else:
            buffer.append(line)

    flush()

    if not sections:
        sections.append(
            Section(
                chunk_id=f"{path.name}::§S1",
                doc_name=path.name,
                doc_title=doc_title,
                section_id="S1",
                heading=doc_title,
                text=content.strip(),
                source_path=resolved_path,
                source_type=source_type,
            )
        )

    return sections


def _parse_pdf_file(path: Path) -> list[Section]:
    """Extract text from a PDF file page-by-page (read-only)."""
    pages: list[tuple[int, str]] = []
    try:
        import pypdf  # type: ignore[import-untyped]

        reader = pypdf.PdfReader(str(path))
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append((idx, text))
    except ImportError:
        try:
            import fitz  # type: ignore[import-untyped]

            with fitz.open(str(path)) as doc:
                for idx, page in enumerate(doc, start=1):
                    text = page.get_text("text").strip()
                    if text:
                        pages.append((idx, text))
        except ImportError as exc:
            raise IngestionError(
                f"PDF support requires 'pypdf' or 'pymupdf' to read '{path.name}'."
            ) from exc
    except Exception as exc:
        raise IngestionError(f"Failed to read PDF '{path.name}': {exc}") from exc

    if not pages:
        raise IngestionError(f"PDF contains no extractable text: {path.name}")

    doc_title = path.stem.replace("_", " ").replace("-", " ").title()
    resolved_path = str(path.resolve())
    sections: list[Section] = []

    for page_num, page_text in pages:
        lines = [ln.strip() for ln in page_text.splitlines() if ln.strip()]
        # Try splitting numbered sections within a page if clear headings exist.
        current_id = f"p{page_num}"
        current_heading = f"Page {page_num}"
        buf: list[str] = []
        found_subheadings = False

        def flush_page() -> None:
            nonlocal buf
            body = "\n".join(buf).strip()
            if body:
                sec_id = current_id
                if any(s.section_id == sec_id for s in sections):
                    sec_id = f"{sec_id}-p{page_num}"
                sections.append(
                    Section(
                        chunk_id=f"{path.name}::§{sec_id}",
                        doc_name=path.name,
                        doc_title=doc_title,
                        section_id=sec_id,
                        heading=current_heading,
                        text=body,
                        source_path=resolved_path,
                        source_type="pdf",
                    )
                )
            buf = []

        for line in lines:
            match = PDF_HEADING_RE.match(line)
            if match:
                if buf:
                    flush_page()
                found_subheadings = True
                current_id = match.group(1)
                current_heading = match.group(2).strip()
            else:
                buf.append(line)

        if found_subheadings or buf:
            flush_page()

    return sections


def _parse_docx_stdlib(path: Path) -> list[str]:
    """Fallback DOCX reader using only Python stdlib zipfile + XML."""
    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    lines: list[str] = []
    with zipfile.ZipFile(str(path), "r") as zf:
        if "word/document.xml" not in zf.namelist():
            raise IngestionError(f"Invalid DOCX (missing word/document.xml): {path.name}")
        root = ET.fromstring(zf.read("word/document.xml"))
        for para in root.findall(".//w:p", ns):
            style_el = para.find(".//w:pPr/w:pStyle", ns)
            style_val = style_el.attrib.get(f"{{{ns['w']}}}val", "") if style_el is not None else ""
            texts = [t.text for t in para.findall(".//w:t", ns) if t.text]
            joined = "".join(texts).strip()
            if not joined:
                continue
            low_style = style_val.lower()
            if "heading1" in low_style or low_style == "title":
                lines.append(f"# {joined}")
            elif "heading2" in low_style:
                lines.append(f"## {joined}")
            elif "heading3" in low_style:
                lines.append(f"### {joined}")
            else:
                lines.append(joined)
    return lines


def _parse_docx_file(path: Path) -> list[Section]:
    """Extract titled sections from a .docx file (read-only)."""
    lines: list[str] = []
    try:
        import docx  # type: ignore[import-untyped]

        document = docx.Document(str(path))
        for para in document.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            style_name = (para.style.name if para.style else "").lower()
            if style_name == "title" or style_name == "heading 1":
                lines.append(f"# {text}")
            elif style_name == "heading 2":
                lines.append(f"## {text}")
            elif style_name == "heading 3":
                lines.append(f"### {text}")
            elif style_name == "heading 4":
                lines.append(f"#### {text}")
            else:
                lines.append(text)
    except ImportError:
        try:
            lines = _parse_docx_stdlib(path)
        except Exception as exc:
            raise IngestionError(f"Failed to read DOCX '{path.name}': {exc}") from exc
    except Exception as exc:
        # Try stdlib fallback before giving up.
        try:
            lines = _parse_docx_stdlib(path)
        except Exception:
            raise IngestionError(f"Failed to read DOCX '{path.name}': {exc}") from exc

    content = "\n".join(lines).strip()
    if not content:
        raise IngestionError(f"DOCX contains no extractable text: {path.name}")
    return _parse_markdown_text(content, path, source_type="docx")


class _SimpleHTMLToMarkdown(HTMLParser):
    """Stdlib HTML-to-Markdown converter for Claude artifacts and web docs."""

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._heading_level = 0
        self._buf: list[str] = []
        self.lines: list[str] = []

    def _flush(self) -> None:
        text = " ".join("".join(self._buf).split()).strip()
        if text:
            if self._heading_level > 0:
                self.lines.append(f"{'#' * self._heading_level} {text}")
            else:
                self.lines.append(text)
        self._buf = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript", "svg"}:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if t in {"h1", "h2", "h3", "h4"}:
            self._flush()
            self._heading_level = int(t[1])
        elif t in {"p", "li", "br", "tr", "div", "section", "article"}:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript", "svg"} and self._skip_depth:
            self._skip_depth -= 1
            return
        if self._skip_depth:
            return
        if t in {"h1", "h2", "h3", "h4"}:
            self._flush()
            self._heading_level = 0
        elif t in {"p", "li", "tr", "section", "article"}:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._buf.append(data)


def _parse_html_artifact(path: Path) -> list[Section]:
    """Extract headings and text from an HTML/Claude artifact export (read-only)."""
    raw_html = _read_text_readonly(path)
    if not raw_html.strip():
        raise IngestionError(f"HTML artifact file is empty: {path.name}")

    lines: list[str] = []
    try:
        from bs4 import BeautifulSoup  # type: ignore[import-untyped]

        soup = BeautifulSoup(raw_html, "html.parser")
        for bad in soup(["script", "style", "noscript", "svg"]):
            bad.decompose()
        for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre"]):
            text = " ".join(el.get_text(" ").split()).strip()
            if not text:
                continue
            if el.name in {"h1", "h2", "h3", "h4"}:
                lines.append(f"{'#' * int(el.name[1])} {text}")
            else:
                lines.append(text)
    except ImportError:
        parser = _SimpleHTMLToMarkdown()
        parser.feed(raw_html)
        parser._flush()
        lines = parser.lines

    content = "\n".join(lines).strip()
    if not content:
        raise IngestionError(f"HTML artifact contains no readable text: {path.name}")
    return _parse_markdown_text(content, path, source_type="artifact")


def _parse_json_artifact(path: Path) -> list[Section]:
    """Extract sections from a JSON artifact or structured guideline export."""
    raw = _read_text_readonly(path)
    try:
        data: Any = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise IngestionError(f"Invalid JSON in '{path.name}': {exc}") from exc

    md_lines: list[str] = []

    def flatten(obj: Any, level: int = 2) -> None:
        if isinstance(obj, dict):
            title = obj.get("title") or obj.get("heading") or obj.get("name")
            body = obj.get("content") or obj.get("text") or obj.get("body") or obj.get("rules")
            if isinstance(title, str) and (isinstance(body, str) or isinstance(body, list)):
                md_lines.append(f"{'#' * min(level, 4)} {title.strip()}")
                if isinstance(body, str):
                    md_lines.append(body.strip())
                else:
                    for item in body:
                        md_lines.append(str(item).strip())
                return
            for key, val in obj.items():
                if isinstance(val, (dict, list)):
                    md_lines.append(f"{'#' * min(level, 4)} {key}")
                    flatten(val, min(level + 1, 4))
                elif val is not None and str(val).strip():
                    md_lines.append(f"{key}: {str(val).strip()}")
        elif isinstance(obj, list):
            for item in obj:
                flatten(item, level)
        elif obj is not None and str(obj).strip():
            md_lines.append(str(obj).strip())

    flatten(data, level=2)
    content = "\n".join(md_lines).strip()
    if not content:
        raise IngestionError(f"JSON artifact contains no readable text: {path.name}")
    return _parse_markdown_text(content, path, source_type="json")


def parse_guideline_file(path: Path) -> list[Section]:
    """Parse one supported guideline file (.md, .txt, .pdf, .docx, .html, .json)."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _parse_pdf_file(path)
    if ext == ".docx":
        return _parse_docx_file(path)
    if ext in {".html", ".htm"}:
        return _parse_html_artifact(path)
    if ext == ".json":
        return _parse_json_artifact(path)
    if ext in {".md", ".markdown", ".txt"}:
        return _parse_markdown_text(_read_text_readonly(path), path, source_type=EXTENSION_TO_TYPE[ext])
    raise IngestionError(f"Unsupported file format '{ext}': {path.name}")


def load_guidelines(
    guidelines_dir: str | Path,
    extra_dirs: Iterable[str | Path] | None = None,
) -> list[Section]:
    """Load all supported guideline documents from one or more directories (read-only)."""
    primary = Path(guidelines_dir)
    files = _list_supported_files(primary)

    if extra_dirs:
        for d in extra_dirs:
            dp = Path(d)
            if dp.exists() and dp.is_dir():
                files.extend(_list_supported_files(dp))

    if not files:
        exts = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise IngestionError(f"No guideline files ({exts}) found in: {primary}")

    all_sections: list[Section] = []
    for path in files:
        all_sections.extend(parse_guideline_file(path))

    if not all_sections:
        raise IngestionError(f"No readable sections extracted from: {primary}")

    return all_sections


def _ensure_separate_index_path(guidelines_dir: Path, index_path: Path) -> None:
    """Prevent writing the generated index inside the read-only input directory."""
    try:
        index_resolved = index_path.resolve()
        guidelines_resolved = guidelines_dir.resolve()
        if index_resolved == guidelines_resolved or guidelines_resolved in index_resolved.parents:
            raise IngestionError(
                f"Refusing to write index inside input directory '{guidelines_dir}'. "
                "Use a separate output folder such as 'index/'."
            )
    except OSError as exc:
        raise IngestionError(f"Invalid index path '{index_path}': {exc}") from exc


def save_index(
    sections: Iterable[Section],
    guidelines_dir: str | Path,
    index_path: str | Path,
    extra_dirs: Iterable[str | Path] | None = None,
) -> Path:
    """Save parsed sections and source file hashes to a separate JSON index file."""
    gdir = Path(guidelines_dir)
    out_path = Path(index_path)
    _ensure_separate_index_path(gdir, out_path)

    payload = {
        "schema_version": INDEX_SCHEMA_VERSION,
        "guidelines_dir": str(gdir.resolve()),
        "source_hashes": compute_file_hashes(gdir, extra_dirs=extra_dirs),
        "sections": [asdict(s) for s in sections],
    }

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        raise IngestionError(f"Failed to write index '{out_path}': {exc}") from exc

    return out_path


def load_or_build_index(
    guidelines_dir: str | Path,
    index_path: str | Path | None = None,
    rebuild: bool = False,
    extra_dirs: Iterable[str | Path] | None = None,
) -> list[Section]:
    """Load a fresh cached index or build a new one without touching input files."""
    gdir = Path(guidelines_dir)
    current_hashes = compute_file_hashes(gdir, extra_dirs=extra_dirs)
    if not current_hashes:
        exts = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise IngestionError(f"No guideline files ({exts}) found in: {gdir}")

    if index_path is None:
        return load_guidelines(gdir, extra_dirs=extra_dirs)

    idx_path = Path(index_path)
    if not rebuild and idx_path.exists():
        try:
            data = json.loads(idx_path.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and data.get("schema_version") == INDEX_SCHEMA_VERSION
                and data.get("source_hashes") == current_hashes
                and isinstance(data.get("sections"), list)
                and data["sections"]
            ):
                return [Section(**item) for item in data["sections"]]
        except (OSError, json.JSONDecodeError, TypeError, KeyError):
            # Corrupt or outdated index: safely rebuild from read-only inputs.
            pass

    sections = load_guidelines(gdir, extra_dirs=extra_dirs)
    save_index(sections, gdir, idx_path, extra_dirs=extra_dirs)
    return sections
