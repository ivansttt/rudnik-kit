"""The board's cert made from a company CA (spec 373): `[board] ca_cert` and `ca_key` checked, then a leaf for
`[board] names` signed by it, kept in the state folder's board/tls and made anew when the names or the CA change or it
nears its end; and doctor's check that a phone's chain verifies for each name."""

import ipaddress
import socket
import ssl
import threading
import time
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

from rudnik import cli, conf

LEAF_DAYS = 397  # the most Apple's platforms accept for a server cert
RENEW_DAYS = 30
WARN_DAYS = 14
SPKI = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
LOOPBACKS = {"0.0.0.0": "127.0.0.1", "::": "::1"}


def _refuse(why: str) -> cli.Refused:
    return cli.Refused(f"board: [board] {why}")


def _ca(
    ca_cert: str, ca_key: str
) -> tuple[x509.Certificate, rsa.RSAPrivateKey | ec.EllipticCurvePrivateKey]:
    """The company CA, refused with the one fault: a key others read, one that does not load or is not the cert's, a
    cert that is no CA or has ended."""
    try:
        if Path(ca_key).stat().st_mode & 0o077:
            raise _refuse(f"ca_key is readable by others: chmod 600 {ca_key}")
        cert = x509.load_pem_x509_certificate(Path(ca_cert).read_bytes())
        key = serialization.load_pem_private_key(
            Path(ca_key).read_bytes(), password=None
        )
    except (OSError, ValueError, TypeError) as err:
        raise _refuse(f"ca_cert or ca_key does not load: {err}") from err
    if not isinstance(key, rsa.RSAPrivateKey | ec.EllipticCurvePrivateKey):
        raise _refuse("ca_key is not an RSA or EC key")
    if key.public_key().public_bytes(*SPKI) != cert.public_key().public_bytes(*SPKI):
        raise _refuse(f"ca_key {ca_key} is not the key of ca_cert {ca_cert}")
    try:
        is_ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    except x509.ExtensionNotFound:
        is_ca = False
    try:
        signs = cert.extensions.get_extension_for_class(
            x509.KeyUsage
        ).value.key_cert_sign
    except x509.ExtensionNotFound:
        signs = True
    if not (is_ca and signs):
        raise _refuse(
            "ca_cert is no CA: it needs BasicConstraints ca=True and keyCertSign"
        )
    if cert.not_valid_after_utc <= datetime.now(UTC):
        raise _refuse(f"ca_cert ended {cert.not_valid_after_utc}")
    return cert, key


def _san(name: str) -> x509.GeneralName:
    try:
        return x509.IPAddress(ipaddress.ip_address(name))
    except ValueError:
        return x509.DNSName(name)


def _fresh(path: Path, ca: x509.Certificate, names: list[str]) -> bool:
    """Whether the kept leaf names exactly names with the first as its CN, is ca's, and has more than RENEW_DAYS left."""
    try:
        leaf = x509.load_pem_x509_certificate(path.read_bytes())
        leaf.verify_directly_issued_by(ca)
        sans = leaf.extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        ).value
    except (
        OSError,
        ValueError,
        TypeError,
        x509.ExtensionNotFound,
        InvalidSignature,
    ):
        return False
    left = leaf.not_valid_after_utc - datetime.now(UTC)
    with warnings.catch_warnings():  # a CN past 64 characters, made so above
        warnings.simplefilter("ignore")
        common = [
            each.value
            for each in leaf.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        ]
    return (
        set(sans) == {_san(each) for each in names}
        and common == names[:1]
        and left > timedelta(days=RENEW_DAYS)
    )


