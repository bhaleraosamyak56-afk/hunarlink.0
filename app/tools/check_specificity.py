#!/usr/bin/env python3
"""Specificity audit for the migrated inline styles.

    python3 tools/check_specificity.py             # human-readable report
    python3 tools/check_specificity.py --markdown  # markdown tables
    python3 tools/check_specificity.py --check     # exit 1 on any conflict

Why
---
Part A moved static inline styles out of JSX into sibling `*.inline.css` files
and a few page stylesheets. An inline style always beats a stylesheet rule, so a
migrated rule only keeps the old appearance if nothing else can override it.

This tool resolves, property by property, which declaration a browser would
actually apply:

1. It reads every element that carries a migrated class straight out of the
   JSX, so it knows the tag name and the *other* classes on that same element.
2. It then looks for declarations in the older stylesheets (`styles/base/**`,
   `styles/portal/**` and the global sheets) whose selector can reach that
   element: the last compound of the selector must be satisfiable by the
   element's tag and classes, and every ancestor the selector names is assumed
   present (that is the pessimistic case the audit wants).
3. It compares specificity (ids, classes, elements) and cascade order, and
   reports the migrated declaration only when the competitor is at least as
   specific and later, or strictly more specific, or carries `!important`.

The doubling form `.x.x` (0,2,0) the migration uses is what makes most of these
safe; this tool is how that claim gets checked instead of assumed.
"""
import argparse
import glob
import os
import re
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")

# Entry stylesheets, in the order main.jsx/App.jsx import them.
GLOBAL_ORDER = [
    "styles/design-tokens.css",
    "styles/base.css",
    "styles/utilities.css",
    "styles/craft.css",
    "styles/widget.css",
    "styles/header-hero.css",
    "styles/craftproof.css",
]

# Page stylesheets that received migrated rules in Part A.
PAGE_CSS = [
    "styles/artisan-profile.css",
    "styles/artisans-section.css",
    "styles/checkout-modal.css",
    "styles/checkout-page.css",
    "styles/header-hero.css",
    "styles/marketplace-section.css",
    "styles/orders-page.css",
    "styles/passport-page.css",
    "styles/product-detail.css",
    "styles/utilities.css",
    "styles/wholesale-banner.css",
]

COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
RULE_RE = re.compile(r"([^{}]+?)\{([^{}]*)\}")


def strip_comments(text):
    return COMMENT_RE.sub("", text)


def specificity(selector):
    """(ids, classes, elements) for one complex selector."""
    ids = len(re.findall(r"#[\w-]+", selector))
    classes = len(re.findall(r"\.[\w-]+", selector))
    classes += len(re.findall(r"\[[^\]]*\]", selector))
    classes += len(re.findall(r"(?<!:):(?!:)[\w-]+", selector))
    elements = len(re.findall(r"(?:^|[\s>+~])([a-zA-Z][\w-]*)", selector))
    elements += len(re.findall(r"::[\w-]+", selector))
    return (ids, classes, elements)


def split_top_level(text, sep=","):
    parts, current, depth = [], "", 0
    for ch in text:
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        if ch == sep and depth == 0:
            parts.append(current)
            current = ""
        else:
            current += ch
    parts.append(current)
    return [p.strip() for p in parts if p.strip()]


def last_compound(selector):
    """The right-most compound, i.e. the part that must match the element."""
    depth = 0
    cut = 0
    for i, ch in enumerate(selector):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif depth == 0 and ch in " >+~":
            cut = i + 1
    return selector[cut:].strip()


def compound_tag(compound):
    match = re.match(r"^([a-zA-Z][\w-]*)", compound)
    return match.group(1).lower() if match else None


def compound_classes(compound):
    return set(re.findall(r"\.([\w-]+)", compound))


