from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit


BLOCK_TAGS = {
    "p": ("paragraph", "body"),
    "li": ("listItem", "list"),
    "blockquote": ("quote", "quote"),
    "pre": ("preformatted", "pre"),
}

HEADING_TAGS = {f"h{level}": f"h{level}" for level in range(1, 7)}
UNSUPPORTED_TAGS = {"script", "style", "iframe", "video", "audio", "canvas", "object", "embed"}
FORM_UNSUPPORTED_TAGS = {"select", "textarea", "button"}
WHITESPACE_RE = re.compile(r"\s+")


@dataclass
class BlockContext:
    tag: str
    kind: str
    style_hint: str
    preserve_whitespace: bool = False
    text_chunks: list[str] = field(default_factory=list)
    link_refs: list[str] = field(default_factory=list)
    starts: dict[str, int] = field(default_factory=dict)
    characters: int = 0
    faces: list = field(default_factory=list)
    hints: list = field(default_factory=list)


@dataclass
class AnchorContext:
    href: str
    text_chunks: list[str] = field(default_factory=list)
    block: BlockContext | None = None
    emitted: bool = False
    start: int = 0


@dataclass
class LabelContext:
    target: str | None
    text_chunks: list[str] = field(default_factory=list)
    field_refs: list[dict[str, Any]] = field(default_factory=list)


def normalize_text(text: str, preserve_whitespace: bool = False) -> str:
    if preserve_whitespace:
        return text.strip("\n")
    # A marker distinguishes <br> from whitespace in the HTML source.
    return "\n".join(WHITESPACE_RE.sub(" ", line).strip() for line in text.split("\u2028"))


def parse_dimension(value: str | None) -> int | None:
    if not value:
        return None
    match = re.search(r"\d+", value)
    if not match:
        return None
    return int(match.group(0))


def infer_fixture_url(input_path: Path, fixtures_root: Path) -> str:
    relative = input_path.resolve().relative_to(fixtures_root.resolve()).as_posix()
    return f"http://fixtures.local/{relative}"


def infer_format(source: str) -> str:
    suffix = Path(urlsplit(source).path).suffix.lower().lstrip(".")
    return suffix or "unknown"


def choose_image(candidates: list[dict[str, Any]], warnings: list[str]) -> dict[str, Any] | None:
    if not candidates:
        return None

    def score(candidate: dict[str, Any]) -> tuple[int, int]:
        width = candidate.get("width")
        height = candidate.get("height")
        if width is None or height is None:
            return (-1, -candidate["order"])
        return (width * height, -candidate["order"])

    selected = max(candidates, key=score)
    if selected.get("width") is None or selected.get("height") is None:
        warnings.append("Selected image without complete dimensions; image choice may be unstable.")

    return {
        "src": selected["src"],
        "alt": selected.get("alt") or "",
        "width": selected.get("width"),
        "height": selected.get("height"),
        "displayWidth": selected.get("width"),
        "displayHeight": selected.get("height"),
        "format": selected["format"],
        "storageRef": selected["src"],
    }


