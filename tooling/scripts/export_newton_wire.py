from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from reduce_fixture import reduce_html_file
from wire_v2 import encode as document_to_wire


def escape_value(value: Any) -> str:
    if value is None:
        return ""
    text = str(value)
    text = text.replace("\\", "\\\\")
    text = text.replace("\t", "\\t")
    text = text.replace("\r", "\\r")
    text = text.replace("\n", "\\n")
    return text


def emit_record(kind: str, *fields: Any) -> str:
    escaped = [escape_value(field) for field in fields]
    return "\t".join([kind, *escaped]).rstrip()


def document_to_wire_v1(document: dict[str, Any]) -> str:
    lines = ["OBOE-DOC\t1"]
    lines.append(emit_record("TITLE", document.get("title", "")))
    lines.append(emit_record("URL", document.get("canonicalURL") or document.get("sourceURL") or ""))
    lines.append(emit_record("STATUS", document.get("status", "")))
    lines.append(emit_record("FETCH", document.get("fetchMode", "")))

    for block in document.get("blocks", []):
        lines.append(emit_record("BLOCK", block.get("kind", ""), block.get("text", "")))

    for index, link in enumerate(document.get("links", []), start=1):
        lines.append(
            emit_record(
                "LINK",
                index,
                link.get("label", ""),
                link.get("href", ""),
                link.get("kind", ""),
            )
        )

    for form_index, form in enumerate(document.get("forms", []), start=1):
        lines.append(
            emit_record(
                "FORM",
                form_index,
                (form.get("method") or "").upper(),
                form.get("action", ""),
            )
        )
        for field in form.get("fields", []):
            lines.append(
                emit_record(
                    "FIELD",
                    form_index,
                    field.get("type", ""),
                    field.get("label") or field.get("name") or field.get("id") or "",
                    field.get("value", ""),
                )
            )

    image = document.get("selectedImage")
    if image:
        lines.append(
            emit_record(
                "IMAGE",
                image.get("alt") or image.get("src") or "",
                image.get("src", ""),
                image.get("width", ""),
                image.get("height", ""),
                image.get("format", ""),
            )
        )

    for warning in document.get("warnings", []):
        lines.append(emit_record("WARN", warning))

    lines.append("END")
    return "\n".join(lines) + "\n"


def load_document(path: Path) -> dict[str, Any]:
    if path.suffix.lower() == ".html":
        return reduce_html_file(path)
    return json.loads(path.read_text(encoding="utf-8"))


def export_path(input_path: Path, output_dir: Path | None) -> list[Path]:
    written_files: list[Path] = []
    if input_path.is_file():
        document = load_document(input_path)
        wire = document_to_wire(document)
        if output_dir is None:
            print(wire, end="")
            return written_files
        output_path = output_dir / f"{input_path.stem}.txt"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(wire, encoding="utf-8")
        written_files.append(output_path)
        return written_files

    for path in sorted(input_path.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".json", ".html"}:
            continue
        document = load_document(path)
        wire = document_to_wire(document)
        if output_dir is None:
            print(f"== {path} ==")
            print(wire, end="")
            continue
        relative = path.relative_to(input_path).with_suffix(".txt")
        output_path = output_dir / relative
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(wire, encoding="utf-8")
        written_files.append(output_path)
    return written_files


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export NewtonDocument JSON as line-oriented Newton wire text.")
    parser.add_argument("input", type=Path, help="Reduced JSON file, HTML file, or directory")
    parser.add_argument("--output-dir", type=Path, help="Directory for wire output")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    written_files = export_path(args.input, args.output_dir)
    if args.output_dir is not None:
        print(f"Wrote {len(written_files)} wire document(s) to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
