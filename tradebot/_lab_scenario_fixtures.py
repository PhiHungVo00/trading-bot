"""Identifiers and SHA-256 of the reviewed, synthetic engine inputs."""

from hashlib import sha256

FIXTURE_MAX_BYTES = 32 * 1024
FIXTURES = {
    "maker_queue_v1": (
        "maker_replay_synthetic.json",
        "1b74da3745e434e5b3b3a02d858698526f69dde1251147b63caf71ea5a8e9356",
    ),
    "spot_triangle_v1": (
        "spot_triangle_synthetic.json",
        "897ea242683f9bd1ba6354f9a286b2c7878594279e29d880bc651e974bfca005",
    ),
}


def verified_build_inputs(root):
    paths = []
    for name, expected_digest in FIXTURES.values():
        source = root / "examples" / name
        resource = root / "tradebot" / "resources" / "scenarios" / name
        with resource.open("rb") as stream:
            raw = stream.read(FIXTURE_MAX_BYTES + 1)
        with source.open("rb") as stream:
            approved = stream.read(FIXTURE_MAX_BYTES + 1)
        if len(raw) > FIXTURE_MAX_BYTES or raw != approved or sha256(raw).hexdigest() != expected_digest:
            raise ValueError(f"offline scenario fixture does not match reviewed bytes: {name}")
        paths.append(resource)
    return paths