class NewtonIRParser(HTMLParser):
    def __init__(self, source_url: str, fetch_mode: str = "direct") -> None:
        super().__init__(convert_charrefs=True)
        self.source_url = source_url
        self.base_url = source_url
        self.fetch_mode = fetch_mode
        self.title_chunks: list[str] = []
        self.in_title = False
        self.block_stack: list[BlockContext] = []
        self.anchor_stack: list[AnchorContext] = []
        self.label_stack: list[LabelContext] = []
        self.current_form: dict[str, Any] | None = None
        self.forms: list[dict[str, Any]] = []
        self.blocks: list[dict[str, Any]] = []
        self.links: list[dict[str, Any]] = []
        self.image_candidates: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self.metadata: dict[str, Any] = {"contentType": "text/html"}
        self.ignored_depth = 0
        self.block_counter = 0
        self.link_counter = 0
        self.form_counter = 0
        self.field_counter = 0
        self.image_counter = 0
        self.styles = []
        self.face_count = 0
        self.menu_stack = []
        self.fields_by_id: dict[str, list[dict[str, Any]]] = {}
        self.pending_labels_by_target: dict[str, str] = {}

    def current_block(self) -> BlockContext | None:
        return self.block_stack[-1] if self.block_stack else None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = {key.lower(): value for key, value in attrs}

        if self.ignored_depth:
            if tag in UNSUPPORTED_TAGS:
                self.ignored_depth += 1
            return

        if tag in UNSUPPORTED_TAGS:
            self.ignored_depth = int(tag != 'embed')
            self.warnings.append(f"Dropped unsupported <{tag}> content.")
            return

        if self.fetch_mode == 'helper' and tag in {'b','strong','i','em','u','code','mark'}:
            if len(self.styles)<32:self.styles.append((tag,{'i':2,'em':2,'u':4,'code':8}.get(tag,1)))
            return
        if tag == "title":
            self.in_title = True
            return

        if tag == 'base':
            if attrs_dict.get('href'):
                self.base_url = urljoin(self.base_url, attrs_dict['href'])
            return

        if tag == 'nav':
            while self.block_stack: self.handle_endtag(self.block_stack[-1].tag)
            self.menu_stack.append((len(self.blocks),len(self.links),attrs_dict.get('aria-label') or 'Site menu'))
            return

        current = self.current_block()
        if current and (tag in HEADING_TAGS or tag in BLOCK_TAGS or tag == 'form'):
            if current.tag in {'oboeImplicit', tag}:
                self.handle_endtag(current.tag)

        if tag == 'br':
            self.handle_data('\n' if current and current.preserve_whitespace else '\u2028')
            return

        hints=[]
        if self.fetch_mode=='helper':
            for key in ('data-oboe-family','data-oboe-role'):
                hint=attrs_dict.get(key)
                if hint in ('sans','serif','article','byline','caption','post','quote','result','summary','source','tableHead','tableRow'): hints.append(hint)
        if tag in HEADING_TAGS:
            self.block_stack.append(BlockContext(tag=tag, kind="heading", style_hint=HEADING_TAGS[tag], hints=hints))
            return

        if tag in BLOCK_TAGS:
            kind, style_hint = BLOCK_TAGS[tag]
            self.block_stack.append(
                BlockContext(
                    tag=tag,
                    kind=kind,
                    style_hint=style_hint,hints=hints,
                    preserve_whitespace=(tag == "pre"),
                )
            )
            return

        if tag == "hr":
            if self.current_block() and self.current_block().tag == 'oboeImplicit':
                self.handle_endtag('oboeImplicit')
            self.blocks.append(
                {
                    "id": self.next_block_id(),
                    "kind": "rule",
                    "text": "",
                    "linkRefs": [],
                    "styleHints": ["rule"],
                }
            )
            return

        if tag == "a":
            href = urljoin(self.base_url, attrs_dict.get("href") or "")
            self.anchor_stack.append(AnchorContext(href=href))
            return

        if tag == "img":
            self.image_counter += 1
            src = urljoin(self.base_url, attrs_dict.get("src") or "")
            self.image_candidates.append(
                {
                    "order": self.image_counter,
                    "href": self.anchor_stack[-1].href if self.anchor_stack else "",
                    "after": self.blocks[-1]["id"] if self.blocks else "",
                    "src": src,
                    "alt": attrs_dict.get("alt") or "",
                    "width": parse_dimension(attrs_dict.get("width")),
                    "height": parse_dimension(attrs_dict.get("height")),
                    "format": infer_format(src),
                }
            )
            return

        if tag == "form":
            self.form_counter += 1
            self.current_form = {
                "id": f"f{self.form_counter}",
                "method": (attrs_dict.get("method") or "get").lower(),
                "action": urljoin(self.base_url, attrs_dict.get("action") or self.source_url),
                "fields": [],
                "submitLabel": None,
            }
            self.forms.append(self.current_form)
            # A form block shares its form's ID so the renderer can place the
            # controls in document order. Historical v1 artifacts stay intact.
            self.blocks.append({"id": self.current_form["id"], "kind": "form",
                                "text": "", "linkRefs": [], "styleHints": []})
            return

        if tag == "label":
            self.label_stack.append(LabelContext(target=attrs_dict.get("for")))
            return

        if tag == "input":
            self.handle_input(attrs_dict)
            return

        if tag in FORM_UNSUPPORTED_TAGS:
            self.warnings.append(f"Encountered unsupported form control <{tag}>.")

    def handle_endtag(self, tag: str) -> None:
        if tag == 'nav' and self.menu_stack:
            while self.block_stack: self.handle_endtag(self.block_stack[-1].tag)
            start, first, label = self.menu_stack.pop()
            links = self.links[first:]
            if links:
                self.blocks[start:] = [dict(id=self.next_block_id(), kind='menu', text='\n'.join(l['label'] for l in links),
                                           styleHints=['menu']+(['mainNav'] if label=='Main site menu' else []), linkRefs=[l['id'] for l in links])]+[b for b in self.blocks[start:] if b['kind']=='form']
            return
        if self.ignored_depth:
            if tag in UNSUPPORTED_TAGS:
                self.ignored_depth -= 1
            return

        if tag == "title":
            self.in_title = False
            return

        if self.styles and tag==self.styles[-1][0]:
            self.styles.pop()
            return
        if tag == "a" and self.anchor_stack:
            anchor = self.anchor_stack.pop()
            self.flush_anchor(anchor, keep_empty=not anchor.emitted)
            return

        if tag == "label" and self.label_stack:
            label = self.label_stack.pop()
            label_text = normalize_text("".join(label.text_chunks))
            if not label_text:
                return
            for field_ref in label.field_refs:
                field_ref["label"] = label_text
            if label.target and label.target in self.fields_by_id:
                for field_ref in self.fields_by_id[label.target]:
                    field_ref["label"] = label_text
            elif label.target:
                self.pending_labels_by_target[label.target] = label_text
            return

        if tag == "form":
            self.current_form = None
            return

        if self.block_stack and self.block_stack[-1].tag == 'oboeImplicit' and tag in {'div','section','article','body','td','tr'}:
            tag = 'oboeImplicit'

        if self.block_stack and self.block_stack[-1].tag == tag:
            context = self.block_stack.pop()
            for anchor in self.anchor_stack:
                if anchor.block is context:
                    self.flush_anchor(anchor)
            raw = "".join(context.text_chunks)
            text = normalize_text(raw, context.preserve_whitespace)
            # Map source boundaries once. Only normalization whitespace may
            # disappear between corresponding source and display characters.
            starts = {}
            if self.fetch_mode == "helper" and context.starts:
                src = dst = 0
                for ref, at in context.starts.items():
                    if context.preserve_whitespace:
                        dst = max(0, at - (len(raw) - len(raw.lstrip("\n"))))
                    else:
                        while src < at:
                            if not raw[src].isspace() or raw[src] == "\u2028":
                                if dst < len(text) and text[dst] == " ":
                                    dst += 1
                                dst += 1
                            src += 1
                        if dst < len(text) and text[dst] == " ":
                            dst += 1
                    starts[ref] = dst
            if not text and context.kind != "rule":
                return
            faces=[]
            if context.faces:
                # Source offsets disambiguate repeated words.
                for left,right,face in context.faces:
                    begin=len(normalize_text(raw[:left],context.preserve_whitespace))
                    end=len(normalize_text(raw[:right],context.preserve_whitespace))
                    if begin<len(text) and text[begin]==' ' and not context.preserve_whitespace:begin+=1
                    if end>begin:faces.append((begin,end,face))
            self.blocks.append(
                {
                    "id": self.next_block_id(),
                    "kind": context.kind,
                    "text": text,
                    "linkRefs": context.link_refs,
                    **({"starts": starts} if starts else {}),
                    "styleHints": [context.style_hint]+context.hints,
                    **({"faces":faces} if faces else {}),
                }
            )

    def handle_data(self, data: str) -> None:
        if self.ignored_depth:
            return
        # Some publishers wrap product names in invisible separators.
        # Clean before measuring faces and anchor spans. Keep joining controls
        # in non-Latin runs and never touch href or submitted input values.
        if self.fetch_mode == "helper" and "\u200c" in data:
            data = re.sub(r"(?<=[A-Za-z0-9])\u200c|\u200c(?=[A-Za-z0-9])", "", data)
            if not data.strip("\u200c") and urlsplit(self.source_url).hostname in {"macrumors.com","www.macrumors.com"}:
                return
        if self.in_title:
            self.title_chunks.append(data)
            return
        if not self.block_stack and normalize_text(data):
            self.block_stack.append(BlockContext('oboeImplicit','paragraph','body'))
        block = self.current_block()
        if block is not None and not (self.current_form and self.label_stack):
            if self.styles and self.face_count<96 and data.strip():
                face=0
                for _,mask in self.styles:face|=mask
                block.faces.append((block.characters,block.characters+len(data),face))
                self.face_count+=1
            block.text_chunks.append(data)
            block.characters += len(data)
        if self.anchor_stack and block is not None and not (self.current_form and self.label_stack):
            anchor = self.anchor_stack[-1]
            if anchor.block is not block:
                self.flush_anchor(anchor)
                anchor.block = block
                anchor.start = block.characters - len(data)
            anchor.text_chunks.append(data)
        if self.label_stack:
            self.label_stack[-1].text_chunks.append(data)

    def flush_anchor(self, anchor, keep_empty=False):
        block = anchor.block
        label = normalize_text("".join(anchor.text_chunks), bool(block and block.preserve_whitespace))
        anchor.block = None
        anchor.text_chunks.clear()
        if not label and not keep_empty:
            return
        self.link_counter += 1
        link_id = f"l{self.link_counter}"
        self.links.append(dict(id=link_id, href=anchor.href, label=label or anchor.href,
                               kind=self.classify_link(anchor.href)))
        if label and block is not None:
            block.link_refs.append(link_id)
            block.starts[link_id] = anchor.start
        anchor.emitted = True

    def handle_input(self, attrs_dict: dict[str, str | None]) -> None:
        if self.current_form is None:
            return
        field_type = (attrs_dict.get("type") or "text").lower()
        if field_type not in {"text", "password", "hidden", "checkbox", "radio", "submit"}:
            self.warnings.append(f"Encountered unsupported input type '{field_type}'.")
            return

        self.field_counter += 1
        field_id = attrs_dict.get("id") or f"field{self.field_counter}"
        field = {
            "id": field_id,
            "name": attrs_dict.get("name") or "",
            "type": field_type,
            "value": (attrs_dict.get("value") or "") if "value" in attrs_dict else ("on" if field_type in {"checkbox", "radio"} else ""),
            "label": None,
        }

        if field_type in {"checkbox", "radio"}:
            field["checked"] = "checked" in attrs_dict

        self.current_form["fields"].append(field)
        self.fields_by_id.setdefault(field_id, []).append(field)

        if self.label_stack:
            self.label_stack[-1].field_refs.append(field)

        if field_id in self.pending_labels_by_target:
            field["label"] = self.pending_labels_by_target[field_id]

        if field_type == "submit" and self.current_form["submitLabel"] is None:
            self.current_form["submitLabel"] = field["value"] or "Submit"

    def classify_link(self, href: str) -> str:
        if href.startswith("mailto:"):
            return "mailto"
        if href.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".bmp")):
            return "image"
        if href.lower().endswith((".pkg", ".zip", ".sit", ".txt", ".pdf")):
            return "download"
        if href.startswith("#"):
            return "page"
        return "page"

    def next_block_id(self) -> str:
        self.block_counter += 1
        return f"b{self.block_counter}"

    def build_document(self) -> dict[str, Any]:
        while self.block_stack:
            self.handle_endtag(self.block_stack[-1].tag)
        title = normalize_text("".join(self.title_chunks)) or Path(self.source_url).name or "Untitled"
        warnings = list(dict.fromkeys(self.warnings))
        selected = choose_image(self.image_candidates, warnings)
        if self.fetch_mode == "helper": self.metadata["imageCandidates"] = self.image_candidates
        alternatives = []
        if selected and selected.get('width') and selected.get('height'):
            from oboe_limits import IMAGE_ALTERNATIVES
            area = selected['width'] * selected['height']
            primary_order = next(c['order'] for c in self.image_candidates
                                 if c['src'] == selected['src'] and c.get('width') == selected['width'] and c.get('height') == selected['height'])
            for candidate in self.image_candidates:
                if candidate['order'] != primary_order and (candidate.get('width') or 0)>1 and (candidate.get('height') or 0)>1:
                    alternatives.append(choose_image([candidate], []))
                    if len(alternatives) == IMAGE_ALTERNATIVES: break
        result = {
            "version": 1,
            "sourceURL": self.source_url,
            "canonicalURL": self.source_url,
            "fetchMode": self.fetch_mode,
            "status": "ok",
            "title": title,
            "blocks": self.blocks,
            "links": self.links,
            "forms": self.forms,
            "selectedImage": selected,
            "metadata": self.metadata,
            "warnings": warnings,
        }
        if alternatives: result["alternateImages"] = alternatives
        return result


