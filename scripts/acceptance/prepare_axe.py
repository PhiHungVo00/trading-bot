"""Verify and extract only the pinned axe-core test script from its npm tarball."""

import argparse
import base64
import hashlib
from pathlib import Path
import tarfile

SHA512 = "Xm7bpRXnDSX2YE2YFfBk2FnF0ep6tmG7xPh8iHee8MIcrgq762Nkce856dYtJYLkuIoYZvGfTs/PbZhideTcEg=="
SHA256 = "880970c081707360e64f34cea25ff91892f5bc95675b0776925b9709dd8a68bb"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.archive.open("rb") as f:
        raw = f.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024 or base64.b64encode(hashlib.sha512(raw).digest()).decode() != SHA512:
        raise SystemExit("Unexpected axe-core package hash")
    with tarfile.open(args.archive, "r:gz") as archive:
        member = archive.getmember("package/axe.min.js")
        if not member.isfile() or member.size > 1024 * 1024:
            raise SystemExit("Unexpected axe-core member")
        script = archive.extractfile(member).read()
    if hashlib.sha256(script).hexdigest() != SHA256:
        raise SystemExit("Unexpected axe-core script hash")
    with args.output.open("xb") as f:
        f.write(script)
    print(SHA256)


if __name__ == "__main__":
    main()
