"""Complete a server's certificate chain when it leaves out its intermediate certificate.

Some municipal hosts (Kaarina's tweb.kaarina.fi since early December 2026) send only their own
certificate and not the intermediate that signed it. Browsers fetch the missing intermediate from
the URL in the certificate's Authority Information Access (AIA) extension; OpenSSL, and so Python
and httpx, do not, and fail with "unable to get local issuer certificate".

`complete_chain` does what a browser does: it follows the AIA "CA Issuers" links from the server's
certificate upwards and keeps an intermediate only if it signed the certificate below it and the
chain ends at a root that is already in certifi's bundle. Trusting those intermediates therefore
trusts nothing that certifi's roots did not already vouch for.
"""

from __future__ import annotations

import logging
import ssl
from collections.abc import Callable

import certifi
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID

log = logging.getLogger(__name__)

MAX_DEPTH = 3  # intermediates followed above the server's certificate


def is_missing_issuer(exc: BaseException) -> bool:
    """True for the TLS error of a server that sends an incomplete chain."""
    text = str(exc)
    return "CERTIFICATE_VERIFY_FAILED" in text and "unable to get local issuer certificate" in text


def _ca_issuer_urls(cert: x509.Certificate) -> list[str]:
    try:
        aia = cert.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
    except x509.ExtensionNotFound:
        return []
    return [
        d.access_location.value
        for d in aia
        if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS
        and isinstance(d.access_location, x509.UniformResourceIdentifier)
        and d.access_location.value.startswith(("http://", "https://"))
    ]


def _load(data: bytes) -> x509.Certificate | None:
    try:
        if data.lstrip().startswith(b"-----BEGIN"):
            return x509.load_pem_x509_certificate(data)
        return x509.load_der_x509_certificate(data)
    except ValueError:
        return None


def _issued_by(child: x509.Certificate, parent: x509.Certificate) -> bool:
    try:
        child.verify_directly_issued_by(parent)
    except Exception:  # noqa: BLE001 - wrong issuer, bad signature or unsupported key: not the parent
        return False
    return True


def load_roots() -> list[x509.Certificate]:
    with open(certifi.where(), "rb") as f:
        return x509.load_pem_x509_certificates(f.read())


def complete_chain(
    leaf: x509.Certificate,
    fetch: Callable[[str], bytes],
    roots: list[x509.Certificate],
) -> list[x509.Certificate]:
    """The intermediates between `leaf` and one of `roots`, fetched through AIA links; empty if the
    chain cannot be completed and checked."""
    chain: list[x509.Certificate] = []
    cert = leaf
    for _ in range(MAX_DEPTH):
        parent = None
        for url in _ca_issuer_urls(cert):
            try:
                candidate = _load(fetch(url))
            except Exception as exc:  # noqa: BLE001 - any failed download just tries the next link
                log.warning("could not fetch issuer certificate %s: %s", url, exc)
                continue
            if candidate is not None and _issued_by(cert, candidate):
                parent = candidate
                break
        if parent is None:
            return []
        chain.append(parent)
        if any(r.subject == parent.issuer and _issued_by(parent, r) for r in roots):
            return chain
        cert = parent
    return []


def server_certificate(host: str, port: int = 443, timeout: float = 30.0) -> x509.Certificate:
    """The certificate a server presents, read without verifying it (it is only used to find its
    issuer, and the connection that follows is verified)."""
    return x509.load_pem_x509_certificate(ssl.get_server_certificate((host, port), timeout=timeout).encode())


def verify_context(extra: list[x509.Certificate]) -> ssl.SSLContext:
    """certifi's roots plus `extra` intermediates, for httpx's `verify=`."""
    ctx = ssl.create_default_context(cafile=certifi.where())
    if extra:
        ctx.load_verify_locations(cadata="".join(c.public_bytes(Encoding.PEM).decode() for c in extra))
    return ctx
