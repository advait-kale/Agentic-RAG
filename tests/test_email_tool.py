from app.agents.tools.email_tool import mail_to_doc

MAIL = {"id": "m1", "sender": "Prof <p@vit.ac.in>", "recipient": "me@x.com",
        "subject": "DA 2", "date": "2026-12-12", "body": "Submit DA 2 by Friday."}


def test_doc_has_header_body_and_stable_source():
    doc = mail_to_doc(MAIL)
    assert doc["source"] == "email:m1"
    assert doc["text"].startswith("From: Prof <p@vit.ac.in> | To: me@x.com | Subject: DA 2")
    assert "Submit DA 2 by Friday." in doc["text"]
    assert "Links:" not in doc["text"]


def test_links_are_appended():
    doc = mail_to_doc({**MAIL, "links": ["Portal: https://vtop.vit.ac.in/da", "https://x.com/a"]})
    assert doc["text"].endswith("Links:\n- Portal: https://vtop.vit.ac.in/da\n- https://x.com/a")