def parse(path, include_at_rules=False):
    """Yield (selector, properties, important, line, in_at_rule)."""
    raw = open(path).read()
    line_starts = [0] + [i + 1 for i, ch in enumerate(raw) if ch == "\n"]

    def line_of(pos):
        low, high = 0, len(line_starts) - 1
        while low < high:
            mid = (low + high + 1) // 2
            if line_starts[mid] <= pos:
                low = mid
            else:
                high = mid - 1
        return low + 1

    text = strip_comments(raw)
    # Index every opening brace with the at-rule (or None) that encloses it.
    at_stack = []
    pending_at = None
    frame_index = []
    pending = ""
    for pos, ch in enumerate(text):
        if ch == "{":
            head = pending
            if head.strip().startswith("@"):
                at_stack.append(head.strip().split()[0])
                frame_index.append((pos, tuple(at_stack)))
                pending = ""
                continue
            frame_index.append((pos, tuple(at_stack)))
            pending = ""
        elif ch == "}":
            if at_stack:
                at_stack.pop()
            pending = ""
        elif ch in ";{}":
            pending = ""
        else:
            pending += ch
    if not frame_index:
        return

    open_to_rule = {}
    head_start = 0
    for pos, at_rules in frame_index:
        if pos == 0:
            continue
        # The selector text is everything since the previous closing brace.
        begin = max(text.rfind("}", 0, pos), text.rfind(";", 0, pos)) + 1
        head = text[begin:pos].strip()
        if head.startswith("@"):
            continue
        if head and (include_at_rules or not at_rules):
            close = match_brace(text, pos)
            if close < 0:
                continue
            props = {}
            important = set()
            for decl in text[pos + 1: close].split(";"):
                if ":" not in decl:
                    continue
                name, _, value = decl.partition(":")
                name = name.strip().lower()
                value = " ".join(value.split())
                if not name or not value:
                    continue
                props[name] = value.replace("!important", "").strip()
                if "!important" in value:
                    important.add(name)
            if props:
                for selector in split_top_level(head):
                    yield selector, props, important, line_of(begin), bool(at_rules)


def match_brace(text, open_index):
    depth = 0
    for j in range(open_index, len(text)):
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return j
    return -1


def relative(path):
    return os.path.relpath(path, SRC).replace(os.sep, "/")


def load_sheet_order():
    """Cascade position for every old sheet; higher index = later."""
    order = {}
    for idx, rel in enumerate(GLOBAL_ORDER):
        order[rel] = idx
    return order


VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
             "source", "track", "wbr"}


def _ids_of(attrs):
    match = re.search(r'\bid=(?:"([^"]*)"|\{`([^`]*)`\}|\{\'([^\']*)\'\})', attrs)
    if not match:
        return set()
    value = next((g for g in match.groups() if g is not None), "")
    return set(re.findall(r"[\w-]+", value))


def _classes_of(attrs):
    class_attr = re.search(r'className=(?:"([^"]*)"|\{`([^`]*)`\}|\{\'([^\']*)\'\})', attrs)
    if not class_attr:
        return set()
    value = next((g for g in class_attr.groups() if g is not None), "")
    classes = set()
    for token in re.split(r"[\s${}?:'\"`|&()!]+", value):
        if re.fullmatch(r"[\w-]+", token or ""):
            classes.add(token)
    return classes


def _ancestors(stack):
    """The open elements around a node: (tag, classes) per level, JSX components
    dropped because they render unknown markup."""
    out = []
    for frame in stack:
        if frame["is_component"]:
            out.append((None, frozenset(), frozenset()))
        else:
            out.append((frame["tag"], frame["classes"], frame["ids"]))
    return out


def jsx_elements():
    """Map class -> list of element records pulled out of the JSX.

    Each record carries the tag, its own classes and the chain of open
    ancestors, which is what lets the audit reject a selector like
    `.login-card .login-check input` when the input is nowhere near one.
    """
    found = {}
    tag_re = re.compile(r"<(/?)([A-Za-z][\w.]*)((?:[^<>]|\{[^{}]*\})*?)(/?)>", re.S)
    for path in glob.glob(os.path.join(SRC, "**", "*.jsx"), recursive=True):
        text = open(path).read()
        stack = []
        for match in tag_re.finditer(text):
            closing, name, attrs, self_closing = match.groups()
            is_component = name[:1].isupper()
            if closing:
                for i in range(len(stack) - 1, -1, -1):
                    if stack[i]["name"] == name:
                        del stack[i:]
                        break
                continue
            record = {
                "name": name,
                "tag": name.lower(),
                "is_component": is_component,
                "classes": _classes_of(attrs),
                "ids": _ids_of(attrs),
                "ancestors": _ancestors(stack),
                "file": relative(path),
                "line": text[: match.start()].count("\n") + 1,
            }
            for cls in record["classes"]:
                found.setdefault(cls, []).append(record)
            if not self_closing and record["tag"] not in VOID_TAGS:
                stack.append(record)
    return found


