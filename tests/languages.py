# Every text of the pages has a translation in each language of web/languages.js, naming the same
# {keys}: the literals of t(...) and tParts(...) in the scripts, and the text, title, description,
# placeholders, labels and alternative text of the HTML (but what is in translate="no"). Run by make test and
# tests/browser.py; prints what is missing.
import html.parser
import json
import os
import re
import sys

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
ATTRIBUTES = ("placeholder", "title", "aria-label", "alt")


# The translations by language, from the object literal after `const translations =`; it is JSON
# but for lines that are comments. A text given twice is a mistake: the second would win.
def translations():
    text = open(os.path.join(WEB, "languages.js")).read()
    body = text[text.index("{", text.index("const translations")):text.rindex("}") + 1]
    return json.loads("\n".join(l for l in body.splitlines() if not l.strip().startswith("//")), object_pairs_hook=once)


def once(pairs):
    keys = [k for k, _ in pairs]
    twice = sorted({k for k in keys if keys.count(k) > 1})
    if twice:
        raise ValueError("given twice: %r" % twice)
    return dict(pairs)


class Texts(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = set()
        self.kept = None  # [tag, depth] inside translate="no"

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.kept:
            self.kept[1] += tag == self.kept[0]
            return
        if attrs.get("translate") == "no":
            self.kept = [tag, 1]
            return
        self.found |= {attrs[a] for a in ATTRIBUTES if attrs.get(a)}
        if tag == "meta" and attrs.get("name") == "description":
            self.found.add(attrs["content"])

    def handle_endtag(self, tag):
        if self.kept and tag == self.kept[0]:
            self.kept[1] -= 1
            if self.kept[1] == 0:
                self.kept = None

    def handle_data(self, data):
        if not self.kept and re.search("[A-Za-z]", data):
            self.found.add(data.strip())


def needed():
    keys = set()
    for name in os.listdir(WEB):
        text = open(os.path.join(WEB, name)).read() if name.endswith((".js", ".html")) else ""
        if name.endswith(".js") and name != "languages.js":
            keys |= {json.loads('"%s"' % m) for m in re.findall(r'\b(?:t|tParts)\(\s*"((?:[^"\\]|\\.)*)"', text)}
        elif name.endswith(".html"):
            parser = Texts()
            parser.feed(text)
            keys |= parser.found
    return keys


def problems():
    found = []
    keys = needed()
    for language, words in translations().items():
        found += ["%s: no translation of %r" % (language, k) for k in sorted(keys - words.keys())]
        found += ["%s: %r and %r name different {keys}" % (language, k, v) for k, v in words.items()
                  if sorted(re.findall(r"\{\w+\}", k)) != sorted(re.findall(r"\{\w+\}", v))]
    return found


if __name__ == "__main__":
    missing = problems()
    print("\n".join(missing) or "every text of the pages has its translations")
    sys.exit(1 if missing else 0)
