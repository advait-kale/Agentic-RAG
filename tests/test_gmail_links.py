from types import SimpleNamespace

import pytest

from GmailAPI import GmailAPI

pytestmark = pytest.mark.skipif(not hasattr(GmailAPI, "extract_links"),
                                reason="GmailAPI.extract_links not added yet")


def msg(plain=None, html=None):
    return SimpleNamespace(plain=plain, html=html)


def test_html_links_keep_their_label():
    html = '<p>Fill the <a href="https://forms.gle/abc">registration form</a> by Friday.</p>'
    assert GmailAPI().extract_links(msg(html=html)) == ["registration form: https://forms.gle/abc"]


def test_plain_text_urls_are_found_and_trailing_dot_dropped():
    links = GmailAPI().extract_links(msg(plain="Portal: https://vtop.vit.ac.in/da. Thanks"))
    assert links == ["https://vtop.vit.ac.in/da"]


def test_junk_duplicates_and_non_http_are_dropped():
    html = ('<a href="https://x.com/a">A</a><a href="https://x.com/a">again</a>'
            '<a href="https://x.com/unsubscribe?u=1">Unsubscribe</a>'
            '<a href="mailto:hr@x.com">Mail us</a>'
            '<a href="https://x.com/logo.png">logo</a>')
    assert GmailAPI().extract_links(msg(html=html)) == ["A: https://x.com/a"]


def test_limit_is_respected():
    plain = " ".join(f"https://x.com/{i}" for i in range(20))
    assert len(GmailAPI().extract_links(msg(plain=plain), limit=3)) == 3
