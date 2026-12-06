"""Download and verify the three Banking77 files pinned in decisions D2."""
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
REVISION = "57ec275d8078af65b7731c2a98be812d844a6d6b"
URL = "https://raw.githubusercontent.com/PolyAI-LDN/task-specific-datasets"
HASHES = {
    "train.csv": "b06e26ac675513959a63135f11b94ea7786ed02da65db93a5650d8838cbc664b",
    "test.csv": "d12d6e3bc4c3103966ae786dc435913c0c563dfa328f5a3646d0e62cfeeb474d",
    "categories.json": "53261da888122daf2d120d925458631d9619e15d82e56052e7a42e535ce32b63",
}


def verify(name: str, data: bytes) -> bytes:
    if sha256(data).hexdigest() != HASHES[name]:
        raise ValueError(f"{name}: SHA-256 mismatch; do not use this file.")
    return data


def read_verified(name: str) -> bytes:
    path = RAW / name
    if not path.exists():
        raise FileNotFoundError(f"Missing {name}. Run python -m ml.download_data first.")
    return verify(name, path.read_bytes())


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name in HASHES:
        target = RAW / name
        if target.exists():
            read_verified(name)
        else:
            with urlopen(f"{URL}/{REVISION}/banking_data/{name}", timeout=45) as response:
                content = verify(name, response.read(2_000_000))
            with NamedTemporaryFile(dir=RAW, delete=False) as temp:
                temp.write(content)
            pending = Path(temp.name)
            try:
                pending.replace(target)
            finally:
                pending.unlink(missing_ok=True)
        print(f"Verified {name}")


if __name__ == "__main__":
    main()
