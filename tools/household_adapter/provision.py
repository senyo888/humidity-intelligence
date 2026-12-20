"""Create a dedicated offline set of mutual TLS identities in a new private directory."""

from __future__ import annotations

import argparse
import os
import tempfile
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from hi_household_adapter.transport import MAX_CLIENTS, local


def provision(destination: Path, address: str, count: int):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("Choose a new private directory.")
    if any((parent / ".git").exists() for parent in destination.resolve().parents):
        raise ValueError("Choose a private directory outside version control.")
    ip = local(address)
    if not 1 <= count <= MAX_CLIENTS:
        raise ValueError("Choose between one and twelve devices.")
    now = datetime.now(UTC)

    def issue(label, issuer=None, server=False):
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label)])
        is_ca = issuer is None
        builder = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name if is_ca else issuer[0].subject)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=90))
            .add_extension(x509.BasicConstraints(ca=is_ca, path_length=0 if is_ca else None), True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), False)
            .add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=is_ca,
                    crl_sign=is_ca,
                    encipher_only=False,
                    decipher_only=False,
                ),
                True,
            )
        )
        if not is_ca:
            usage = ExtendedKeyUsageOID.SERVER_AUTH if server else ExtendedKeyUsageOID.CLIENT_AUTH
            builder = builder.add_extension(x509.ExtendedKeyUsage([usage]), False).add_extension(
                x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer[1].public_key()), False
            )
        if server:
            builder = builder.add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip)]), False)
        return builder.sign(key if is_ca else issuer[1], hashes.SHA256()), key

    def write(path, raw):
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600), "wb") as stream:
            if stream.write(raw) != len(raw):
                raise OSError("Incomplete kit file")

    ca = issue("HI dedicated device CA")

    def bundle(folder, role):
        d = staging / folder
        d.mkdir(mode=0o700)
        cert, key = issue(folder, ca, role == "server")
        write(d / "ca.pem", ca[0].public_bytes(serialization.Encoding.PEM))
        write(d / (role + ".pem"), cert.public_bytes(serialization.Encoding.PEM))
        write(
            d / (role + ".key"),
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
        )
        return cert.fingerprint(hashes.SHA256()).hex()

    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".hi-kit-") as private:
        staging = Path(private) / "kit"
        staging.mkdir(mode=0o700)
        bundle("hi_household_adapter", "server")
        pins = {f"device-{n}": bundle(f"device-{n}", "device") for n in range(1, count + 1)}
        write(staging / "hi_household_adapter" / "devices.txt", ("\n".join(pins.values()) + "\n").encode())
        if os.name == "nt":
            staging.rename(destination)  # Windows refuses an existing destination.
        else:
            # POSIX rename can replace an empty directory. Reserve this name
            # exclusively only after every staged file has closed successfully.
            destination.mkdir(mode=0o700)
            try:
                staging.rename(destination)
            except BaseException:
                with suppress(OSError):
                    destination.rmdir()
                raise
    return pins  # The signing key never leaves this process.


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--address", default="127.0.0.1")
    parser.add_argument("--devices", type=int, default=1)
    args = parser.parse_args()
    for device, pin in provision(args.destination, args.address, args.devices).items():
        print(device, "SHA-256", pin)
