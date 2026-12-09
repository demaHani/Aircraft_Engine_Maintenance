# FILE PURPOSE: tests account management by administrators: create, edit, disable, password reset, and the rules that protect accounts.
# The shared test password and base class, and the administrator's username.
from tests.base import PASSWORD, AppTestCase
# The administrator's username, used to sign in and to look up the admin's id.
from tests.support.harness import ADMIN


# Tests of the administrator's account pages (through the API).
class UserManagementTests(AppTestCase):
    # The list has the three accounts; an edit changes the name and the role.
    def test_admin_creates_lists_and_edits_users(self):
        # Ask the API for every account.
        listing = self.admin.get("/api/users").get_json()["users"]
        # The three seeded accounts must all be present, by username.
        self.assertEqual({u["username"] for u in listing}, {"admin", "eng1", "sup1"})
        # Look up the engineer's id for the edit.
        uid = self.user_id("eng1")
        # Change the engineer's name and role.
        edited = self.admin.patch(f"/api/users/{uid}", {"name": "Renamed Engineer", "role": "supervisor"})
        # The change must succeed.
        self.assertEqual(edited.status_code, 200)
        # The new name is returned.
        self.assertEqual(edited.get_json()["user"]["name"], "Renamed Engineer")
        # The new role is returned.
        self.assertEqual(edited.get_json()["user"]["role"], "supervisor")

    # A username that differs only in capitals is a duplicate, refused with 409.
    def test_duplicate_username_rejected_case_insensitively(self):
        # Try to create "ENG1" when "eng1" already exists.
        resp = self.admin.post("/api/users", {"name": "Dup User", "username": "ENG1", "password": PASSWORD, "role": "engineer"})
        # Refused as a duplicate.
        self.assertEqual(resp.status_code, 409)

    # Each bad input (short name, short username, short password, unknown role, bad e-mail) is refused with 422.
    def test_validation_errors(self):
        # The five bad payloads to try.
        bad = [
            {"name": "A", "username": "okname", "password": PASSWORD, "role": "engineer"},
            {"name": "Valid Name", "username": "x", "password": PASSWORD, "role": "engineer"},
            {"name": "Valid Name", "username": "okname", "password": "short", "role": "engineer"},
            {"name": "Valid Name", "username": "okname", "password": PASSWORD, "role": "pilot"},
            {"name": "Valid Name", "username": "okname", "password": PASSWORD, "role": "engineer", "email": "nope"},
        ]
        # Check every bad payload in turn.
        for payload in bad:
            # Each must be refused with 422.
            self.assertEqual(self.admin.post("/api/users", payload).status_code, 422, payload)

    # Disabling then enabling changes the status, and the account itself is kept.
    def test_disable_then_enable_keeps_history(self):
        # Look up the engineer's id.
        uid = self.user_id("eng1")
        # Disable the account and check the new status.
        self.assertEqual(self.admin.post(f"/api/users/{uid}/disable").get_json()["user"]["status"], "Disabled")
        # Enable it again and check the status.
        self.assertEqual(self.admin.post(f"/api/users/{uid}/enable").get_json()["user"]["status"], "Active")
        # The row still exists: nothing was deleted.
        self.assertEqual(self.c.db.query_one("SELECT COUNT(*) AS n FROM users WHERE id = ?", (uid,))["n"], 1)

    # The only administrator cannot disable or demote themselves (409).
    def test_admin_cannot_disable_self_or_demote_last_admin(self):
        # The administrator's own id.
        me = self.user_id(ADMIN[0])
        # Disabling yourself is refused.
        self.assertEqual(self.admin.post(f"/api/users/{me}/disable").status_code, 409)
        # Demoting the last administrator is refused.
        self.assertEqual(self.admin.patch(f"/api/users/{me}", {"role": "engineer"}).status_code, 409)

    # A password reset works: the old password is refused and the new one accepted.
    def test_password_reset_takes_effect(self):
        # Look up the engineer's id.
        uid = self.user_id("eng1")
        # The administrator resets the password.
        self.assertEqual(self.admin.patch(f"/api/users/{uid}", {"password": "BrandNew-Pass-9"}).status_code, 200)
        # A helper for building a fresh, signed-out client.
        from tests.support.harness import Api
        # The old password no longer works.
        self.assertEqual(Api(self.app).login("eng1", PASSWORD).status_code, 401)
        # The new password works.
        self.assertEqual(Api(self.app).login("eng1", "BrandNew-Pass-9").status_code, 200)

    # The audit record names the administrator who disabled the account.
    def test_admin_actions_are_audited_with_the_admin_identity(self):
        # Disable the engineer to create an audit entry.
        self.admin.post(f"/api/users/{self.user_id('eng1')}/disable")
        # Read the audit row for that action.
        row = self.c.db.query_one("SELECT actor_name, actor_id FROM audit_events WHERE action = 'user.disabled'")
        # The recorded actor must be the administrator.
        self.assertEqual(row["actor_id"], self.user_id(ADMIN[0]))