def reduce_html_file(input_path: Path, source_url: str | None = None) -> dict[str, Any]:
    fixtures_root = Path("fixtures/sites")
    if source_url is None:
        if fixtures_root.exists() and input_path.resolve().is_relative_to(fixtures_root.resolve()):
            source_url = infer_fixture_url(input_path, fixtures_root)
        else:
            source_url = input_path.resolve().as_uri()

    parser = NewtonIRParser(source_url=source_url)
    parser.feed(input_path.read_text(encoding="utf-8"))
    parser.close()
    return parser.build_document()


def write_json(output_path: Path, document: dict[str, Any]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def reduce_path(input_path: Path, output_dir: Path | None = None) -> list[Path]:
    written_files: list[Path] = []
    if input_path.is_file():
        document = reduce_html_file(input_path)
        if output_dir is None:
            print(json.dumps(document, indent=2))
            return written_files
        output_path = output_dir / f"{input_path.stem}.json"
        write_json(output_path, document)
        written_files.append(output_path)
        return written_files

    for html_path in sorted(input_path.rglob("*.html")):
        document = reduce_html_file(html_path)
        if output_dir is None:
            print(f"== {html_path} ==")
            print(json.dumps(document, indent=2))
            continue
        relative = html_path.relative_to(input_path).with_suffix(".json")
        output_path = output_dir / relative
        write_json(output_path, document)
        written_files.append(output_path)
    return written_files


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reduce fixture HTML into Newton Document IR JSON.")
    parser.add_argument("input", type=Path, help="HTML file or directory to reduce")
    parser.add_argument("--output-dir", type=Path, help="Directory for reduced JSON output")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    written_files = reduce_path(args.input, output_dir=args.output_dir)
    if args.output_dir is not None:
        print(f"Wrote {len(written_files)} reduced document(s) to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
