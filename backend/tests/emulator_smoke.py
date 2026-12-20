"""Exercise the loopback Compose stack without real Google credentials."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError


def check(email: str, expected: int):
    identity = {"sub": email, "email": email, "email_verified": True}
    payload = {"postBody": urlencode({"providerId":"google.com", "id_token":json.dumps(identity)}),
               "requestUri":"http://localhost", "returnSecureToken": True}
    req = Request("http://127.0.0.1:9099/identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?key=demo",
                  json.dumps(payload).encode(), {"Content-Type":"application/json"})
    with urlopen(req, timeout=10) as response:
        token = json.load(response)["idToken"]
    req = Request("http://127.0.0.1:8000/api/v1/me", headers={"Authorization":"Bearer " + token})
    try:
        with urlopen(req, timeout=10) as response:
            assert response.status == expected
            assert json.load(response)["email"] == email
    except HTTPError as error:
        assert error.code == expected, error.code
    print(email, expected)


if __name__ == "__main__":
    check("smoke@iiti.ac.in", 200)
    check("smoke@evil-iiti.ac.in", 403)
