import datetime as dt

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID

from kunta import tlschain

AIA_ROOT = "http://ca.example/root.crt"
AIA_INTER = "http://ca.example/inter.crt"


def _cert(name, key, issuer_name, issuer_key, *, ca, aia=None):
    now = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    b = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
        .issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer_name)]))
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now)
        .not_valid_after(now + dt.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
    )
    if aia:
        b = b.add_extension(
            x509.AuthorityInformationAccess(
                [
                    x509.AccessDescription(
                        AuthorityInformationAccessOID.CA_ISSUERS, x509.UniformResourceIdentifier(aia)
                    )
                ]
            ),
            critical=False,
        )
    return b.sign(issuer_key, hashes.SHA256())


def _pki():
    rk, ik, lk = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    root = _cert("Root", rk, "Root", rk, ca=True)
    inter = _cert("Inter", ik, "Root", rk, ca=True, aia=AIA_ROOT)
    leaf = _cert("tweb.example.fi", lk, "Inter", ik, ca=False, aia=AIA_INTER)
    return root, inter, leaf


def test_completes_chain_from_aia_and_checks_it_ends_at_a_known_root():
    root, inter, leaf = _pki()
    files = {AIA_INTER: inter.public_bytes(Encoding.DER)}
    assert tlschain.complete_chain(leaf, files.__getitem__, [root]) == [inter]


def test_accepts_pem_issuer_files():
    root, inter, leaf = _pki()
    files = {AIA_INTER: inter.public_bytes(Encoding.PEM)}
    assert tlschain.complete_chain(leaf, files.__getitem__, [root]) == [inter]


def test_refuses_intermediate_not_under_a_known_root():
    root, inter, leaf = _pki()
    other_root, _, _ = _pki()
    files = {AIA_INTER: inter.public_bytes(Encoding.DER), AIA_ROOT: root.public_bytes(Encoding.DER)}
    # The fetched root is not in the trusted list, so nothing is trusted.
    assert tlschain.complete_chain(leaf, files.__getitem__, [other_root]) == []


def test_refuses_a_certificate_that_did_not_sign_the_leaf():
    root, _, leaf = _pki()
    _, impostor, _ = _pki()
    files = {AIA_INTER: impostor.public_bytes(Encoding.DER)}
    assert tlschain.complete_chain(leaf, files.__getitem__, [root]) == []


def test_failed_download_gives_up_cleanly():
    root, _, leaf = _pki()

    def fetch(url):
        raise httpx.ConnectError("down")

    assert tlschain.complete_chain(leaf, fetch, [root]) == []


def test_recognises_the_incomplete_chain_error():
    msg = (
        "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: "
        "unable to get local issuer certificate (_ssl.c:1011)"
    )
    assert tlschain.is_missing_issuer(httpx.ConnectError(msg))
    assert not tlschain.is_missing_issuer(httpx.ConnectError("timed out"))


def test_verify_context_loads_extra_intermediates():
    _, inter, _ = _pki()
    ctx = tlschain.verify_context([inter])
    assert any(c["subject"] == ((("commonName", "Inter"),),) for c in ctx.get_ca_certs())


def test_polite_client_completes_chain_once_and_retries(monkeypatch):
    from kunta.http import PoliteClient, RateLimiter

    root, inter, leaf = _pki()
    state = {"trusted": False, "handshakes": 0}
    msg = "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate"

    def handler(req):
        if req.url.host == "ca.example":
            return httpx.Response(200, content=inter.public_bytes(Encoding.DER))
        if not state["trusted"]:
            raise httpx.ConnectError(msg)
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(200, text="ok")

    def server_certificate(host, port=443, timeout=30.0):
        state["handshakes"] += 1
        return leaf

    def verify_context(extra):
        state["trusted"] = extra == [inter]
        return tlschain.ssl.create_default_context()

    monkeypatch.setattr(tlschain, "server_certificate", server_certificate)
    monkeypatch.setattr(tlschain, "load_roots", lambda: [root])
    monkeypatch.setattr(tlschain, "verify_context", verify_context)
    client = PoliteClient(
        "KuntaDataBot/0.1 (+https://example.org/tietoa; test@example.org)",
        transport=httpx.MockTransport(handler),
        rate_limiter=RateLimiter(clock=lambda: 0.0, sleep=lambda s: None),
        sleep=lambda s: None,
    )
    assert client.get("https://tweb.example.fi/page").content == b"ok"
    assert client.get("https://tweb.example.fi/other").content == b"ok"
    assert state["handshakes"] == 1
