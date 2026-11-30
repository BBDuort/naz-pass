"""Check the deterministic generator against its fixed interoperability vector."""

from . import POOLS, generate_password


if __name__ == "__main__":
    actual = generate_password(
        "sample key 2", "fb", "a@gmail.com", 1, 16, dict.fromkeys(POOLS, True),
    )
    if actual != "4QHus+U8aY^nJ-lG":
        raise SystemExit("Generator test vector failed.")
    print("Generator test vector passed.")
