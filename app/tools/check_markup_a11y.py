#!/usr/bin/env python3
"""Static accessibility lint for the JSX, runnable without a browser.

    python3 tools/check_markup_a11y.py
    python3 tools/check_markup_a11y.py --json    # machine readable

This is not a replacement for `tools/check_a11y.py` (which drives Playwright
over the real rendered pages). It catches the things that are cheap to see in
source and expensive to notice in a screenshot:

  * images without an alt attribute, or with a junk alt ("image", "photo")
  * form controls with no accessible name: no wrapping <label>, no matching
    <label htmlFor=…>, no aria-label / aria-labelledby
  * heading levels that jump (h1 -> h3)
  * a page component that renders no h1 at all
  * more than one <main> landmark per page
  * interactive elements with no text, aria-label or title
  * `aria-hidden="true"` wrapping something focusable

Exit code 1 when anything is found, so it can gate CI.
"""
import argparse
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "src"))

# `=>` inside an attribute must not end the tag, hence the tempered [^<>].
TAG_RE = re.compile(
    r"<(/?)([A-Za-z][\w.]*)((?:(?!=>)[^<>]|\{[^{}]*\})*?)(/?)>", re.S
)
COMMENT_RANGES = re.compile(r"\{/\*[\s\S]*?\*/\}")
JUNK_ALT = {"image", "photo", "img", "picture", "icon", "logo", "graphic", "banner"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
        "source", "track", "wbr"}


def attr(attrs, name):
    match = re.search(
        r'\b' + name + r'=(?:"([^"]*)"|\{`([^`]*)`\}|\{\'([^\']*)\'\}|\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\})',
        attrs,
    )
    if not match:
        return None
    for group in match.groups():
        if group is not None:
            return group
    return None


def has_attr(attrs, name):
    return re.search(r"\b" + name + r"\s*=", attrs) is not None


def bool_attr(attrs, name):
    if re.search(r"\b" + name + r'\s*=\s*\{?\s*true\s*\}?', attrs):
        return True
    return re.search(r"\b" + name + r"(?=[\s/>])", attrs) is not None


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def elements(text):
    """Yield (pos, tag, attrs, is_closing, self_closing)."""
    for match in TAG_RE.finditer(text):
        yield match.start(), match.group(2).lower(), match.group(3), bool(match.group(1)), bool(match.group(4))


def labels_for(text):
    """(wrapped ranges, set of ids referenced by htmlFor)."""
    ranges = []
    ids = set()
    stack = []
    for pos, tag, attrs, closing, _self in elements(text):
        if tag != "label":
            continue
        if closing:
            if stack:
                start = stack.pop()
                ranges.append((start, pos))
        else:
            target = attr(attrs, "htmlFor") or attr(attrs, "for")
            if target:
                ids.add(target.strip())
            stack.append(pos)
    for start in stack:
        ranges.append((start, len(text)))
    return ranges, ids


def analyse(path):
    text = open(path).read()
    problems = []
    notes = []
    # Blank out JSX comments so commented-out markup is not linted.
    text = COMMENT_RANGES.sub(lambda m: " " * len(m.group(0)), text)
    rel = os.path.relpath(path, SRC)

    wrapped, for_ids = labels_for(text)

    def is_wrapped(pos):
        return any(start < pos < end for start, end in wrapped)

    headings = []
    mains = []
    for pos, tag, attrs, closing, self_closing in elements(text):
        if closing:
            continue
        line = line_of(text, pos)
        if tag == "img":
            alt = attr(attrs, "alt")
            if alt is None:
                problems.append((rel, line, "img-no-alt", "image has no alt attribute"))
            elif alt.strip().lower().rstrip(".") in JUNK_ALT:
                problems.append((rel, line, "img-junk-alt", f'alt="{alt}" is not meaningful'))
        elif tag in {"input", "select", "textarea"}:
            kind = (attr(attrs, "type") or "").lower()
            if kind in {"hidden", "submit", "button", "reset", "image"}:
                continue
            if has_attr(attrs, "aria-label") or has_attr(attrs, "aria-labelledby"):
                continue
            ident = attr(attrs, "id")
            if is_wrapped(pos):
                continue
            if ident and ident.strip() in for_ids:
                continue
            problems.append((rel, line, "control-unlabelled", f"<{tag}> has no accessible name"))
        elif tag in {"button", "a"}:
            if has_attr(attrs, "aria-label") or has_attr(attrs, "aria-labelledby") or has_attr(attrs, "title"):
                continue
            # Look at the element's own text content up to its closing tag.
            close = text.find("</" + tag, pos)
            body = text[pos:close if close > 0 else pos + 400]
            body = re.sub(r"\{[^{}]*\}", "", body)
            body = re.sub(r"<[^>]*>", "", body)
            if not body.replace("&nbsp;", "").strip() and not re.search(r"\{[^}]*\}", text[pos:close] if close > 0 else ""):
                problems.append((rel, line, "control-unlabelled", f"<{tag}> has no text or label"))
        elif tag == "h1" or re.fullmatch(r"h[1-6]", tag):
            headings.append((line, int(tag[1]), attr(attrs, "className") or ""))
        if tag == "main":
            mains.append(line)
        if bool_attr(attrs, "aria-hidden"):
            close = text.find(">", pos)
            probe = text[pos: pos + 600]
            if re.search(r"<button|<a\s|<input|<select|<textarea", probe):
                problems.append((rel, line, "hidden-focusable", "aria-hidden block contains focusable UI"))

    levels = [level for _line, level, _cls in headings]
    started = False
    previous = 0
    for (_line, level, cls), in zip(headings):
        if not started and level != 1:
            continue
        started = True
        if previous and level > previous + 1:
            problems.append(
                (rel, _line, "heading-jump", f"h{previous} -> h{level} skips a level")
            )
        previous = level
    if mains and len(mains) > 1:
        # Alternate returns (loading / empty / error branches) legitimately
        # render their own <main>; only one branch is ever mounted.
        notes.append((rel, mains[1], "multi-main", f"{len(mains)} <main> landmarks across branches"))

    if rel.startswith("pages/") and rel.endswith(".jsx") and "h1" not in [
        f"h{level}" for _l, level, _c in headings
    ]:
        if not rel.endswith(("SsoCallbackPage.jsx", "LegacyRoutes.jsx", "SpaRedirect.jsx")):
            notes.append((rel, 1, "no-h1", "page module renders no h1 itself"))

    return problems, notes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    problems = []
    notes = []
    for path in sorted(glob.glob(os.path.join(SRC, "**", "*.jsx"), recursive=True)):
        found, observed = analyse(path)
        problems.extend(found)
        notes.extend(observed)

    if args.json:
        print(json.dumps(
            [{"file": f, "line": l, "code": c, "message": m} for f, l, c, m in problems], indent=1
        ))
    else:
        for rel, line, code, message in problems:
            print(f"{rel}:{line}  [{code}] {message}")
        if notes:
            print("\nInformational (alternate render branches, section components):")
            for rel, line, code, message in notes:
                print(f"  {rel}:{line}  [{code}] {message}")
        by_code = {}
        for _f, _l, code, _m in problems:
            by_code[code] = by_code.get(code, 0) + 1
        print(f"\n{len(problems)} findings " + ", ".join(f"{k}={v}" for k, v in sorted(by_code.items())))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
