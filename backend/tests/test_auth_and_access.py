# FILE PURPOSE: tests sign-in safety and access control: lockouts, the sign-in cookie, tokens, forged tokens, the
# cross-site request check, and role checks on every route.
# timedelta is a length of time, used to make tokens that have already expired.
from datetime import timedelta

# PyJWT builds tokens by hand, so tests can forge or tamper with them.
import jwt

# new_id and utc_now are used to build forged token claims; iso writes a moment as stored text.
from app.clock import iso, new_id, utc_now
# The shared test password, the base class and the test client.
from tests.base import PASSWORD, AppTestCase
# The sign-in helpers, the admin's credentials, and the builders of a separate test app.
from tests.support.harness import ADMIN, Api, create_admin, make_app


# Sign-in tests: messages, lockouts, disabled accounts and password storage.
class LoginTests(AppTestCase):
    # A correct sign-in returns the user, without any password text and without the token (it is in the cookie).
    def test_login_returns_the_user_without_secrets(self):
        # Sign in as the engineer with the right password.
        resp = Api(self.app).login("eng1", PASSWORD)
        # Read the answer body.
        body = resp.get_json()
        # The sign-in succeeds.
        self.assertEqual(resp.status_code, 200)
        # The role comes back as engineer.
        self.assertEqual(body["user"]["role"], "engineer")
        # The password never appears in the answer.
        self.assertNotIn("password", str(body).lower())
        # The body holds only the user: the token travels in the HttpOnly cookie, out of reach of page scripts.
        self.assertEqual(list(body), ["user"])

    # A wrong password and an unknown username must produce the identical message (no hints).
    def test_wrong_password_and_unknown_user_give_same_message(self):
        # A wrong password for a real user.
        a = Api(self.app).login("eng1", "wrong-password").get_json()["error"]["message"]
        # A wrong password for an unknown user.
        b = Api(self.app).login("nobody", "wrong-password").get_json()["error"]["message"]
        # Both messages must be identical, so usernames cannot be guessed.
        self.assertEqual(a, b)

    # Five wrong passwords lock the account, even when the next password is correct.
    def test_account_locks_after_repeated_failures_even_with_correct_password(self):
        # One client trying repeatedly.
        api = Api(self.app)
        # Five wrong attempts in a row.
        for _ in range(5):
            # Each is refused: 401.
            self.assertEqual(api.login("eng1", "bad-password").status_code, 401)
        # The answer while locked.
        locked = api.login("eng1", PASSWORD)
        # Status 423 = locked.
        self.assertEqual(locked.status_code, 423)
        # The pause has just started, so the message asks to wait the whole 15 minutes.
        self.assertIn("Try again in 15 minutes.", locked.get_json()["error"]["message"])
        # Move the end of the pause to 30 seconds from now, as if most of the wait had passed.
        self.c.db.execute("UPDATE login_throttle SET locked_until = ?", (iso(utc_now() + timedelta(seconds=30)),))
        # The message now gives the time still to wait, rounded up to one minute (singular).
        self.assertIn("Try again in 1 minute.", api.login("eng1", PASSWORD).get_json()["error"]["message"])

    # The lock message is the same for a real and an unknown username, so nothing reveals which exist.
    def test_the_lock_reveals_nothing_about_which_usernames_exist(self):
        # A client on a different device address.
        attacker = Api(self.app, client_address="203.0.113.9")
        # Remember each username's reply.
        replies = {}
        # Try the real user and an unknown user.
        for username in ("eng1", "no-such-user"):
            # Repeat the failures to reach the limit.
            for _ in range(5):
                # Count one failed sign-in.
                attacker.login(username, "bad-password")
            # The last attempt records the reply.
            resp = attacker.login(username, "bad-password")
            # Save the status and message for this username.
            replies[username] = (resp.status_code, resp.get_json()["error"]["message"])
        # Both replies are identical.
        self.assertEqual(replies["eng1"], replies["no-such-user"])
        # The real user is locked: 423.
        self.assertEqual(replies["eng1"][0], 423)

    # Failures from one device do not lock the real user out from another device.
    def test_guessing_from_one_place_cannot_lock_the_real_user_out(self):
        # A client at a fixed device address.
        attacker = Api(self.app, client_address="203.0.113.9")
        # Fail six times for the administrator.
        for _ in range(6):
            # Each failed attempt is counted.
            attacker.login(ADMIN[0], "bad-password")
        # The correct password is refused while locked: 423.
        self.assertEqual(attacker.login(*ADMIN).status_code, 423)
        # Another device is not locked, and can sign in.
        self.assertEqual(Api(self.app, client_address="198.51.100.7").login(*ADMIN).status_code, 200)

    # A disabled account cannot sign in, and the message says so.
    def test_disabled_account_cannot_log_in(self):
        # Disable the engineer's account.
        self.admin.post(f"/api/users/{self.user_id('eng1')}/disable")
        # Try to sign in with the right password.
        resp = Api(self.app).login("eng1", PASSWORD)
        # Refused: 401.
        self.assertEqual(resp.status_code, 401)
        # The message says the account is disabled.
        self.assertIn("disabled", resp.get_json()["error"]["message"])

    # Each password hash is unique (salted), and contains neither the password nor the admin password.
    def test_passwords_are_stored_salted_and_hashed(self):
        # Read every stored password hash.
        rows = self.c.db.query_all("SELECT password_hash FROM users")
        # Keep only the hash text.
        hashes = [r["password_hash"] for r in rows]
        # Every hash is different, even when passwords are equal.
        self.assertEqual(len(set(hashes)), len(hashes))
        # Check each stored hash.
        for h in hashes:
            # The plain password never appears in a hash.
            self.assertNotIn(PASSWORD, h)
            # The administrator's password never appears in a hash.
            self.assertNotIn(ADMIN[1], h)