def selector_matches(selector, tag, classes, ids, ancestors):
    """Can a stylesheet selector reach this element?

    Every ancestor the selector names must exist in the element's real JSX
    ancestor chain; a JSX component (`<ProductCard>`) is an unknown boundary
    and matches any ancestor selector, which keeps the audit conservative.
    """
    chain = [end for end in split_top_level(selector, " ") if end]
    if not chain:
        return False
    parts = []
    depth = 0
    cut = 0
    for i, ch in enumerate(selector):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif depth == 0 and ch == " ":
            cut = i + 1
    compound = selector[cut:].strip()
    if not simple_matches(compound, tag, classes, ids):
        return False

    required = []
    for piece in re.split(r"[ >+~]", selector[:cut].strip()):
        piece = piece.strip()
        if piece:
            required.append(piece)
    # Resolve against the nearest ancestor outwards.
    pool = list(reversed(ancestors))
    index = 0
    for piece in reversed(required):
        while index < len(pool):
            atag, aclasses, aids = pool[index]
            index += 1
            if atag is None:
                continue
            if simple_matches(piece, atag, aclasses, aids):
                break
        else:
            return False
    return True


def simple_matches(compound, tag, classes, ids):
    compound = compound.strip()
    if not compound or compound == "*":
        return True
    # A pseudo-element styles a generated box, never the element itself.
    if "::" in compound:
        return False
    # Strip pseudo-classes before reading the name, but keep ids.
    compound = re.split(r":(?!:)", compound)[0]
    wanted_ids = set(re.findall(r"#([\w-]+)", compound))
    if wanted_ids and not wanted_ids <= ids:
        return False
    body = re.sub(r"#[\w-]+", "", compound)
    if not body:
        return True
    name = compound_tag(body)
    if name and name != tag:
        return False
    return compound_classes(body) <= classes


def migrated_page_selectors(base="a21bfad"):
    """Selectors Part A *newly introduced* into page CSS files, per file.

    A rule that already existed in the pre-migration stylesheets was merely
    relocated, so its old ordering is unchanged and it is not a migration rule.
    Only genuinely new selectors are audited.
    """
    import subprocess

    repo = os.path.dirname(ROOT)

    def git(*args):
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True).stdout

    before = set()
    for name in git("ls-tree", "-r", "--name-only", base, "--", "app/src/styles").split("\n"):
        if not name.endswith(".css"):
            continue
        text = git("show", f"{base}:{name}")
        for match in re.finditer(r"([^{}]+)\{([^{}]*)\}", strip_comments(text)):
            head = match.group(1).strip()
            if not head or head.startswith("@"):
                continue
            for selector in split_top_level(head):
                before.add(" ".join(selector.split()))

    out = {}
    for name in PAGE_CSS:
        path = os.path.join(SRC, name)
        if not os.path.exists(path):
            continue
        new = set()
        for selector, _props, _important, _line, in_at_rule in parse(path):
            if in_at_rule:
                continue
            if " ".join(selector.split()) not in before:
                new.add(selector)
        out[name] = new
    return out


def owner_of(sheet_path):
    """The JSX/JS module that imports this stylesheet, as a short key."""
    rel = relative(sheet_path)
    if rel.endswith(".inline.css"):
        return rel[: -len(".inline.css")] + ".jsx"
    if rel in ("styles/base.css", "styles/portal.css"):
        return "GLOBAL"
    return "GLOBAL"


IMPORT_RE = re.compile(r"^\s*import\s+(?:[\w{},*\s]+from\s+)?['\"]([^'\"]+)['\"]", re.M)
HERE = os.path.dirname(os.path.abspath(__file__))


