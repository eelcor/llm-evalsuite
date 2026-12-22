#!/usr/bin/env python3
"""Lekcontrole: zoekt naar gegevens die niet in deze repository horen.

Twee lagen:
  1. Generiek (staat hieronder in de code): IP-adressen, e-mailadressen, persoonlijke
     paden (/home/<naam>, /Users/<naam>), sleutels en tokens, en bestanden die nooit
     getrackt mogen worden (.env, config.lokaal.json, sleutelbestanden).
  2. Eigen lijst (staat BUITEN de repo): namen, hosts, projecten en begrippen die jij niet
     wilt prijsgeven. Standaardpad: ~/.config/llm-evalsuite/verboden.txt, of LEKCONTROLE_LIJST.
     Een lijst in de repo zou zelf verraden wat verborgen moet blijven; daarom staat hij er niet in.
     Formaat: één term per regel (hoofdletterongevoelig, als los woord), "re:<regex>" voor een
     eigen patroon, "#" voor commentaar.

Gebruik:
  python3 lekcontrole/lekcontrole.py                 werkboom + git-historie (standaard)
  python3 lekcontrole/lekcontrole.py --staged        alleen wat klaarstaat voor de commit
  python3 lekcontrole/lekcontrole.py --bericht F     een commitbericht (commit-msg-hook)
  python3 lekcontrole/lekcontrole.py --pad DIR       een losse map (zonder git)

Ontbreekt de eigen lijst, dan draait alleen laag 1, met een waarschuwing. Zet
`git config lekcontrole.eisEigenLijst true` om dan te weigeren (exitcode 2).
Exitcode: 0 = schoon, 1 = treffers, 2 = kan niet controleren.
"""
import argparse
import ipaddress
import os
import re
import subprocess
import sys

# ---------------------------------------------------------------- laag 1: generiek

TOEGESTANE_IP = {"127.0.0.1", "0.0.0.0", "255.255.255.255"}
TOEGESTANE_NETTEN = [ipaddress.ip_network(n) for n in
                     ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]  # documentatiebereiken
TOEGESTANE_MAILDOMEINEN = ("example.org", "example.com", "example.net")
TOEGESTANE_MAILTLD = (".example", ".test", ".invalid", ".localhost")
TOEGESTANE_MAILADRESSEN = {"noreply@anthropic.com"}  # Co-Authored-By-regel in commitberichten