# Token and cookie tests: the cookie's protections, sign-out, the app's header, and refused tokens.
class TokenTests(AppTestCase):
    # No demo engines are needed for these tests.
    seed = False

    # Builds a token with chosen claims, signed with the real secret; any claim can be overridden.
    def forge(self, **claims) -> str:
        # Build a token with the engineer's id and role.
        payload = {"sub": self.user_id("eng1"), "role": "engineer", "iat": utc_now(), "jti": new_id(),
                   "exp": utc_now() + timedelta(minutes=5), **claims}
        # Sign the token with the real secret key.
        return jwt.encode(payload, self.c.settings.secret_key, algorithm="HS256")

    # The sign-in cookie is out of reach of page scripts and of other sites, and lasts until the browser closes.
    def test_the_sign_in_travels_in_an_http_only_cookie(self):
        # The cookie the server sets at sign-in.
        cookie = Api(self.app).login("eng1", PASSWORD).headers["Set-Cookie"]
        # HttpOnly: no script can read it. SameSite=Strict: no other site's request carries it. Path=/api: only API
        # requests carry it.
        for part in ("aeroguard_session=", "HttpOnly", "SameSite=Strict", "Path=/api"):
            # Each protection is in the cookie.
            self.assertIn(part, cookie)
        # No expiry date (the browser forgets it when it closes), and not HTTPS-only on this plain-HTTP test server.
        for part in ("Expires", "Max-Age", "Secure"):
            # None of these is set.
            self.assertNotIn(part, cookie)

    # Over HTTPS, and whenever SESSION_COOKIE_SECURE is on (an HTTPS proxy in front), the cookie is HTTPS-only.
    def test_the_cookie_is_https_only_over_https(self):
        # A request that reaches the app over HTTPS directly.
        direct = Api(self.app).client.post("/api/auth/login", base_url="https://localhost",
                                           json={"username": "eng1", "password": PASSWORD},
                                           headers={"X-Requested-With": "AeroGuard"})
        # The cookie is marked Secure.
        self.assertIn("Secure", direct.headers["Set-Cookie"])
        # A separate installation with the setting on, reached over plain HTTP (as behind a proxy).
        app = make_app(session_cookie_secure=True)
        # Its first administrator.
        create_admin(app)
        # The cookie is marked Secure there too.
        self.assertIn("Secure", Api(app).login(*ADMIN).headers["Set-Cookie"])
        # Close that installation's database.
        app.extensions["aeroguard"].db.close()

    # A request that changes data must carry the app's header; the cookie alone (all a forged cross-site request
    # could rely on) is refused, and nothing changes.
    def test_change_requests_need_the_app_header(self):
        # A sign-in without the header is refused before any password check: 403 with a clear message.
        resp = self.app.test_client().post("/api/auth/login", json={"username": "eng1", "password": PASSWORD})
        # Refused: 403.
        self.assertEqual(resp.status_code, 403)
        # The message names the reason.
        self.assertIn("did not come from the AeroGuard app", resp.get_json()["error"]["message"])
        # A new account, sent with the administrator's cookie but without the header, or with a different value.
        new_user = {"name": "Forged", "username": "forged", "password": PASSWORD, "role": "admin"}
        # Each header set in turn: none, then a wrong value.
        for headers in ({}, {"X-Requested-With": "XMLHttpRequest"}):
            # Both are refused: 403.
            self.assertEqual(self.admin.client.post("/api/users", json=new_user, headers=headers).status_code, 403)
        # No account was created.
        self.assertIsNone(self.c.db.query_one("SELECT id FROM users WHERE username = 'forged'"))
        # Reading needs no header: the same cookie lists the accounts.
        self.assertEqual(self.admin.client.get("/api/users").status_code, 200)

    # "Who is signed in?" answers null, not an error, when the browser has no working sign-in.
    def test_me_answers_null_without_a_working_sign_in(self):
        # A browser without a cookie.
        anon = Api(self.app)
        # The answer for nobody: 200 with a null user.
        resp = anon.get("/api/auth/me")
        # Status 200 and {"user": null}.
        self.assertEqual((resp.status_code, resp.get_json()), (200, {"user": None}))
        # A signed-in browser gets its account.
        self.assertEqual(self.engineer.get("/api/auth/me").get_json()["user"]["username"], "eng1")
        # A browser holding an expired token.
        anon.use_token(self.forge(exp=utc_now() - timedelta(seconds=1)))
        # Nobody is signed in.
        self.assertIsNone(anon.get("/api/auth/me").get_json()["user"])
        # The stale cookie was removed from the browser.
        self.assertIsNone(anon.token)

    # After sign-out the cookie is gone and a kept copy of the token is refused; a new sign-in works again.
    def test_logout_revokes_the_token_immediately(self):
        # A copy of the engineer's token, as someone who copied it would hold it.
        copy = self.engineer.token
        # Sign out.
        self.assertEqual(self.engineer.post("/api/auth/logout").status_code, 200)
        # The sign-out removed the cookie from the browser.
        self.assertIsNone(self.engineer.token)
        # Present the copied token again.
        self.engineer.use_token(copy)
        # Use it on a protected route.
        resp = self.engineer.get("/api/meta")
        # The signed-out token is refused: 401.
        self.assertEqual(resp.status_code, 401)
        # The message says the user has signed out.
        self.assertIn("signed out", resp.get_json()["error"]["message"])
        # Signing out again with the revoked copy still succeeds, and the audit trail holds one sign-out.
        self.assertEqual(self.engineer.post("/api/auth/logout").status_code, 200)
        # One sign-out event.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM audit_events WHERE action = 'auth.logout'")["n"], 1)
        # A new sign-in works after signing out.
        self.assertEqual(self.api_for("eng1", PASSWORD).get("/api/meta").status_code, 200)

    # Signing out always succeeds and always removes the cookie, whatever state the token is in.
    def test_signing_out_always_ends_the_browser_sign_in(self):
        # A browser without a cookie can sign out: 200.
        anon = Api(self.app)
        # Nothing to end, and still a success.
        self.assertEqual(anon.post("/api/auth/logout").status_code, 200)
        # A browser holding an expired token.
        anon.use_token(self.forge(exp=utc_now() - timedelta(seconds=1)))
        # The sign-out succeeds...
        self.assertEqual(anon.post("/api/auth/logout").status_code, 200)
        # ...and removes the cookie.
        self.assertIsNone(anon.token)
        # A token whose account was disabled meanwhile is still revoked, so re-enabling the account does not revive it.
        copy = self.engineer.token
        # Disable the engineer.
        self.admin.post(f"/api/users/{self.user_id('eng1')}/disable")
        # The engineer's browser signs out.
        self.assertEqual(self.engineer.post("/api/auth/logout").status_code, 200)
        # The account is enabled again.
        self.admin.post(f"/api/users/{self.user_id('eng1')}/enable")
        # Present the old token.
        self.engineer.use_token(copy)
        # It stays signed out.
        self.assertIn("signed out", self.engineer.get("/api/meta").get_json()["error"]["message"])

    # A valid forged token works; an expired one is refused with "expired"; a token signed with another key is refused.
    def test_expired_and_invalid_tokens_are_rejected(self):
        # A client that will use hand-made tokens.
        api = Api(self.app)
        # A token made with the right key is accepted.
        api.use_token(self.forge())
        # The valid token gets 200.
        self.assertEqual(api.get("/api/meta").status_code, 200)
        # A token that expired one second ago.
        api.use_token(self.forge(exp=utc_now() - timedelta(seconds=1)))
        # Use the expired token.
        resp = api.get("/api/meta")
        # Refused: 401.
        self.assertEqual(resp.status_code, 401)
        # The message says the session expired.
        self.assertIn("expired", resp.get_json()["error"]["message"])
        # A malformed token, and a token signed with a different secret, must both be refused.
        for token in ("not.a.token", jwt.encode({"sub": "x", "exp": utc_now() + timedelta(minutes=5), "jti": "j"},
                                                "another-secret-another-secret-0000", algorithm="HS256")):
            # Use a token signed with a different key.
            api.use_token(token)
            # It must be refused: 401.
            self.assertEqual(api.get("/api/meta").status_code, 401)