def leaf(ca_cert: str, ca_key: str, names: list[str]) -> tuple[str, str, bool]:
    """The leaf's cert and key paths under the state folder's board/tls, and whether it was made now."""
    ca, signer = _ca(ca_cert, ca_key)
    folder = conf.state_dir() / "board" / "tls"
    cert, key = folder / "cert.pem", folder / "key.pem"
    if not names:
        raise _refuse("ca_cert needs [board] names for the cert it makes")
    if _fresh(cert, ca, names) and key.is_file():
        return str(cert), str(key), False
    mine = ec.generate_private_key(ec.SECP256R1())
    now = datetime.now(UTC)
    usage = dict.fromkeys(
        ("content_commitment", "data_encipherment", "key_agreement", "key_cert_sign"),
        False,
    )
    usage |= dict.fromkeys(("crl_sign", "encipher_only", "decipher_only"), False)
    # The CN is the first name however long (spec 373): RFC 5280's 64 is an upper bound clients do not enforce, and
    # a 63-character label alone makes a valid DNS name past it, so cryptography's check is warned, not raised
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        common = [x509.NameAttribute(NameOID.COMMON_NAME, names[0], _validate=False)]
    made = (
        x509.CertificateBuilder()
        .subject_name(x509.Name(common))
        .issuer_name(ca.subject)
        .public_key(mine.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(hours=1))
        .not_valid_after(
            min(
                now - timedelta(hours=1) + timedelta(days=LEAF_DAYS),
                ca.not_valid_after_utc,
            )
        )
        .add_extension(
            x509.SubjectAlternativeName([_san(each) for each in names]),
            critical=False,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(digital_signature=True, key_encipherment=True, **usage),
            critical=True,
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(mine.public_key()), critical=False
        )
        .sign(signer, hashes.SHA256())
    )
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    pem = mine.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    conf.write_atomic(key, pem.decode())
    chain = made.public_bytes(serialization.Encoding.PEM) + ca.public_bytes(
        serialization.Encoding.PEM
    )
    conf.write_atomic(cert, chain.decode())
    return str(cert), str(key), True


def _reach(
    host: str, port: int, names: list[str], ca_cert: str | None
) -> tuple[bool, str]:
    """Doctor's line (spec 373): the listener reached for each name with a phone's checks, ok naming the first, or the
    one fix."""
    client = ssl.create_default_context()
    if ca_cert:  # a company intermediate is a trust anchor itself, as 3.13's default context already allows
        client.load_verify_locations(ca_cert)
        client.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    host = LOOPBACKS.get(host, host)
    ends = datetime.max.replace(tzinfo=UTC)
    for name in names:
        try:
            with (
                socket.create_connection((host, port), timeout=5) as raw,
                client.wrap_socket(raw, server_hostname=name) as link,
            ):
                got = link.getpeercert() or {}
        except ssl.SSLCertVerificationError as err:
            if err.verify_code in {
                62,
                64,
            }:  # X509_V_ERR_HOSTNAME_MISMATCH, IP_ADDRESS_MISMATCH
                return (
                    False,
                    f"the cert lacks {name}: fix [board] names or the company's cert",
                )
            why = f"{err.verify_message}: [board] cert must hold the leaf followed by its intermediates"
            return False, f"{why}, or ca_cert the company CA"
        except OSError as err:
            return (
                False,
                f"no listener on {host}:{port} ({err.strerror or err}): rudnik service install",
            )
        after = got.get("notAfter")
        if isinstance(after, str):
            ends = min(
                ends, datetime.fromtimestamp(ssl.cert_time_to_seconds(after), UTC)
            )
    if ends - datetime.now(UTC) < timedelta(days=WARN_DAYS):
        return (
            False,
            f"the cert ends {ends:%Y-%m-%d}: get a new one from the company (or restart, with ca_cert)",
        )
    return True, f"ok {names[0]} until {ends:%Y-%m-%d}"


def names() -> list[str]:
    """The names config.toml's `[board] names` lets the board answer to besides the loopback ones (spec 313); an address
    in its canonical spelling, as its IP SAN and a Host header hold it (spec 373)."""
    found = _table().get("names")
    listed: list[object] = found if isinstance(found, list) else []  # pyright: ignore[reportUnknownVariableType]
    return [_canon(each) for each in listed if isinstance(each, str)]