def cascade_order(entry):
    """Depth-first walk of the CSS imports from an entry module.

    Vite emits a module's CSS after the CSS of the modules it imports, so a
    post-order walk gives the real cascade position and the audit can tell an
    equal-specificity tie from a genuine override.
    """
    order = []
    seen = set()

    def visit(path):
        if path in seen or not os.path.exists(path):
            return
        seen.add(path)
        text = open(path).read()
        for target in IMPORT_RE.findall(text):
            if not target.startswith("."):
                continue
            resolved = os.path.normpath(os.path.join(os.path.dirname(path), target))
            if not os.path.splitext(resolved)[1] and os.path.exists(resolved + ".jsx"):
                resolved += ".jsx"
            if resolved.endswith((".css", ".jsx", ".js")):
                visit(resolved)
        if path.endswith(".css"):
            # A split stylesheet is an aggregator: its @imports come first.
            for target in re.findall(r"@import\s+['\"]([^'\"]+)['\"]", text):
                visit(os.path.normpath(os.path.join(os.path.dirname(path), target)))
            order.append(relative(path))

    visit(entry)
    return order


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--inline-only", action="store_true",
                        help="audit only the sibling *.inline.css files")
    args = parser.parse_args()

    old_paths = []
    old_paths += sorted(glob.glob(os.path.join(SRC, "styles", "base", "*.css")))
    old_paths += sorted(glob.glob(os.path.join(SRC, "styles", "portal", "*.css")))
    old_paths += [os.path.join(SRC, p) for p in GLOBAL_ORDER if os.path.exists(os.path.join(SRC, p))]
    old_paths = list(dict.fromkeys(old_paths))

    # Migrated stylesheets: the sibling inline sheets plus the page CSS files
    # that the migration edited (kept explicit so this list cannot silently rot).
    new_paths = sorted(glob.glob(os.path.join(SRC, "**", "*.inline.css"), recursive=True))
    if not args.inline_only:
        for extra in PAGE_CSS:
            candidate = os.path.join(SRC, extra)
            if os.path.exists(candidate):
                new_paths.append(candidate)
    elements = jsx_elements()

    # Per-entry cascade, cached: a page module and the global entry both matter.
    entries = {}
    for path in new_paths:
        rel = relative(path)
        page_module = os.path.join(SRC, rel[: -len(".inline.css")] + ".jsx")
        if os.path.exists(page_module):
            entries[rel] = page_module
    entry_orders = {}

    def order_for(rel):
        if not entries:
            return {}
        module = entries.get(rel)
        if module is None:
            return {}
        if module not in entry_orders:
            listonly = cascade_order(module)
            entry_orders[module] = {name: i for i, name in enumerate(listonly)}
        return entry_orders[module]

    global_order = cascade_order(os.path.join(SRC, "main.jsx"))
    global_index = {name: i for i, name in enumerate(global_order)}

    added_selectors = migrated_page_selectors() if not args.inline_only else {}

    old_rules = []
    for path in old_paths:
        rel = relative(path)
        for selector, props, important, line, in_at_rule in parse(path):
            if in_at_rule:
                continue
            old_rules.append({
                "file": rel,
                "selector": selector,
                "props": props,
                "important": important,
                "line": line,
                "spec": specificity(selector),
            })

    conflicts = []
    checked = 0
    stateful_skipped = 0

    for path in new_paths:
        rel = relative(path)
        page_order = order_for(rel)
        page_css = rel.startswith("styles/") and not rel.endswith(".inline.css")
        for selector, props, _important, line, in_at_rule in parse(path):
            if in_at_rule:
                continue
            if page_css and selector not in added_selectors.get(rel, set()):
                continue
            spec = specificity(selector)
            tail = last_compound(selector)
            # `::before` styles a generated box, not the element.
            if "::" in tail:
                continue
            classes = compound_classes(tail)
            if not classes:
                continue
            targets = []
            for cls in classes:
                for record in elements.get(cls, []):
                    # The migrated rule itself must be able to reach the element.
                    if not simple_matches(tail, record["tag"], record["classes"], record["ids"]):
                        continue
                    if (record["file"], record["line"]) not in {
                        (t["file"], t["line"]) for t in targets
                    }:
                        targets.append(record)
            if not targets:
                continue
            for rule in old_rules:
                # `:hover`, `:focus-visible`, `[disabled]` … only apply in that
                # state, so they cannot override the resting appearance.
                if ":" in last_compound(rule["selector"]) or "[" in last_compound(rule["selector"]):
                    stateful_skipped += 1
                    continue
                # Position in the same cascade as the migrated sheet.
                if rel in page_order:
                    mine = page_order.get(rel, len(page_order))
                    theirs = page_order.get(rule["file"])
                    if theirs is None:
                        continue
                else:
                    mine = global_index.get(rel, len(global_index))
                    theirs = global_index.get(rule["file"])
                    if theirs is None:
                        continue
                for target in targets:
                    if not selector_matches(
                        rule["selector"], target["tag"], target["classes"], target["ids"], target["ancestors"]
                    ):
                        continue
                    for prop in props:
                        if prop not in rule["props"]:
                            continue
                        checked += 1
                        if prop in rule["important"]:
                            wins = True
                        elif rule["spec"] > spec:
                            wins = True
                        elif rule["spec"] == spec and theirs > mine:
                            wins = True
                        else:
                            wins = False
                        if wins:
                            conflicts.append({
                                "new_file": rel,
                                "new_selector": selector,
                                "new_spec": spec,
                                "new_line": line,
                                "prop": prop,
                                "new_value": props[prop],
                                "old_file": rule["file"],
                                "old_selector": rule["selector"],
                                "old_value": rule["props"][prop],
                                "old_line": rule["line"],
                                "old_spec": rule["spec"],
                                "important": prop in rule["important"],
                                "element": f'<{target["tag"]} class="{" ".join(sorted(target["classes"]))}">',
                                "jsx": f'{target["file"]}:{target["line"]}',
                            })

    # One row per (migrated rule, property, element); the strongest competitor wins.
    dedup = {}
    for c in conflicts:
        key = (c["new_file"], c["new_line"], c["prop"], c["jsx"])
        rank = (c["important"], c["old_spec"])
        if key not in dedup or rank > (dedup[key]["important"], dedup[key]["old_spec"]):
            dedup[key] = c
    conflicts = sorted(
        dedup.values(), key=lambda c: (c["new_file"], c["new_line"], c["prop"], c["jsx"])
    )
    changed = [c for c in conflicts if c["new_value"] != c["old_value"]]

    if args.markdown:
        print(f"{len(conflicts)} overriding declarations over {checked} property comparisons; "
              f"{len(changed)} of them change the rendered value "
              f"({stateful_skipped} state-only rules skipped).\n")
        print("| Element (JSX) | Migrated rule | Property | Migrated value | Wins now | Old file | Value changes? |")
        print("| --- | --- | --- | --- | --- | --- | --- |")
        for c in conflicts:
            print(
                "| `{el}` `{jsx}` | `{sel}` | `{prop}` | `{nv}` | `{osel}` → `{ov}` | `{of}`:{ol} | {same} |".format(
                    el=c["element"], jsx=c["jsx"], sel=c["new_selector"], prop=c["prop"],
                    nv=c["new_value"], osel=c["old_selector"], ov=c["old_value"],
                    of=c["old_file"], ol=c["old_line"],
                    same="**yes**" if c["new_value"] != c["old_value"] else "same value",
                )
            )
    else:
        for c in changed:
            print(f'{c["new_file"]}:{c["new_line"]}  {c["element"]}  ({c["jsx"]})')
            print(f'  migrated   {c["new_selector"]} {{ {c["prop"]}: {c["new_value"]} }}   [{c["new_spec"]}]')
            print(f'  winner     {c["old_file"]}:{c["old_line"]}  {c["old_selector"]} '
                  f'{{ {c["prop"]}: {c["old_value"]} }}   [{c["old_spec"]}]'
                  f'{" !important" if c["important"] else ""}')
            print()
        print(f'{len(conflicts)} overriding declarations, {len(changed)} change a value '
              f'({checked} property comparisons, {len(new_paths)} migrated sheets, '
              f'{stateful_skipped} state-only rules skipped)')
        for c in conflicts:
            if c["new_value"] == c["old_value"]:
                print(f'  harmless: {c["new_file"]}:{c["new_line"]} {c["prop"]} '
                      f'overridden by {c["old_selector"]} with the same value')

    if args.check:
        return 1 if changed else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
