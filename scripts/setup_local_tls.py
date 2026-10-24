"""Create a local Aegis development CA and a LAN-IP HTTPS certificate."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


ROOT = Path(__file__).resolve().parent.parent
CERT_DIR = ROOT / "certs"
CA_KEY_PATH = CERT_DIR / "rootCA-key.pem"
CA_PEM_PATH = CERT_DIR / "rootCA.pem"
CA_DER_PATH = CERT_DIR / "rootCA.cer"
SERVER_KEY_PATH = CERT_DIR / "aegis-key.pem"
SERVER_CERT_PATH = CERT_DIR / "aegis.pem"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("lan_ip", help="Wi-Fi/Ethernet IPv4 address used by phones, e.g. 192.168.1.20")
    args = parser.parse_args()
    lan_ip = ipaddress.ip_address(args.lan_ip)
    CERT_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    reuse_ca = False
    if CA_KEY_PATH.exists() and CA_PEM_PATH.exists():
        ca_key = serialization.load_pem_private_key(CA_KEY_PATH.read_bytes(), password=None)
        ca_cert = x509.load_pem_x509_certificate(CA_PEM_PATH.read_bytes())
        try:
            ca_cert.extensions.get_extension_for_class(x509.SubjectKeyIdentifier)
            reuse_ca = True
        except x509.ExtensionNotFound:
            reuse_ca = False
    if not reuse_ca:
        ca_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
        ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Aegis Local Development CA")])
        ca_cert = (
            x509.CertificateBuilder()
            .subject_name(ca_name)
            .issuer_name(ca_name)
            .public_key(ca_key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False, key_agreement=False,
                key_cert_sign=True, crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
            .sign(ca_key, hashes.SHA256())
        )
        CA_KEY_PATH.write_bytes(ca_key.private_bytes(serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        CA_PEM_PATH.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))

    CA_DER_PATH.write_bytes(ca_cert.public_bytes(serialization.Encoding.DER))
    server_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    server_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "aegis.local")])
    names = [x509.IPAddress(lan_ip), x509.IPAddress(ipaddress.ip_address("127.0.0.1")), x509.DNSName("localhost")]
    server_cert = (
        x509.CertificateBuilder()
        .subject_name(server_name)
        .issuer_name(ca_cert.subject)
        .public_key(server_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    SERVER_KEY_PATH.write_bytes(server_key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    SERVER_CERT_PATH.write_bytes(server_cert.public_bytes(serialization.Encoding.PEM))
    fingerprint = hashlib.sha256(ca_cert.public_bytes(serialization.Encoding.DER)).hexdigest().upper()
    print(f"Aegis HTTPS certificate: {SERVER_CERT_PATH}")
    print(f"Aegis HTTPS private key: {SERVER_KEY_PATH}")
    print(f"Phone trust certificate (public): {CA_DER_PATH}")
    print(f"Local CA SHA-256 fingerprint: {':'.join(fingerprint[i:i+2] for i in range(0,len(fingerprint),2))}")
    print("Keep rootCA-key.pem private. Install only rootCA.cer on your phone.")


if __name__ == "__main__":
    main()
