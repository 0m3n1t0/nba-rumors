"""robots.txt (D124; his decisions 2026-12-23): the one rule for the research's reader, its searches and the live check.
RFC 9309; what a file that cannot be read means, source_reader._rules says. No network, no file, nothing printed: this module only
answers whether a program with this name may ask for this address. It has no list of exceptions, on purpose.

An address is compared in the very form in which it is sent (address()), so what was allowed and what is asked for
cannot differ. A rule forbids what it matches and nothing else.
"""
from __future__ import annotations

import re

from urllib3.exceptions import LocationParseError
from urllib3.util import parse_url

TOKEN = "nbarumorspipeline"          # our name in a robots.txt, in small letters
PORTS = {"http": 80, "https": 443}
PLAIN = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")       # unreserved, RFC 3986
SAME = PLAIN | frozenset(":@!'()+,;=&[]")          # written plainly or as %XX, a rule means the same (RFC 9309, 2.2.2)
ESCAPED = re.compile(r"%([0-9A-Fa-f]{2})")


def _plainly(text: str, letters: frozenset) -> str:
    def one(m):
        c = chr(int(m.group(1), 16))
        return c if c in letters else m.group(0).upper()
    return ESCAPED.sub(one, text)


def address(url: str) -> str | None:
    """The address as it goes out: the host in small letters, %77 as w, no /./ and /../, no part after #, no name and
    password. None = not a web address."""
    try:
        p = parse_url(url.strip())
        if p.scheme not in PORTS or not p.host or len(p.host) > 254:          # the longest name there can be (RFC 1035), with its last dot
            return None
        base = f"{p.scheme}://{p.host}" + (f":{p.port}" if p.port not in (None, PORTS[p.scheme]) else "")
        # the library drops /../ only when it is written plainly, so it is asked again after that
        return base + parse_url(base + _plainly(p.request_uri, PLAIN)).request_uri
    except (LocationParseError, ValueError):
        return None


def origin(url: str) -> str:
    """Scheme, host and port of an address() form: each such three has a robots.txt of its own."""
    return "/".join(url.split("/", 3)[:3])


def read(body: bytes, whole: bool = True, who: str = TOKEN) -> dict[str, list[tuple[bool, str]]] | None:
    """{`who` or "*": its rules}, or None: it is a web page, not such a file. Where `who` is named, the rules for * are not for it
    (allows) and are left out like those for other programs: a small file that gives a thousand rules to a thousand names
    would otherwise fill the memory. A line that
    says nothing known is passed over, and so is a rule before the first name (RFC 9309, 2.3.1.5). Octets that are
    no UTF-8 stay what they are and are compared as %XX (2.2.2). whole=False: the file was cut, so its last line may be a
    piece ("Disallow: /" of "Disallow: /private") and is no rule."""
    wide = body[:2] in (b"\xff\xfe", b"\xfe\xff")                   # the standard asks for UTF-8 and lets a reader help itself
    text = body.decode("utf-16", "replace") if wide else body.decode("utf-8-sig", "surrogateescape")
    groups, names, open_, named = {}, set(), False, False
    rows = re.split(r"\r\n|\r|\n", text)
    for raw in rows if whole else rows[:-1]:
        key, colon, value = raw.split("#", 1)[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent" and colon:
            name = "*" if re.match(r"\*(\s|$)", value) else re.match(r"[A-Za-z_-]*", value).group().lower()
            names, open_, named = names if open_ else set(), True, True
            if name in (who, "*"):
                names.add(name)
                groups.setdefault(name, [])
        elif key in ("allow", "disallow") and colon:
            open_ = False
            for n in names:
                groups[n].append((key == "allow", value))
    if not named and text.lstrip().startswith("<"):
        return None                                # a web page in the place of the file
    return {who: groups[who]} if who in groups else groups


def _form(text: str, rule: bool) -> str:
    """One spelling for one meaning. In a rule * and a last $ are signs, in an address they are letters."""
    end = "$" if rule and text.endswith("$") else ""
    text = re.sub(r"%(?![0-9A-Fa-f]{2})", "%25", _plainly(text[:-1] if end else text, SAME))
    known = SAME | frozenset("/?%*" if rule else "/?%")
    return "".join(c if c in known else "".join(f"%{b:02X}" for b in c.encode("utf-8", "surrogateescape" if rule else "surrogatepass")) for c in text) + end


def _query(text: str) -> str:
    """After the first ? a / and a %2F are the same (the table in RFC 9309, 2.2.2); before it they are not."""
    path, mark, query = text.partition("?")
    return path + mark + query.replace("%2F", "/").replace("%3F", "?")


def _fits(rule: str, path: str) -> bool:
    """Does the rule match from the path's first letter. Every part is looked for once, from left to right: a rule of
    a thousand stars costs no more than its length."""
    end = rule.endswith("$")
    first, *rest = (rule[:-1] if end else rule).split("*")
    if not path.startswith(first):
        return False
    if not rest:
        return not end or path == first
    at = len(first)
    for part in rest[:-1]:
        at = path.find(part, at)
        if at < 0:
            return False
        at += len(part)
    return len(path) - len(rest[-1]) >= at and path.endswith(rest[-1]) if end else path.find(rest[-1], at) >= 0


def allows(groups: dict, url: str, token: str = TOKEN) -> bool:
    """May this program ask for this address() form: the groups with its name, else those for *; the longest rule
    wins, and Allow wins a tie. No rule that matches: nothing forbids it."""
    path = _form(url[len(origin(url)):], False)
    if path == "/robots.txt":
        return True
    best = (0, True)
    for allow, rule in groups.get(token, groups.get("*", [])):
        r = _form(rule, True)
        if _fits(r, path) or _fits(_query(r), _query(path)):          # an empty rule is as long as none: it changes nothing
            best = max(best, (len(r), allow))
    return best[1]
