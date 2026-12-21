"""
Check the Apache config the backend's access checks rely on.

The backend trusts X-Forwarded-User (who is signed in) and the X-DJ-Network /
X-Station-Office-Network headers (which network a guest is on) because Apache
removes any client-sent values before setting its own. If either staff VirtualHost
stopped removing them, anyone could claim to be any user.
"""

from pathlib import Path

import pytest

SITES = Path(__file__).resolve().parents[3] / "apache" / "sites"

# The Define prefix in apache/confs/kalx-variables.conf for each site file's
# environment.
NETWORK_PREFIX = {
    "staff.conf": "KALX_",
    "auth.conf": "KALX_",
    "staff.stage.conf": "KALXSTAGE_",
    "auth.stage.conf": "KALXSTAGE_",
}

STRIPPED_HEADERS = [
    "X-Forwarded-User",
    "X-Forwarded-For",
    "X-DJ-Network",
    "X-Station-Office-Network",
]


@pytest.mark.parametrize("conf", ["staff.conf", "staff.stage.conf"])
def test_staff_site_strips_client_identity_headers(conf):
    lines = [line.strip() for line in (SITES / conf).read_text().splitlines()]

    for header in STRIPPED_HEADERS:
        assert f"RequestHeader unset {header} early" in lines, f"{conf}: {header}"
    # X-Forwarded-User is only ever set from a signed-in OIDC session.
    assert (
        'RequestHeader set X-Forwarded-User "%{OIDC_CLAIM_email}e" env=OIDC_CLAIM_email'
        in lines
    )


@pytest.mark.parametrize("conf", ["staff.conf", "staff.stage.conf"])
def test_staff_site_proxies_short_links(conf):
    text = (SITES / conf).read_text()
    lines = [line.strip() for line in text.splitlines()]

    assert any(line.startswith("ProxyPass        /go/ http://127.0.0.1:") for line in lines)
    # DJ studio computers can follow short links instead of being sent to the
    # DJ view
    assert "RewriteCond %{REQUEST_URI} !^/go/" in lines
    # Only DJ studio computers, which can't sign in, skip the Google login; the
    # backend then tells them short links don't work there. Everyone else,
    # the station office included, signs in first.
    prefix = NETWORK_PREFIX[conf]
    block = text.split("<Location /go/>")[1].split("</Location>")[0]
    assert f"<If \"-R '${{{prefix}DJ_STUDIO_NETWORK}}'\">" in block
    assert f"${{{prefix}STATION_OFFICE_NETWORK}}" not in block
    assert block.count("OIDCUnAuthAction pass") == 1
    assert block.index("OIDCUnAuthAction pass") > block.index("<If ")
    assert block.index("OIDCUnAuthAction pass") < block.index("</If>")


@pytest.mark.parametrize("conf", ["staff.conf", "staff.stage.conf"])
def test_station_office_rewrite_reaches_guest_location(conf):
    lines = [line.strip() for line in (SITES / conf).read_text().splitlines()]

    # Without PT, <Location> blocks still see /pass-giveaway/..., so station
    # office guests fall under <Location /> and get the Google login instead
    # of the <LocationMatch> for index.html that lets them through. The home
    # page (exactly /) is rewritten too, so guests can find the pass giveaway.
    assert "RewriteRule ^/(pass-giveaway/|$) /index.html [PT,L]" in lines


@pytest.mark.parametrize("conf", sorted(NETWORK_PREFIX))
def test_site_uses_its_own_environments_networks(conf):
    """Staging must not trust production's networks, nor production staging's."""
    text = (SITES / conf).read_text()
    other = "KALXSTAGE_" if NETWORK_PREFIX[conf] == "KALX_" else "KALX_"

    assert f"${{{NETWORK_PREFIX[conf]}DJ_STUDIO_NETWORK}}" in text
    for name in ["DJ_STUDIO_NETWORK", "STATION_OFFICE_NETWORK"]:
        assert f"${{{other}{name}}}" not in text, f"{conf}: {other}{name}"
