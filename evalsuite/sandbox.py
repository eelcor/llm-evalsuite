"""Code van een model afgeschermd uitvoeren.

Standaard in een container (Docker of Podman):
  - geen netwerk (--network none), alleen-lezen bestandssysteem, /tmp als klein tmpfs;
  - alle Linux-capabilities weg, geen privilege-escalatie, beperkt aantal processen;
  - geheugen- en CPU-limiet, draait als gebruiker nobody;
  - de werkmap wordt ALLEEN-LEZEN gekoppeld; het model schrijft bestanden via de suite (op de host),
    de container voert alleen de tests uit;
  - de docker-socket wordt NOOIT gekoppeld: wie die krijgt, beheert de hele machine.

Zonder container kan het alleen met een expliciete keuze (--zonder-container): dan draait de code
als los proces met tijd- en geheugenlimiet, maar met toegang tot het netwerk en je bestanden.
"""
import os
import resource
import shutil
import subprocess
import uuid

STANDAARD_IMAGE = "python:3.11-slim"


def runtime():
    """'docker' of 'podman' als die werkt, anders None."""
    for rt in ("docker", "podman"):
        if shutil.which(rt):
            try:
                p = subprocess.run([rt, "info"], capture_output=True, timeout=20)
                if p.returncode == 0:
                    return rt
            except (subprocess.TimeoutExpired, OSError):
                pass
    return None


def image_aanwezig(rt, image):
    return subprocess.run([rt, "image", "inspect", image], capture_output=True).returncode == 0


def _controleer_werkmap(werkmap):
    w = os.path.realpath(werkmap)
    verboden = {"/", os.path.realpath(os.path.expanduser("~")), "/var/run", "/run"}
    if w in verboden or w.startswith(("/var/run", "/run", "/etc", "/proc", "/sys")):
        raise ValueError(f"werkmap {w} mag niet in een container gekoppeld worden")
    return w


def in_container(werkmap, cmd, rt, image=STANDAARD_IMAGE, timeout=120, geheugen="1g", cpus="1"):
    """Voert cmd uit in een wegwerpcontainer. Geeft (exitcode, stdout, stderr)."""
    w = _controleer_werkmap(werkmap)
    naam = "evalsuite-" + uuid.uuid4().hex[:10]
    args = [rt, "run", "--rm", "--name", naam,
            "--network", "none", "--read-only", "--tmpfs", "/tmp:rw,size=64m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "128",
            "--memory", geheugen, "--cpus", str(cpus), "--user", "65534:65534",
            "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp", "-e", "PYTHONHASHSEED=0",
            "-v", f"{w}:/werk:ro", "-w", "/werk", image, *cmd]
    assert not any("docker.sock" in a for a in args), "de docker-socket wordt nooit gekoppeld"
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        subprocess.run([rt, "kill", naam], capture_output=True)
        return -9, "", "TIMEOUT"


def _limieten():
    resource.setrlimit(resource.RLIMIT_AS, (2 << 30, 2 << 30))
    resource.setrlimit(resource.RLIMIT_CPU, (60, 60))


def lokaal(werkmap, cmd, timeout=120):
    """Zonder container: los proces met limieten. Alleen na een expliciete keuze gebruiken."""
    env = {"PATH": "/usr/bin:/bin", "HOME": werkmap, "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
           "PYTHONHASHSEED": "0"}
    if cmd and cmd[0] == "python":
        cmd = [shutil.which("python3") or "python3", "-I", *cmd[1:]]
    try:
        p = subprocess.run(cmd, cwd=werkmap, env=env, capture_output=True, text=True, timeout=timeout,
                           preexec_fn=_limieten)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -9, "", "TIMEOUT"


class Uitvoerder:
    """Kiest één keer hoe code draait en onthoudt dat. Gooit als er geen veilige route is."""

    def __init__(self, zonder_container=False, image=STANDAARD_IMAGE):
        self.image = image
        self.rt = None if zonder_container else runtime()
        if not self.rt and not zonder_container:
            raise RuntimeError("geen werkende Docker of Podman gevonden. Installeer er een, of kies bewust "
                               "--zonder-container (minder afgeschermd).")
        if self.rt and not image_aanwezig(self.rt, image):
            raise RuntimeError(f"container-image {image} ontbreekt. Haal het eenmalig op: {self.rt} pull {image}")
        self.soort = self.rt or "lokaal (zonder container)"

    def draai(self, werkmap, cmd, timeout=120):
        if self.rt:
            return in_container(werkmap, cmd, self.rt, self.image, timeout=timeout)
        return lokaal(werkmap, cmd, timeout=timeout)
