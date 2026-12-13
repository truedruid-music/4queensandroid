"""A stand-in for lxml, used only when lxml is not installed.

The Android build no longer ships lxml. Its C code does not compile against
the Python 3.14 that python-for-android now uses ("no member named
'ma_version_tag' in 'PyDictObject'"), and the build stopped there.

The rules import ``from lxml import etree`` and use five calls: ``fromstring``,
``parse``, ``Element``, ``ElementTree`` and ``indent``. The standard module
``xml.etree.ElementTree`` has all five. It also has everything the rules ask of
an element: ``get``, ``find``, ``iter``, ``findall``, ``text``, ``tag``.

The one gap is ``.xpath()``. The rules use only a few simple patterns:

    //deck[@player_id='1' and @deck_id='3']
    //card
    card

``install()`` adds that method and registers an ``lxml.etree`` module that
points at the standard one. On a desktop with lxml present, nothing happens.
"""

from __future__ import annotations

import re
import sys
import types

installed = False

_PREDICATE = re.compile(r"\[(.*?)\]")
_EQUALS = re.compile(r"@([\w:.-]+)\s*=\s*(['\"])([^'\"]*)\2")


def _xpath(node, expression: str) -> list:
    """Run the small set of XPath expressions the rules use."""
    expression = (expression or "").strip()
    if not expression:
        return []

    search_all = expression.startswith("//") or expression.startswith(".//")
    body = expression[2:] if search_all else expression
    tag = _PREDICATE.sub("", body).strip()

    wanted = {}
    for block in _PREDICATE.findall(body):
        for name, _quote, value in _EQUALS.findall(block):
            wanted[name] = value

    if search_all:
        candidates = node.iter(tag) if tag else node.iter()
    else:
        candidates = node.findall(tag) if tag else list(node)
    return [item for item in candidates
            if all(item.get(name) == value for name, value in wanted.items())]


def _make_module(name: str, **members) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in members.items():
        setattr(module, key, value)
    return module


def install() -> bool:
    """Make ``lxml`` importable through the standard module. Returns True if used."""
    global installed

    if installed:
        return True
    try:
        import lxml.etree  # noqa: F401

        return False
    except Exception:
        pass

    # The C accelerator type cannot take a new method, so force the pure-Python
    # classes. Parsing the small deck and tag files stays fast enough.
    sys.modules.pop("xml.etree.ElementTree", None)
    sys.modules.pop("xml.etree", None)
    sys.modules["_elementtree"] = None

    import xml.etree.ElementTree as ET

    def xpath_element(self, expression):
        return _xpath(self, expression)

    def xpath_tree(self, expression):
        return _xpath(self.getroot(), expression)

    try:
        ET.Element.xpath = xpath_element
        ET.ElementTree.xpath = xpath_tree
    except (AttributeError, TypeError) as exc:  # pragma: no cover - safety net
        print(f"[xmlcompat] cannot add xpath: {exc}")
        return False

    etree = _make_module(
        "lxml.etree",
        fromstring=ET.fromstring,
        parse=ET.parse,
        Element=ET.Element,
        SubElement=ET.SubElement,
        ElementTree=ET.ElementTree,
        tostring=ET.tostring,
        indent=ET.indent,
        XMLParser=ET.XMLParser,
        QName=ET.QName,
        Comment=ET.Comment,
        ProcessingInstruction=ET.ProcessingInstruction,
    )
    package = _make_module("lxml", etree=etree)
    package.__path__ = []

    sys.modules["lxml"] = package
    sys.modules["lxml.etree"] = etree
    installed = True
    print("[xmlcompat] lxml is absent; using xml.etree.ElementTree")
    return True