# Access tests: every protected route needs a token, and each role is limited to its own routes.
class AccessControlTests(AppTestCase):
    # Calling every protected route without a token must give 401.
    def test_every_protected_route_requires_a_token(self):
        # An anonymous client.
        anon = Api(self.app)
        # Each protected route in turn.
        for method, url in [("GET", "/api/users"), ("GET", "/api/engines"),
                            ("GET", "/api/fleet/summary"), ("GET", "/api/notifications"), ("GET", "/api/meta"),
                            ("GET", "/api/alert-rules"), ("GET", "/api/engines/FD001_1/report.pdf"),
                            ("GET", "/api/batches"), ("POST", "/api/batches"), ("GET", "/api/batches/template.csv"),
                            ("GET", "/api/system/status"), ("GET", "/api/alerts")]:
            # Each route must refuse the anonymous client with 401.
            self.assertEqual(anon.call(method, url).status_code, 401, url)

    # A token that is not a token at all is refused.
    def test_forged_token_is_rejected(self):
        # A client holding a broken token.
        anon = Api(self.app)
        # The token is not a valid token at all.
        anon.use_token("not.a.token")
        # Refused: 401.
        self.assertEqual(anon.get("/api/meta").status_code, 401)

    # Each (user, action) pair in the list must be refused with the expected status (403 = wrong role).
    def test_roles_are_enforced_on_the_server(self):
        # Cases: which role may call which route.
        cases = [
            (self.engineer, "GET", "/api/users", 403),
            (self.supervisor, "GET", "/api/users", 403),
            (self.engineer, "GET", "/api/fleet/summary", 403),
            (self.engineer, "POST", "/api/fleet/analysis", 403),
            (self.admin, "POST", "/api/fleet/analysis", 403),
            (self.admin, "POST", "/api/engines/FD001_1/analyses", 403),
            (self.supervisor, "POST", "/api/engines/FD001_1/maintenance", 403),
            (self.admin, "POST", "/api/engines/FD001_1/maintenance", 403),
            (self.engineer, "GET", "/api/alert-rules", 403),
            (self.supervisor, "PATCH", "/api/alert-rules/x", 403),
            (self.engineer, "GET", "/api/batches", 403),
            (self.supervisor, "GET", "/api/system/status", 403),
            (self.supervisor, "GET", "/api/alerts", 403),
        ]
        # Check each case.
        for api, method, url, expected in cases:
            # Write requests need a JSON body; GET requests have none.
            self.assertEqual(api.call(method, url, json={} if method != "GET" else None).status_code, expected,
                             f"{method} {url}")

    # The administrator can look at every fleet page (read-only), but the test does not change them.
    def test_administrators_can_review_the_fleet_read_only(self):
        # Routes that engineers and admins can read.
        for url in ("/api/engines", "/api/engines/FD001_1", "/api/fleet/summary", "/api/fleet/attention",
                    "/api/engines/FD001_1/telemetry/sensor_3", "/api/engines/FD001_1/analyses", "/api/reports"):
            # The administrator can read each route: 200.
            self.assertEqual(self.admin.get(url).status_code, 200, url)

    # Disabling an account stops its existing token at once.
    def test_disabling_a_user_blocks_their_existing_token_immediately(self):
        # The engineer can still read engines.
        self.assertEqual(self.engineer.get("/api/engines").status_code, 200)
        # Disable the engineer's account.
        self.admin.post(f"/api/users/{self.user_id('eng1')}/disable")
        # The engineer's old token is refused: 401.
        self.assertEqual(self.engineer.get("/api/engines").status_code, 401)

    # Changing a user's role stops the old token at once.
    def test_role_change_invalidates_old_token(self):
        # Change the engineer's role to supervisor.
        self.admin.patch(f"/api/users/{self.user_id('eng1')}", {"role": "supervisor"})
        # The engineer's old token is refused: 401.
        self.assertEqual(self.engineer.get("/api/engines").status_code, 401)

    # Every response carries the browser-security headers, even an error response.
    def test_security_headers_present(self):
        resp = Api(self.app).client.get("/api/meta")  # refused without sign-in, and still sent with the headers
        # The security headers are on a rejected request too.
        self.assertEqual(resp.status_code, 401)
        # The nosniff header is set.
        self.assertEqual(resp.headers["X-Content-Type-Options"], "nosniff")
        # Frames are denied.
        self.assertEqual(resp.headers["X-Frame-Options"], "DENY")
        # The API policy blocks everything.
        self.assertIn("default-src 'none'", resp.headers["Content-Security-Policy"])

    # The platform status is for administrators only, and reports the expected defaults.
    def test_platform_status_is_for_administrators_only(self):
        # Engineers may not read system status: 403.
        self.assertEqual(self.engineer.get("/api/system/status").status_code, 403)
        # The administrator reads the status.
        status = self.admin.get("/api/system/status").get_json()
        # Database ok, template wording, e-mail disabled.
        self.assertEqual((status["database"], status["narrator"], status["email"]), ("ok", "template", "disabled"))
        # The engine count is 32.
        self.assertEqual(status["counts"]["engines"], 32)
