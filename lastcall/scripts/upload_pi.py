#!/usr/bin/env python3
"""Send saved Pi camera images to LastCall. Uses only Python's standard library."""
import argparse
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid4, uuid5

MAX_BYTES = 10 * 1024 * 1024


def upload(path: Path, api_url: str, token: str) -> dict:
    with path.open("rb") as file:
        content = file.read(MAX_BYTES + 1)
    if not content or len(content) > MAX_BYTES:
        raise ValueError("Choose a nonempty image no larger than 10 MiB.")
    # The same path + contents retain their ID across restarts and lost replies.
    # A changed capture gets a new ID, even when the camera overwrites its file.
    upload_id = uuid5(NAMESPACE_URL, f"lastcall-pi:{path.resolve()}:{hashlib.sha256(content).hexdigest()}")
    boundary = f"pi-{uuid4().hex}"
    filename = path.name.replace('"', "_").replace("\\", "_").replace("\r", "_").replace("\n", "_")
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="upload_id"\r\n\r\n{upload_id}\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f'Content-Type: {content_type}\r\n\r\n'
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    request = Request(f"{api_url.rstrip('/')}/pi/photos", data=body, headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json",
    }, method="POST")
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", nargs="+", type=Path, help="JPEG, PNG or WebP files (shell globs are supported).")
    parser.add_argument("--api-url", default=os.getenv("LASTCALL_API_URL", ""), help="Backend API URL, e.g. http://192.168.1.10:8000/api; or set LASTCALL_API_URL.")
    args = parser.parse_args()
    address = urlsplit(args.api_url)
    if address.scheme not in ("http", "https") or not address.netloc or address.query or address.fragment or address.username:
        parser.error("Set --api-url or LASTCALL_API_URL to the backend's http(s) API URL.")
    token = os.getenv("PI_UPLOAD_TOKEN", "").strip()
    if len(token) < 24:
        parser.error("Set PI_UPLOAD_TOKEN to the same private token as the backend (at least 24 characters).")
    failed = 0
    for path in args.images:
        try:
            result = upload(path, args.api_url, token)
            print(f"{path.name}: {'already received' if result['duplicate'] else 'uploaded'} · photo {result['photo']['id']}")
        except HTTPError as exc:
            try:
                payload = json.loads(exc.read(4096))
                detail = payload.get("detail", "Upload rejected.")
            except (ValueError, AttributeError):
                detail = "Upload rejected. Check the backend configuration."
            finally:
                exc.close()
            print(f"{path.name}: HTTP {exc.code}: {detail}", file=sys.stderr)
            failed += 1
        except (OSError, URLError, ValueError, KeyError, TimeoutError) as exc:
            print(f"{path.name}: {exc}. Rerun with the same file to retry safely.", file=sys.stderr)
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
