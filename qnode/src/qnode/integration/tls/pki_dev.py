"""PKI de DESARROLLO (Capa 2): una CA y un certificado por SAE, válidos 7 días.

Solo para demo y tests. Claves en disco sin cifrar (permisos 600) y excluidas de git.
Cada certificado sirve como servidor (canal peer) y como cliente (KME y peers).
"""
from __future__ import annotations

import datetime
import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

SAES_DEMO = ["replicacion-cpd1", "replicacion-cpd2", "monitorizacion"]


@dataclass(frozen=True)
class Identity:
    cert: Path
    key: Path
    serial_hex: str


def _write(directory: Path, name: str, key: ec.EllipticCurvePrivateKey, cert: x509.Certificate) -> Identity:
    key_path, cert_path = directory / f"{name}.key", directory / f"{name}.crt"
    key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    os.chmod(key_path, 0o600)
    cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return Identity(cert_path, key_path, format(cert.serial_number, "X"))


def _issue(cn: str, issuer_key=None, issuer_name=None, ca: bool = False):  # type: ignore[no-untyped-def]
    now = datetime.datetime.now(datetime.timezone.utc)
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    b = (x509.CertificateBuilder().subject_name(name).issuer_name(issuer_name or name)
         .public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(minutes=5)).not_valid_after(now + datetime.timedelta(days=7))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False))
    if ca:
        b = b.add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
    else:
        b = (b.add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
              .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH, ExtendedKeyUsageOID.CLIENT_AUTH]),
                             critical=False)
              .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
                             critical=False)
              .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost"),
                                                          x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
                             critical=False))
    return key, b.sign(issuer_key or key, hashes.SHA256())


def generate(directory: Path, saes: list[str] = SAES_DEMO, with_foreign: bool = True) -> dict[str, Identity]:
    """Crea `ca` + un certificado por SAE. Con `with_foreign`, añade `ajena-<sae>` firmado por otra CA."""
    directory.mkdir(parents=True, exist_ok=True)
    ca_key, ca_cert = _issue("CA desarrollo qnode", ca=True)
    out = {"ca": _write(directory, "ca", ca_key, ca_cert)}
    for sae in saes:
        k, c = _issue(sae, ca_key, ca_cert.subject)
        out[sae] = _write(directory, sae, k, c)
    if with_foreign:
        f_key, f_cert = _issue("CA ajena", ca=True)
        k, c = _issue(saes[1], f_key, f_cert.subject)
        out[f"ajena-{saes[1]}"] = _write(directory, f"ajena-{saes[1]}", k, c)
    return out
