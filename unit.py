"""Render the MSI unit using the local login account. No elevated privileges."""
import pwd
import re
import sys
from pathlib import Path


def render(template: str, home: str, uid: int) -> str:
    if not re.fullmatch(r"/home/[A-Za-z0-9_][A-Za-z0-9_.-]*", home) or not 0 < uid < 2**32-1:
        raise ValueError("Expected a regular account under /home")
    if template.count("@HOME@") != 1 or template.count("@UID@") != 1:
        raise ValueError("Invalid service template")
    return template.replace("@HOME@", home).replace("@UID@", str(uid))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 -IBS unit.py LOGIN")
    user = pwd.getpwnam(sys.argv[1])
    template = Path(__file__).with_name("coolerbridge.service.in").read_text()
    print(render(template, user.pw_dir, user.pw_uid), end="")
