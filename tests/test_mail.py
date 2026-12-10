import json
from types import SimpleNamespace

import pytest

from mail import RESEND_URL, EmailFailed, resend_mailer

pytestmark = pytest.mark.anyio


class FakePost:
    def __init__(self, status):
        self.status = status
        self.calls = []

    async def __call__(self, url, headers, body):
        self.calls.append((url, headers, json.loads(body)))
        return SimpleNamespace(status=self.status)


async def test_sends_to_resend():
    post = FakePost(200)
    await resend_mailer("re_test", post)("admin@example.com", "Hi", "Code 123456")
    url, headers, body = post.calls[0]
    assert url == RESEND_URL
    assert headers["Authorization"] == "Bearer re_test"
    assert body["to"] == ["admin@example.com"]
    assert body["subject"] == "Hi"


async def test_resend_error_raises():
    with pytest.raises(EmailFailed):
        await resend_mailer("re_test", FakePost(403))("admin@example.com", "Hi", "x")