def _canon(name: str) -> str:
    try:
        return str(ipaddress.ip_address(name))
    except ValueError:
        return name


def _table() -> conf.Table:
    return found if conf.is_table(found := conf.load().get("board")) else {}


def _made() -> tuple[str, str, bool] | None:
    """The leaf made from `[board] ca_cert` and `ca_key` (spec 373), and whether it is new; None without them."""
    table = _table()
    ca_cert, ca_key = table.get("ca_cert"), table.get("ca_key")
    if ca_cert is None and ca_key is None:
        return None
    if table.get("cert") is not None or table.get("key") is not None:
        raise cli.Refused(
            "board: [board] takes cert and key, or ca_cert and ca_key, not both"
        )
    if not (isinstance(ca_cert, str) and isinstance(ca_key, str)):
        raise cli.Refused("board: [board] ca_cert and ca_key are both PEM paths")
    return leaf(ca_cert, ca_key, names())


def _renew(context: ssl.SSLContext) -> None:
    """Once a day, a new leaf from the CA when the kept one is due, loaded for the next handshakes (spec 373)."""
    while True:
        time.sleep(24 * 3600)
        try:
            if (made := _made()) and made[2]:
                context.load_cert_chain(made[0], made[1])
        except (cli.Refused, OSError, ssl.SSLError) as err:
            print(f"rudnik board: {cli.one_line(str(err))}", flush=True)


def check() -> tuple[bool, str] | None:
    """Doctor's `plugin-board-check` (spec 373): None without `[board] listen`, else whether a phone reaches it."""
    table = _table()
    listen, ca_cert = table.get("listen"), table.get("ca_cert")
    host, _, port = str(listen).rpartition(":")
    if listen is None or not port.isdigit():
        return None
    host = host.strip("[]")
    return _reach(
        host,
        int(port),
        names() or [host],
        ca_cert if isinstance(ca_cert, str) else None,
    )


def serving() -> tuple[tuple[str, int], ssl.SSLContext] | None:
    """`[board] listen`'s address and a TLS context with its cert and key, checked (spec 372); None without a listen.
    With `ca_cert` and `ca_key`, the cert and key are the leaf made from them (spec 373)."""
    table = _table()
    listen, cert, key = (table.get(each) for each in ("listen", "cert", "key"))
    if listen is None:
        return None
    if ours := _made():
        cert, key = ours[0], ours[1]
    host, _, port = str(listen).rpartition(":")
    if not (isinstance(cert, str) and isinstance(key, str) and port.isdigit()):
        raise cli.Refused("board: [board] listen needs a host:port, cert and key")
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    try:  # the password callable fails an encrypted key; it never prompts
        context.load_cert_chain(cert, key, password=lambda: b"")
        made = x509.load_pem_x509_certificate(Path(cert).read_bytes())
        sans = made.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    except (OSError, ValueError, x509.ExtensionNotFound) as err:
        raise cli.Refused(f"board: [board] cert and key do not load: {err}") from err
    named = {each.lower() for each in sans.value.get_values_for_type(x509.DNSName)}
    named |= {str(each) for each in sans.value.get_values_for_type(x509.IPAddress)}
    wild = [(each.lower(), "*." + each.partition(".")[2].lower()) for each in names()]
    if missing := [each for each, parent in wild if not {each, parent} & named]:
        raise cli.Refused(f"board: [board] cert does not name {', '.join(missing)}")
    if made.not_valid_after_utc <= datetime.now(UTC):
        raise cli.Refused(f"board: [board] cert ended {made.not_valid_after_utc}")
    if ours:  # spec 373: checked again once a day
        threading.Thread(target=_renew, args=(context,), daemon=True).start()
    return (host, int(port)), context
