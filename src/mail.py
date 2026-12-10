import json

RESEND_URL = "https://api.resend.com/emails"
SENDER = "gitrepo.co.nz <noreply@gitrepo.co.nz>"


class EmailFailed(Exception):
    pass


def resend_mailer(api_key: str, post):
    async def send(to: str, subject: str, text: str) -> None:
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        body = json.dumps({"from": SENDER, "to": [to], "subject": subject, "text": text})
        response = await post(RESEND_URL, headers, body)
        if not 200 <= response.status < 300:
            raise EmailFailed(f"Resend answered {response.status}")

    return send