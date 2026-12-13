from types import SimpleNamespace

from GmailAPI import GmailAPI


def msg(plain=None, html=None):
    return SimpleNamespace(plain=plain, html=html)


def test_html_is_converted_to_text():
    body = GmailAPI().clean_body(msg(html="<html><body><p>Hi <b>there</b></p><div>Bye</div></body></html>"))
    assert "<" not in body
    assert body == "Hi there Bye"


def test_plain_preferred_over_html():
    assert GmailAPI().clean_body(msg(plain="plain text", html="<p>html</p>")) == "plain text"


def test_zero_width_chars_and_whitespace_removed():
    body = GmailAPI().clean_body(msg(plain="  Hello​\n\n\t wor﻿ld ­ "))
    assert body == "Hello world"


def test_empty_message_gives_empty_string():
    assert GmailAPI().clean_body(msg()) == ""


def test_client_is_not_created_on_init():
    # No OAuth flow should run until client() is called.
    assert GmailAPI().gmail is None
