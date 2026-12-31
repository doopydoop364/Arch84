"""Pages for the browser on the calculator: any public web site, and nothing of the network this computer is in.

The address of a name is looked up here, has to be a public one, and the connection goes to exactly that address: a name that has another
address a moment later (DNS rebinding) or a redirect to 192.168.... gets nowhere. No cookies, no passwords, nothing is kept."""
import http.client
import ipaddress
import re
import socket
import ssl
import urllib.parse
import zlib

LIMIT = 1500000         # bytes of a page, unpacked
HOPS = 5                # redirects
AGENT = "Mozilla/5.0 (compatible; Arch84; TI-84 Evo) Lynx"


class Refused(Exception):
    pass


def address(host, port, lookup=socket.getaddrinfo, home=()):
    """a public address of that name; Refused when it has none, or one that is not public beside it. home: names and addresses at home
    that the owner allows (`web_home = 10.0.0.68 nas.lan` in ~/.config/arch84/bridge.conf)"""
    if host in home:
        return lookup(host, port, type=socket.SOCK_STREAM)[0][4][0]
    found = [r[4][0] for r in lookup(host, port, type=socket.SOCK_STREAM)]
    good = [a for a in found if public(a)]
    if not good or len(good) != len(found):
        raise Refused(host + " is not a public web site")
    return sorted(good, key=lambda a: ":" in a)[0]          # (IPv4 first)


def public(a):
    ip = ipaddress.ip_address(a.split("%")[0])
    if ip.version == 6:
        for inner in (ip.ipv4_mapped, ip.sixtofour, ip.teredo[1] if ip.teredo else None):
            if inner is not None:
                return False                                # (an IPv4 address in disguise)
        if ip in ipaddress.ip_network("64:ff9b::/96"):
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


class Pinned(http.client.HTTPSConnection):
    """to one address, but with the certificate of the name"""
    def __init__(self, ip, host, port, tls):
        super().__init__(host, port, timeout=20)
        self.ip, self.tls = ip, tls

    def connect(self):
        self.sock = socket.create_connection((self.ip, self.port), self.timeout)
        if self.tls:
            self.sock = ssl.create_default_context().wrap_socket(self.sock, server_hostname=self.host)


def unpacked(data, how):
    if how == "gzip" or how == "x-gzip":
        d = zlib.decompressobj(31)
    elif how == "deflate":
        d = zlib.decompressobj()
    else:
        return data
    out = d.decompress(data, LIMIT + 1)
    return out


def text(data, kind):
    """as UTF-8, whatever it was"""
    m = re.search(r"charset=[\"']?([\w.:-]+)", kind, re.I) or re.search(rb"<meta[^>]{0,200}?charset=[\"']?([\w.:-]+)", data[:4000], re.I)
    name = m.group(1) if m else "utf-8"
    name = name.decode("ascii") if isinstance(name, bytes) else name
    try:
        return data.decode(name, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


GONE = re.compile(r"<!--.*?-->|<(script|style|svg|noscript|template|math|iframe|select|video|audio|canvas)\b.*?</\1\s*>|<!DOCTYPE[^>]*>", re.I | re.S)
TAG = re.compile(r"<(/?)([a-zA-Z][\w-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>")
ATTR = re.compile(r"\s(href|alt|name|type|value|action|method|placeholder|role)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>\"']+)", re.I)
WITH = {"a": ("href",), "img": ("alt",), "input": ("name", "type", "value", "placeholder"), "form": ("action", "method")}
DROP = set("span b i em strong small u font abbr cite code sup sub time label wbr ins del kbd var samp mark q bdi bdo picture source link meta body html tbody thead tfoot col colgroup button".split())


def slim(s, site=""):
    """a page without what the text browser does not show: a Wikipedia page of 175 KB has some 30 then. The calculator could read the whole one too"""
    def tag(m):
        end, name, rest = m.group(1), m.group(2).lower(), m.group(3)
        if name in DROP:
            return ""
        if end:
            return "</" + name + ">"
        keep = "".join(" %s=%s" % (k.lower(), v) for k, v in ATTR.findall(rest) if k.lower() in WITH.get(name, ()))
        if name == "div" and re.search(r"\srole=[\"']?main", rest):
            name = "main"
        return "<" + name + keep + ">"
    s = GONE.sub("", s)
    s = re.sub(r'<div id="p-lang-btn".*?</ul>', "", s, flags=re.S)                        # Wikipedia: 120 languages before the article,
    s = re.sub(r'<nav[^>]*class="vector-toc-landmark".*?</nav>', "", s, flags=re.S)         # its contents twice,
    s = re.sub(r'<span class="mw-editsection">.*?</a>.*?</span></span>', "", s, flags=re.S)     # and [edit] behind each heading
    s = TAG.sub(tag, s)
    if site:                # links that stay on this site without its name: a long article has a thousand, and each lies in the calculator's memory
        s = re.sub(r"""(<a href=["'])""" + re.escape(site) + r"(?=/(?!/))", r"\1", s)
    parts = re.split(r"(<pre>.*?</pre>)", s, flags=re.S)
    return "".join(p if p.startswith("<pre>") else re.sub(r"\s+", " ", p) for p in parts)


def page(url, lookup=socket.getaddrinfo, connect=Pinned, home=()):
    """-> b"CODE ADDRESS\\nTYPE\\n" and the page. ADDRESS: where it was in the end"""
    for hop in range(HOPS + 1):
        u = urllib.parse.urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise Refused("only http and https")
        if u.username is not None or u.password is not None:
            raise Refused("no passwords in an address")
        port = u.port or (443 if u.scheme == "https" else 80)
        host = u.hostname.encode("idna").decode("ascii")
        if port not in (80, 443) and host not in home:
            raise Refused("only the ports 80 and 443")
        c = connect(address(host, port, lookup, home), host, port, u.scheme == "https")
        try:
            path = urllib.parse.quote(u.path or "/", safe="/%:@!$&'()*+,;=~-._") + ("?" + urllib.parse.quote(u.query, safe="/%:@!$&'()*+,;=~-._?") if u.query else "")
            c.request("GET", path, headers={"User-Agent": AGENT, "Accept": "text/html,text/plain,*/*;q=0.5", "Accept-Encoding": "gzip", "Accept-Language": "en"})
            r = c.getresponse()
            to = r.getheader("Location")
            if r.status in (301, 302, 303, 307, 308) and to:
                url = urllib.parse.urljoin(url, to)
                continue
            data = r.read(LIMIT + 1)
            if len(data) <= LIMIT:
                data = unpacked(data, (r.getheader("Content-Encoding") or "").lower())
            if len(data) > LIMIT:
                raise Refused("larger than %d KB" % (LIMIT // 1000))
            kind = r.getheader("Content-Type") or "text/html"
            if kind.split(";")[0].strip().lower().startswith("text/") or "xml" in kind or "json" in kind:
                data = text(data, kind)
                data = (slim(data, u.scheme + "://" + u.netloc) if "html" in kind else data).encode("utf-8")
            return ("%d %s\n%s\n" % (r.status, urllib.parse.urldefrag(url)[0], kind.split(";")[0].strip().lower())).encode("utf-8") + data
        finally:
            c.close()
    raise Refused("too many redirects")
