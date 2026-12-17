"""Install only the user's Mac bridge and extension files. No browser profile edits."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from host import ORIGIN

SOURCE = Path(__file__).resolve().parent
SUPPORT = Path.home() / "Library/Application Support"
ROOT = SUPPORT / "ArtemControlCenter/OpenOnTV"
HOSTS = SUPPORT / "Yandex/YandexBrowser/NativeMessagingHosts"
NAME = "com.artem.open_on_tv"


def put(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
        os.fchmod(temp.fileno(), mode)
    os.replace(temp.name, path)


def install():
    manifest = HOSTS / (NAME + ".json")
    bridge = ROOT / "host.py"
    if manifest.exists() and json.loads(manifest.read_text(encoding="utf-8")).get("path") != str(bridge):
        raise SystemExit("Native host name already in use")
    registration = {
        "name": NAME, "description": "Open on TV", "type": "stdio",
        "path": str(bridge), "allowed_origins": [ORIGIN],
    }
    put(bridge, (SOURCE / "host.py").read_bytes(), 0o700)
    for name in ("worker.js", "tv.png", "manifest.json"):
        put(ROOT / "extension" / name, (SOURCE / "extension" / name).read_bytes())
    put(manifest, json.dumps(registration, indent=2).encode())
    print(ROOT / "extension")


if __name__ == "__main__":
    install()
