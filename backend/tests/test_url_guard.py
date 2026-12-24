import pytest

from app.services.ingestion.url_fetch import UrlRejected, validate_url


def resolver_for(*ips):
    return lambda host, port: list(ips)


def test_public_https_is_allowed():
    scheme, host, port, ip = validate_url("https://example.com/terms", resolver_for("93.184.215.14"))
    assert (scheme, host, port, ip) == ("https", "example.com", 443, "93.184.215.14")


@pytest.mark.parametrize("ip", [
    "127.0.0.1", "10.0.0.5", "192.168.1.10", "172.16.0.1", "169.254.169.254",  # metadata
    "0.0.0.0", "::1", "fc00::1", "fe80::1", "::ffff:127.0.0.1", "100.64.0.1",
])
def test_private_and_internal_addresses_are_blocked(ip):
    with pytest.raises(UrlRejected):
        validate_url("http://innocent.example/", resolver_for(ip))


def test_any_private_answer_blocks_the_host():
    with pytest.raises(UrlRejected):
        validate_url("http://mixed.example/", resolver_for("93.184.215.14", "10.0.0.1"))


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "gopher://example.com", "ftp://example.com/x",
    "http://user:pass@example.com/", "http://example.com:6333/collections",
    "http://localhost/", "http://db.internal/", "http:///nohost",
])
def test_bad_schemes_ports_and_hosts(url):
    with pytest.raises(UrlRejected):
        validate_url(url, resolver_for("93.184.215.14"))