RE_IPV4 = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3})(?![\w.]*\d)")
RE_IPV6 = re.compile(r"(?<![\w:])((?:[0-9a-f]{1,4}:){2,7}:?[0-9a-f]{0,4}|::[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*)(?![\w:])", re.I)
RE_MAIL = re.compile(r"(?<![\w.+-])\w[\w.+-]*@([\w-]+(?:\.[\w-]+)+)")
RE_PAD = re.compile(r"(?:/home/(?!gebruiker\b|user\b|naam\b)[a-z_][\w.-]*|/Users/[\w.-]+|[A-Za-z]:\\\\?Users\\\\?[\w.-]+)")
SLEUTELS = [
    ("openai-achtige sleutel", re.compile(r"\bsk-(?:or-v1-|proj-|ant-)?[A-Za-z0-9_-]{20,}")),
    ("huggingface-token", re.compile(r"\bhf_[A-Za-z0-9]{20,}")),
    ("github-token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")),
    ("slack-token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("aws-sleutel", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("bearer-token", re.compile(r"Bearer\s+(?!\{|\$|<|sleutel|SLEUTEL|token|TOKEN|xxx)[A-Za-z0-9._~+/-]{24,}")),
    ("sleutel als tekst", re.compile(r"(?i)\b(?:api[_-]?key|secret|token|wachtwoord|password)\b\s*[:=]\s*['\"][A-Za-z0-9._~+/-]{16,}['\"]")),
]
VERBODEN_BESTANDEN = re.compile(r"(?:^|/)(?:\.env(?:\..*)?|config\.lokaal\.json|.*\.key|id_rsa.*|id_ed25519.*|.*\.pem)$")


def ip_toegestaan(s):
    try:
        ip = ipaddress.ip_address(s)
    except ValueError:
        return True  # geen echt IP (bv. versienummer met getallen > 255)
    if s in TOEGESTANE_IP:
        return True
    return any(ip in n for n in TOEGESTANE_NETTEN if ip.version == n.version)


def ipv6_echt(s):
    if s.count(":") < 2 or s in ("::", "::1"):
        return False
    if not re.search(r"[a-f]", s, re.I) and "::" not in s:
        return False  # tijden als 12:30:45 of 10:00:00:00
    try:
        ipaddress.IPv6Address(s)
        return True
    except ValueError:
        return False


def mail_toegestaan(adres, domein):
    d = domein.lower()
    if adres.lower() in TOEGESTANE_MAILADRESSEN:
        return True
    if d in TOEGESTANE_MAILDOMEINEN or any(d.endswith("." + x) for x in TOEGESTANE_MAILDOMEINEN):
        return True
    return d.endswith(TOEGESTANE_MAILTLD)


def maskeer(s):
    return s if len(s) <= 8 else s[:4] + "…" + s[-2:]


def generiek(tekst):
    """Geeft [(categorie, gevonden)] voor laag 1."""
    uit = []
    for m in RE_IPV4.finditer(tekst):
        if not ip_toegestaan(m.group(1)):
            uit.append(("ip-adres", m.group(1)))
    for m in RE_IPV6.finditer(tekst):
        if ipv6_echt(m.group(1)):
            uit.append(("ipv6-adres", m.group(1)))
    for m in RE_MAIL.finditer(tekst):
        if not mail_toegestaan(m.group(0), m.group(1)):
            uit.append(("e-mailadres", m.group(0)))
    for m in RE_PAD.finditer(tekst):
        uit.append(("persoonlijk pad", m.group(0)))
    for naam, rx in SLEUTELS:
        for m in rx.finditer(tekst):
            uit.append((naam, maskeer(m.group(0))))
    return uit


# ---------------------------------------------------------------- laag 2: eigen lijst

def lees_eigen_lijst(pad):
    patronen = []
    with open(pad, encoding="utf-8") as fh:
        for regel in fh:
            r = regel.strip()
            if not r or r.startswith("#"):
                continue
            if r.startswith("re:"):
                patronen.append((r, re.compile(r[3:], re.I)))
            else:
                patronen.append((r, re.compile(r"(?<![\w])" + re.escape(r) + r"(?![\w])", re.I)))
    return patronen


def eigen(tekst, patronen):
    uit = []
    for bron, rx in patronen:
        for m in rx.finditer(tekst):
            uit.append(("eigen lijst", m.group(0)))
    return uit


# ---------------------------------------------------------------- invoer

def git(*args, binair=False):
    p = subprocess.run(["git", *args], capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode(errors="replace").strip())
    return p.stdout if binair else p.stdout.decode("utf-8", errors="replace")


def als_tekst(data):
    """Tekst van een bestand. Binair: alleen leesbare reeksen van 6+ tekens (metadata, strings)."""
    if b"\x00" not in data[:8192]:
        return data.decode("utf-8", errors="replace")
    return "\n".join(m.group(0).decode("latin-1") for m in re.finditer(rb"[\x20-\x7e]{6,}", data))


def bronnen_werkboom():
    for pad in git("ls-files", "-co", "--exclude-standard", "-z").split("\0"):
        if pad and os.path.isfile(pad):
            with open(pad, "rb") as fh:
                yield pad, als_tekst(fh.read())


def bronnen_staged():
    for pad in git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0"):
        if pad:
            yield pad, als_tekst(git("show", ":" + pad, binair=True))


def bronnen_historie():
    try:
        git("rev-parse", "--verify", "HEAD")
    except RuntimeError:
        return  # nog geen commits
    yield "git-historie (auteurs en berichten)", git("log", "--all", "--format=%an <%ae>%n%cn <%ce>%n%B")
    # Zonder --text: binaire bestanden geven anders willekeurige 'treffers' in pixeldata. Binaire
    # bestanden zijn al bij elke commit gecontroleerd (staged, leesbare reeksen van 6+ tekens).
    yield "git-historie (inhoud)", git("log", "--all", "-p", "--format=commit %H")


def bronnen_pad(map_):
    for wortel, mappen, bestanden in os.walk(map_):
        mappen[:] = [m for m in mappen if m not in (".git", "__pycache__", "resultaten")]
        for b in bestanden:
            p = os.path.join(wortel, b)
            with open(p, "rb") as fh:
                yield os.path.relpath(p, map_), als_tekst(fh.read())


# ---------------------------------------------------------------- hoofdprogramma

def controleer(bronnen, patronen):
    treffers = []
    for naam, tekst in bronnen:
        if VERBODEN_BESTANDEN.search(naam):
            treffers.append((naam, 0, "verboden bestand", naam))
        for nr, regel in enumerate(tekst.splitlines(), 1):
            for cat, gevonden in generiek(regel) + eigen(regel, patronen):
                treffers.append((naam, nr, cat, gevonden))
    return treffers


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--bericht")
    ap.add_argument("--pad")
    ap.add_argument("--lijst", default=os.environ.get("LEKCONTROLE_LIJST",
                                                      os.path.expanduser("~/.config/llm-evalsuite/verboden.txt")))
    a = ap.parse_args(argv)

    patronen = []
    if os.path.isfile(a.lijst):
        patronen = lees_eigen_lijst(a.lijst)
    else:
        eis = ""
        try:
            eis = git("config", "--get", "lekcontrole.eisEigenLijst").strip()
        except RuntimeError:
            pass
        if eis == "true":
            print(f"lekcontrole: eigen lijst ontbreekt ({a.lijst}) en lekcontrole.eisEigenLijst=true", file=sys.stderr)
            return 2
        print(f"lekcontrole: let op, geen eigen lijst gevonden ({a.lijst}); alleen de generieke laag draait",
              file=sys.stderr)

    if a.bericht:
        with open(a.bericht, encoding="utf-8", errors="replace") as fh:
            tekst = "\n".join(r for r in fh.read().splitlines() if not r.startswith("#"))
        bronnen = [("commitbericht", tekst)]
        wat = "commitbericht"
    elif a.pad:
        bronnen = bronnen_pad(a.pad)
        wat = a.pad
    elif a.staged:
        bronnen = bronnen_staged()
        wat = "staged bestanden"
    else:
        bronnen = list(bronnen_werkboom()) + list(bronnen_historie())
        wat = "werkboom + git-historie"

    treffers = controleer(bronnen, patronen)
    for naam, nr, cat, gevonden in treffers:
        print(f"{naam}:{nr}: {cat}: {gevonden}")
    lagen = "generiek + eigen lijst" if patronen else "alleen generiek"
    print(f"lekcontrole ({wat}, {lagen}): {len(treffers)} treffer(s)", file=sys.stderr)
    return 1 if treffers else 0


if __name__ == "__main__":
    sys.exit(main())
