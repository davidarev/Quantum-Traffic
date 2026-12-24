"""La web está en dos idiomas: que no se descuadren los textos ni los dos HTML."""

import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

WEB = Path(__file__).parents[1] / "web"
PAGES = {"es": WEB / "index.html", "en": WEB / "en" / "index.html"}

# Forma de un diccionario: claves, tipos, largo de las listas y número de argumentos de las funciones.
SHAPE_JS = """
import { readFileSync } from 'node:fs';
const shape = (v) =>
  typeof v === 'function' ? `function/${v.length}`
  : Array.isArray(v) ? v.map(shape)
  : typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, shape(v[k])]))
  : typeof v;
const [path] = process.argv.slice(1);
const source = 'data:text/javascript,' + encodeURIComponent(readFileSync(path, 'utf8'));
console.log(JSON.stringify(shape((await import(source)).default)));
"""


class Page(HTMLParser):
    """Etiquetas e identificadores en orden, sin el selector de idioma (su bandera cambia)."""

    def __init__(self, path: Path):
        super().__init__()
        self.tags, self.refs, self.switch = [], [], False
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id") == "lang-switch":
            self.switch = True
        if not self.switch:
            self.tags.append((tag, attrs.get("id"), attrs.get("class"), attrs.get("value")))
        ref = attrs.get("src") or (attrs.get("href") if tag == "link" else None)
        if ref and not ref.startswith(("http", "data:")):
            self.refs.append(ref)

    def handle_endtag(self, tag):
        if tag == "a":
            self.switch = False


@pytest.mark.skipif(shutil.which("node") is None, reason="necesita node")
def test_dictionaries_have_the_same_shape():
    def shape(lang):
        args = ["node", "--input-type=module", "-e", SHAPE_JS, str(WEB / "js" / f"ui.{lang}.js")]
        return json.loads(subprocess.run(args, capture_output=True, text=True, check=True).stdout)

    assert shape("es") == shape("en")


def test_pages_have_the_same_structure():
    assert Page(PAGES["es"]).tags == Page(PAGES["en"]).tags


@pytest.mark.parametrize("lang", PAGES)
def test_local_references_exist(lang):
    page = PAGES[lang]
    missing = [ref for ref in Page(page).refs if not (page.parent / ref).is_file()]
    assert not missing
