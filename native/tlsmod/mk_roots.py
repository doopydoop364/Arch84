#!/usr/bin/env python3
"""mk_roots.py [roots.pem] > roots.h: the trusted roots (their names and keys) as BearSSL wants them. Stops if one is not what its line "# sha256" says"""
import base64
import calendar
import hashlib
import os
import re
import sys

CURVES = {bytes.fromhex("2a8648ce3d030107"): 23, bytes.fromhex("2b81040022"): 24}
RSA, EC = bytes.fromhex("2a864886f70d010101"), bytes.fromhex("2a8648ce3d0201")


def parts(b):
    """what is in a DER list -> [(its kind, what is in it, all of it)]"""
    out = []
    while b:
        n, at = b[1], 2
        if n > 127:
            at += n & 127
            n = int.from_bytes(b[2:at], "big")
        assert len(b) >= at + n
        out.append((b[0], b[at:at + n], b[:at + n]))
        b = b[at + n:]
    return out


def c(name, b):
    return "static const unsigned char %s[] = {%s};\n" % (name, ", ".join(str(x) for x in b))


def main(path):
    with open(path) as f:
        text = f.read()
    y, m, d = map(int, re.search(r"^date (\d+)-(\d+)-(\d+)$", text, re.M).groups())
    print("/* made by mk_roots.py out of roots.pem */")
    print("#define ROOTS_TIME %du      /* no clock can be right that says it is earlier (two days less, for the time zones) */" % (calendar.timegm((y, m, d, 0, 0, 0)) - 2 * 86400))
    rows = []
    for i, (name, want, pem) in enumerate(re.findall(r"^# ([^\n]+)\n# sha256 ([0-9a-f]{64})\n-----BEGIN CERTIFICATE-----\n(.*?)-----END", text, re.M | re.S)):
        der = base64.b64decode(pem)
        assert hashlib.sha256(der).hexdigest() == want, name
        tbs = parts(parts(parts(der)[0][1])[0][1])
        assert tbs[0][0] == 0xA0            # (version 3 has its number first)
        issuer, subject, key = tbs[3][2], tbs[5][2], parts(tbs[6][1])
        assert issuer == subject, name + " is not a root"
        what, bits = parts(key[0][1]), key[1][1][1:]
        print("/* %s */" % name)
        print(c("dn%d" % i, subject), end="")
        if what[0][1] == RSA:
            n, e = (x[1].lstrip(b"\0") for x in parts(parts(bits)[0][1]))
            assert len(n) >= 256 and e == b"\1\0\1", name
            print(c("n%d" % i, n), end="")
            rows.append("    {{(unsigned char *)dn%d, sizeof dn%d}, BR_X509_TA_CA, {BR_KEYTYPE_RSA, {.rsa = {(unsigned char *)n%d, sizeof n%d, (unsigned char *)e65537, 3}}}}" % (i, i, i, i))
        else:
            assert what[0][1] == EC, name
            print(c("q%d" % i, bits), end="")
            rows.append("    {{(unsigned char *)dn%d, sizeof dn%d}, BR_X509_TA_CA, {BR_KEYTYPE_EC, {.ec = {%d, (unsigned char *)q%d, sizeof q%d}}}}" % (i, i, CURVES[what[1][1]], i, i))
    assert rows and len(rows) == text.count("BEGIN CERT")
    print("static const unsigned char e65537[] = {1, 0, 1};\nstatic const br_x509_trust_anchor roots[] = {\n%s\n};" % ",\n".join(rows))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "roots.pem"))
