"""Make the one debug signing key that every APK build uses.

Android signs a debug APK with the key in ``$HOME/.android/debug.keystore``.
The GitHub runner starts empty, so it makes a fresh key on every build, and a
phone refuses an APK whose key differs from the one installed
("App not installed as package conflicts with an existing package").

The CI job copies ``tools/debug.keystore`` into place before it builds. This
script made that file once. Do not run it again: a new key would break every
future update, because the phone only accepts a package signed with the key it
already holds.

The key is not a secret. It signs debug builds only and it has the same
weak password ("android") as the standard Android debug key.
"""

import datetime
import hashlib
import os

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

ALIAS = b"androiddebugkey"
PASSWORD = b"android"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "debug.keystore")


def build():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "Android Debug"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Android"),
            x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "Android"),
        ]
    )
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=365 * 30))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    blob = pkcs12.serialize_key_and_certificates(
        name=ALIAS,
        key=key,
        cert=cert,
        cas=None,
        encryption_algorithm=serialization.BestAvailableEncryption(PASSWORD),
    )
    with open(OUT, "wb") as handle:
        handle.write(blob)
    return cert


if __name__ == "__main__":
    cert = build()
    digest = hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    print("wrote", OUT)
    print("cert sha256", ":".join(digest[i:i + 2] for i in range(0, len(digest), 2)))
