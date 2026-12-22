"""Download pinned public files on request. Raw data stays outside Git."""

import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.request import Request, urlopen

SOURCES = json.loads(Path(__file__).with_suffix(".json").read_text())


def verify(path, spec):
    with path.open("rb") as src:
        valid = (
            path.stat().st_size == spec["bytes"]
            and file_digest(src, "sha256").hexdigest() == spec["sha256"]
        )
    if not valid:
        raise ValueError(
            f"Unexpected data in {path.name}. Check the publisher's version before updating the manifest."
        )


def download_one(path, spec):
    request = Request(
        spec["url"], headers={"User-Agent": "payment-integrity-research/1.0"}
    )
    for attempt in range(3):
        tmp = None
        try:
            with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".part") as f:
                tmp = Path(f.name)
                with urlopen(request, timeout=90) as stream:
                    while chunk := stream.read(1024 * 1024):
                        f.write(chunk)
                        if f.tell() > spec["bytes"]:
                            raise ValueError(f"File larger than expected: {path.name}")
            verify(tmp, spec)
            tmp.replace(path)
            return
        except OSError:
            if attempt == 2:
                raise
            sleep(2**attempt)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)


def prepare(cache, track, download):
    cache.mkdir(parents=True, exist_ok=True)

    def ensure(name):
        spec = SOURCES[name]
        path = cache / name
        if path.is_file():
            verify(path, spec)
        elif download:
            download_one(path, spec)
        else:
            raise FileNotFoundError(
                f"{path} missing. Use --download to fetch public inputs."
            )

    names = [
        n
        for n in SOURCES
        if track == "both" or (track == "provider") == (n == "kaggle.zip")
    ]
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(ensure, names))
    return {n: SOURCES[n]["sha256"] for n in names}
