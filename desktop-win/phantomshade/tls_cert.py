"""Self-signed TLS certificate management for cross-device WSS (#03).

Inspired by PhantomCheck's DesktopTls.kt:
- Generates an RSA 2048 X.509v3 self-signed certificate (CN=PhantomShade-Desktop, O=PhantomShade)
  stored as PEM files under %LOCALAPPDATA%/PhantomShade/tls/ (server.crt + server.key).
- Uses atomic writes (temp file + os.replace) and owner-only permissions on POSIX.
- Computes the 64-character lowercase SHA-256 hex fingerprint of the DER-encoded certificate
  for Android TOFU fingerprint pinning and QR pairing.
- Private key material is never logged.
"""
from __future__ import annotations

import datetime
import hashlib
import ipaddress
import logging
import os
import ssl
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from .config import data_dir
from .netinfo import lan_ip

log = logging.getLogger(__name__)

_tls_lock = threading.RLock()

CERT_FILENAME = "server.crt"
KEY_FILENAME = "server.key"


@dataclass(frozen=True)
class TlsMaterial:
    cert_path: Path
    key_path: Path
    fingerprint: str  # 64 lowercase hex chars (SHA-256 of DER cert)

    def create_ssl_context(self) -> ssl.SSLContext:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(certfile=str(self.cert_path), keyfile=str(self.key_path))
        return ctx


def default_tls_dir() -> Path:
    d = data_dir() / "tls"
    d.mkdir(parents=True, exist_ok=True)
    return d


def compute_pem_fingerprint(cert_pem: bytes) -> str:
    """Compute SHA-256 hex fingerprint (64 lowercase hex) of a PEM-encoded X.509 certificate."""
    der = ssl.PEM_cert_to_DER_cert(cert_pem.decode("ascii"))
    return hashlib.sha256(der).hexdigest().lower()


def _atomic_write_bytes(target: Path, data: bytes, owner_only: bool = False) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(
            prefix=f"{target.name}.", suffix=".tmp", dir=str(target.parent)
        )
        tmp = Path(tmp_name)
        if owner_only and os.name == "posix":
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(tmp, target)
        tmp = None
        if owner_only and os.name == "posix":
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass


def _is_cert_valid(cert_pem: bytes) -> bool:
    """Return True if the PEM certificate parses cleanly and has not expired."""
    try:
        from cryptography import x509

        cert = x509.load_pem_x509_certificate(cert_pem)
        now = datetime.datetime.now(datetime.timezone.utc)
        not_after = getattr(cert, "not_valid_after_utc", None)
        if not_after is None:
            not_after = cert.not_valid_after.replace(tzinfo=datetime.timezone.utc)
        return not_after > now
    except Exception:
        # Fallback: verify DER conversion succeeds if cryptography is absent
        try:
            compute_pem_fingerprint(cert_pem)
            return True
        except Exception:
            return False


def _generate_self_signed(cert_path: Path, key_path: Path, extra_ips: list[str] | None = None) -> TlsMaterial:
    """Generate a new RSA 2048 X.509v3 self-signed certificate and save atomically."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, "PhantomShade-Desktop"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "PhantomShade"),
        ]
    )

    now = datetime.datetime.now(datetime.timezone.utc)
    not_before = now - datetime.timedelta(days=1)
    not_after = now + datetime.timedelta(days=3650)

    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    candidate_ips = list(extra_ips or [])
    try:
        detected = lan_ip()
        if detected and detected not in candidate_ips:
            candidate_ips.append(detected)
    except Exception:
        pass

    for raw_ip in candidate_ips:
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
            entry = x509.IPAddress(ip_obj)
            if entry not in san_entries:
                san_entries.append(entry)
        except ValueError:
            pass

    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .sign(private_key=private_key, algorithm=hashes.SHA256())
    )

    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )

    _atomic_write_bytes(key_path, key_pem, owner_only=True)
    _atomic_write_bytes(cert_path, cert_pem, owner_only=False)

    fp = cert.fingerprint(hashes.SHA256()).hex().lower()
    log.info("Generated self-signed TLS certificate (fingerprint=%s)", fp)
    return TlsMaterial(cert_path=cert_path, key_path=key_path, fingerprint=fp)


def load_or_create_tls(tls_dir: Path | None = None, extra_ips: list[str] | None = None) -> TlsMaterial:
    """Load existing TLS cert/key or generate a new self-signed pair atomically."""
    with _tls_lock:
        base = tls_dir if tls_dir is not None else default_tls_dir()
        base.mkdir(parents=True, exist_ok=True)
        cert_path = base / CERT_FILENAME
        key_path = base / KEY_FILENAME

        if cert_path.is_file() and key_path.is_file():
            try:
                cert_pem = cert_path.read_bytes()
                if _is_cert_valid(cert_pem):
                    fp = compute_pem_fingerprint(cert_pem)
                    # Verify SSLContext can load the pair
                    mat = TlsMaterial(cert_path=cert_path, key_path=key_path, fingerprint=fp)
                    mat.create_ssl_context()
                    log.info("Loaded TLS certificate (fingerprint=%s)", fp)
                    return mat
                log.warning("Existing TLS certificate expired or invalid; regenerating")
            except Exception as exc:
                log.warning("Existing TLS material unreadable (%s); regenerating", type(exc).__name__)

        return _generate_self_signed(cert_path, key_path, extra_ips=extra_ips)
