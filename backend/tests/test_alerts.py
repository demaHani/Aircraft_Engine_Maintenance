# FILE PURPOSE: tests the alert rules: when they fire, who receives them, acknowledgement, read state, and e-mail failures.
# new_id makes unique ids; now_iso gives the current time as text.
from app.clock import new_id, now_iso
# The alert and delivery repositories, used by tests that write rows directly.
from app.repositories.alerts import AlertRepository, DeliveryRepository
# The base test class and the fake AI runner.
from tests.base import AppTestCase
# The fake AI runner, so alert rules can be driven exactly.
from tests.support.stubs import StubRunner

# The engine most tests use.
ENGINE = "FD001_1"


# The alert tests. Each test uses the fake AI runner with a chosen RUL and anomaly flag.
class AlertTests(AppTestCase):
    # Use the fake AI runner with a healthy default RUL.
    def make_runner(self):
        # Use the fake AI runner with RUL 100.
        return StubRunner(rul=100.0)

    # Runs one analysis with the given RUL and anomaly flag and returns the saved assessment.
    def analyze(self, rul, anomaly=0, engine=ENGINE, api=None):
        # Set the fake's values for this run.
        self.c.runner.rul, self.c.runner.anomaly = rul, anomaly
        # Use the engineer unless another client is given.
        return (api or self.engineer).post(f"/api/engines/{engine}/analyses").get_json()["analysis"]

    # The notifications of a user, with the unread count.
    def inbox(self, api):
        # Read the signed-in user's notifications.
        return api.get("/api/notifications").get_json()

    # A healthy engine must raise no alert at all.
    def test_healthy_engine_raises_nothing(self):
        # Analyse a healthy engine: RUL 110 gives a Health Score far above the threshold, and Low risk.
        self.analyze(110)
        # The engineer's inbox is still empty for a healthy engine.
        self.assertEqual(self.inbox(self.engineer)["notifications"], [])

    # Health below 35 raises one alert for engineers and supervisors, but nothing for administrators.
    def test_low_health_alerts_engineers_and_supervisors_but_not_admins(self):
        self.analyze(40)  # health 58.0 -> High risk, above the 35 threshold
        # Health 58 and High risk fire neither default rule (below 35, or Critical), so no alert is raised.
        self.assertEqual(self.inbox(self.engineer)["notifications"], [])
        self.analyze(15, engine="FD001_2")  # health 38.4 -> Critical risk rule fires
        # Both engineer and supervisor get exactly one alert, for FD001_2.
        for api in (self.engineer, self.supervisor):
            # Read the inbox of the given user.
            items = self.inbox(api)["notifications"]
            # Exactly one notification is in the inbox.
            self.assertEqual(len(items), 1)
            # The alert is for the expected engine.
            self.assertEqual(items[0]["engineId"], "FD001_2")
        # The administrator receives no engine alert.
        self.assertEqual([n for n in self.inbox(self.admin)["notifications"] if n["kind"] == "engine"], [])

    # A very low health score with an anomaly fires both default rules.
    def test_health_threshold_rule(self):
        self.analyze(5, anomaly=1)  # health 3.5 -> both rules
        # Join all the notification texts for checking.
        messages = " | ".join(n["event"] for n in self.inbox(self.engineer)["notifications"])
        # The Health Score alert is present.
        self.assertIn("Health Score", messages)
        # The Critical risk alert is present.
        self.assertIn("Critical", messages)
        # Two alerts in total.
        self.assertEqual(len(self.inbox(self.engineer)["notifications"]), 2)

    # While an alert is open, the same condition raises no new one; after acknowledging, a new one appears.
    def test_no_duplicate_while_an_alert_is_open_and_new_alert_after_acknowledgement(self):
        # Analyse the engine with RUL 5 (an alert).
        self.analyze(5)
        # Analyse a second engine with RUL 4 (another alert).
        self.analyze(4)
        # Still only the two original alerts.
        self.assertEqual(len(self.inbox(self.engineer)["notifications"]), 2)
        # Acknowledge both.
        for n in self.inbox(self.engineer)["notifications"]:
            # Acknowledge the first alert: 200 means it worked.
            self.assertEqual(self.engineer.post(f"/api/alerts/{n['alertId']}/acknowledge").status_code, 200)
        # The condition is back, so two new alerts appear.
        self.analyze(3)
        # Acknowledging does not remove the notifications.
        self.assertEqual(len(self.inbox(self.engineer)["notifications"]), 4)

    # Acknowledging records who did it; a second acknowledgement is refused; other recipients see the result.
    def test_acknowledgement_is_recorded_once_and_visible_to_other_recipients(self):
        # Raise an alert for the engine.
        self.analyze(5)
        # The alert id of the first notification.
        alert_id = self.inbox(self.engineer)["notifications"][0]["alertId"]
        # Acknowledge it as the engineer.
        ack = self.engineer.post(f"/api/alerts/{alert_id}/acknowledge")
        # The acknowledgement names the engineer.
        self.assertEqual(ack.get_json()["acknowledgedBy"], "eng1 Tester")
        # The second acknowledgement is refused with 409 Conflict.
        self.assertEqual(self.engineer.post(f"/api/alerts/{alert_id}/acknowledge").status_code, 409)
        # The supervisor sees the same alert as acknowledged by the engineer.
        seen = next(n for n in self.inbox(self.supervisor)["notifications"] if n["alertId"] == alert_id)
        # The alert shows as acknowledged with the engineer's name.
        self.assertEqual((seen["status"], seen["acknowledgedBy"]), ("acknowledged", "eng1 Tester"))

    # A user who did not receive an alert cannot acknowledge it (they get "not found").
    def test_user_cannot_acknowledge_an_alert_they_did_not_receive(self):
        # Raise an alert for the engine.
        self.analyze(5)
        # Read the alert id.
        alert_id = self.inbox(self.engineer)["notifications"][0]["alertId"]
        # An administrator cannot acknowledge an alert they did not receive: 404.
        self.assertEqual(self.admin.post(f"/api/alerts/{alert_id}/acknowledge").status_code, 404)

    # The inbox lists the newest notifications, more on request, and its counts cover all of them, so the unread
    # badge is right however many notifications there are.
    def test_the_inbox_counts_every_notification_and_lists_more_on_request(self):
        # The two repositories and the engineer's id.
        alerts, deliveries, engineer = AlertRepository(self.c.db), DeliveryRepository(self.c.db), self.user_id("eng1")
        # Write 130 system notices for the engineer, oldest first.
        for i in range(130):
            # A new notice id.
            alert_id = new_id()
            # The notice.
            alerts.insert({"id": alert_id, "kind": "system", "severity": "Low", "message": f"notice {i}", "created_at": now_iso()})
            # Its in-app delivery to the engineer.
            deliveries.insert({"id": new_id(), "alert_id": alert_id, "recipient_id": engineer, "channel": "in_app",
                               "status": "delivered", "delivered_at": now_iso()})
        # The default list: the newest 100, with counts over all 130.
        first = self.inbox(self.engineer)
        # 100 listed, 130 unread, 130 in all.
        self.assertEqual((len(first["notifications"]), first["unread"], first["total"]), (100, 130, 130))
        # Newest first.
        self.assertEqual(first["notifications"][0]["event"], "notice 129")
        # Asking for 200 lists all 130, ending with the oldest, and starts with the same 100 as before.
        more = self.engineer.get("/api/notifications?limit=200").get_json()["notifications"]
        # All 130, the oldest last, and the first 100 unchanged.
        self.assertEqual((len(more), more[-1]["event"], more[:100]), (130, "notice 0", first["notifications"]))
        # Reading the oldest one, beyond the first 100...
        self.engineer.post(f"/api/notifications/{more[-1]['id']}/read")
        # ...lowers the unread count.
        self.assertEqual(self.inbox(self.engineer)["unread"], 129)
        # A limit that is not a whole number is refused with a clear message.
        self.assertEqual(self.engineer.get("/api/notifications?limit=all").get_json()["error"]["message"],
                         "limit must be a whole number.")

    # Read state belongs to each recipient separately.
    def test_read_state_is_per_recipient(self):
        # Raise an alert for the engine.
        self.analyze(5)
        # Read the first notification.
        first = self.inbox(self.engineer)["notifications"][0]
        # The engineer reads one notification.
        self.engineer.post(f"/api/notifications/{first['id']}/read")
        # One unread notification.
        self.assertEqual(self.inbox(self.engineer)["unread"], 1)
        # The supervisor still has both unread.
        self.assertEqual(self.inbox(self.supervisor)["unread"], 2)
        # "Read all" clears the engineer's unread count.
        self.engineer.post("/api/notifications/read-all")
        # Mark it read, so nothing is unread.
        self.assertEqual(self.inbox(self.engineer)["unread"], 0)
        # The engineer cannot mark the supervisor's notification as read (not found).
        self.assertEqual(self.engineer.post(f"/api/notifications/{self.inbox(self.supervisor)['notifications'][0]['id']}/read").status_code, 404)

    # The administrator can edit a rule's threshold and recipients, and the change applies to the next analysis.
    def test_admin_edits_rules_and_changes_take_effect(self):
        # Read the alert rules as the administrator.
        rules = self.admin.get("/api/alert-rules").get_json()["rules"]
        # The two default rules are present by name.
        self.assertEqual({r["name"] for r in rules}, {"Health Score below 35", "Critical risk classification"})
        # Find the Health Score rule.
        health_rule = next(r for r in rules if r["ruleType"] == "health_below")
        # Change its threshold and recipients.
        resp = self.admin.patch(f"/api/alert-rules/{health_rule['id']}", {"threshold": 70, "recipientRoles": ["supervisor"]})
        # The new threshold is returned.
        self.assertEqual(resp.get_json()["rule"]["threshold"], 70.0)
        self.analyze(40)  # health 58 < 70 now fires, for supervisors only
        # The engineer no longer gets it, since the rule now goes to supervisors.
        self.assertEqual(self.inbox(self.engineer)["notifications"], [])
        # The supervisor does get it.
        self.assertEqual(len(self.inbox(self.supervisor)["notifications"]), 1)

    # A rule that is switched off must not fire.
    def test_disabled_rule_does_not_fire(self):
        # Switch off every rule.
        for rule in self.admin.get("/api/alert-rules").get_json()["rules"]:
            # Disable one rule at a time.
            self.admin.patch(f"/api/alert-rules/{rule['id']}", {"enabled": False})
        # Analyse the engine; no rule should fire.
        self.analyze(5)
        # No notifications are created.
        self.assertEqual(self.inbox(self.engineer)["notifications"], [])

    # Invalid rule changes are refused with 422, and an unknown rule with 404.
    def test_rule_validation(self):
        # Read the first rule to try invalid changes on.
        rule = self.admin.get("/api/alert-rules").get_json()["rules"][0]
        # Each payload breaks one rule (negative threshold, text threshold, unknown severity, role, empty roles, risk).
        for payload in ({"threshold": -5}, {"threshold": "high"}, {"severity": "Urgent"}, {"recipientRoles": ["pilot"]},
                        {"recipientRoles": []}, {"minRisk": "Severe"}):
            # Each invalid change is refused: 422.
            self.assertEqual(self.admin.patch(f"/api/alert-rules/{rule['id']}", payload).status_code, 422, payload)
        # An unknown rule id is refused: 404.
        self.assertEqual(self.admin.patch("/api/alert-rules/missing", {"enabled": True}).status_code, 404)

    # A value just below the threshold keeps its decimals, so the text never reads "35, below the threshold of 35";
    # a remaining life of one cycle is written in the singular.
    def test_alert_text_never_rounds_a_value_up_to_its_threshold(self):
        # RUL 8.09 gives a Health Score of 34.53, which rounds to 35 although it is below the threshold of 35.
        self.analyze(8.09)
        # RUL 1.2 on a second engine: Critical, with about one cycle left.
        self.analyze(1.2, engine="FD001_2")
        # All alert texts of the engineer, joined for checking.
        messages = " | ".join(n["event"] for n in self.inbox(self.engineer)["notifications"])
        # The Health Score keeps its decimals, because rounding would hide that it is below the threshold.
        self.assertIn("Health Score dropped to 34.53/100, below the alert threshold of 35.", messages)
        # A Health Score far below the threshold is a whole number (30.67 is written 31).
        self.assertIn("Health Score dropped to 31/100, below the alert threshold of 35.", messages)
        # One cycle is singular.
        self.assertIn("Critical risk classification. Estimated RUL is 1 cycle and Health Score is 31/100.", messages)

    # A threshold must be a whole number within its rule's range: 1 to 100 for a Health Score.
    def test_thresholds_are_whole_numbers_within_the_rules_range(self):
        # Read the rules as the administrator.
        rules = self.admin.get("/api/alert-rules").get_json()["rules"]
        # The address of the Health Score rule.
        url = f"/api/alert-rules/{next(r['id'] for r in rules if r['ruleType'] == 'health_below')}"
        # Above 100, zero, and a fraction are each refused with the allowed range.
        for threshold in (150, 0, 35.5):
            # Try to save the threshold.
            resp = self.admin.patch(url, {"threshold": threshold})
            # Refused: 422, with the message naming the range.
            self.assertEqual((resp.status_code, resp.get_json()["error"]["message"]),
                             (422, "A Health Score threshold must be a whole number from 1 to 100."), threshold)
        # The top of the range is accepted.
        self.assertEqual(self.admin.patch(url, {"threshold": 100}).get_json()["rule"]["threshold"], 100.0)
        # The risk rule has no threshold at all.
        risk_rule = next(r["id"] for r in rules if r["ruleType"] == "risk_at_least")
        # Giving it one is refused: 422.
        self.assertEqual(self.admin.patch(f"/api/alert-rules/{risk_rule}", {"threshold": 50}).status_code, 422)

    # The delivery record shows each recipient, the channel and the status.
    def test_delivery_status_is_recorded_per_recipient(self):
        # Raise an alert for the engine.
        self.analyze(5)
        # Read the alert id.
        alert_id = self.inbox(self.engineer)["notifications"][0]["alertId"]
        # Read the alert's deliveries as the administrator.
        deliveries = self.admin.get(f"/api/alerts/{alert_id}/deliveries").get_json()["deliveries"]
        # Each recipient and channel is listed with its status.
        self.assertEqual({(d["recipient"], d["channel"], d["status"]) for d in deliveries},
                         {("eng1 Tester", "in_app", "delivered"), ("sup1 Tester", "in_app", "delivered")})


    # The alert text names the largest contributing sensor, marked as a model attribution rather than a fault.
    def test_an_alert_names_the_largest_contributing_sensor_as_a_model_attribution(self):
        # Raise an alert for the engine.
        self.analyze(5)
        # Read the message text.
        message = self.inbox(self.engineer)["notifications"][0]["event"]
        # The message names the top sensor with its symbol and says it is an attribution.
        self.assertIn("Static pressure at HPC outlet (Ps30) was the largest contributor to this assessment "
                      "(lowering the estimated RUL by 8.0 cycles).", message)
        # It is worded as a model attribution, not a diagnosis.
        self.assertIn("This is a model attribution, not a confirmed fault.", message)

    # When no contribution is significant, no sensor is named in the alert.
    def test_no_sensor_is_named_when_no_contribution_is_significant(self):
        self.c.runner.contributions = {"sensor_9": 0.01}  # below the explanation significance threshold
        # Analyse with both RUL 5 and anomaly set.
        self.analyze(5, anomaly=1)
        # Read the event texts.
        events = [n["event"] for n in self.inbox(self.engineer)["notifications"]]
        # Two alerts, one per rule.
        self.assertEqual(len(events), 2)
        # No event mentions the largest contributor, since no factor applies here.
        self.assertTrue(all("largest contributor" not in e for e in events))

    # The database itself refuses a second open alert for the same rule and engine.
    def test_the_database_allows_one_open_alert_per_rule_and_engine(self):
        # Read the first rule's id.
        rule_id = self.admin.get("/api/alert-rules").get_json()["rules"][0]["id"]
        # Create an analysis to attach an alert to.
        analysis_id = self.analyze(110)["id"]
        # The alert repository, for a direct insert test.
        alerts = AlertRepository(self.c.db)
        # The alert row that repeats an existing open alert.
        row = {"rule_id": rule_id, "engine_id": ENGINE, "analysis_id": analysis_id, "kind": "engine",
               "severity": "High", "message": "m", "created_at": now_iso()}
        # The first insert succeeds; the second, for the same rule and engine, is refused (returns False).
        self.assertTrue(alerts.insert({**row, "id": new_id()}))
        # A second open alert for the same rule and engine is refused.
        self.assertFalse(alerts.insert({**row, "id": new_id()}))

    # The administrator's alert log shows the delivery totals per channel.
    def test_administrators_see_the_alert_log_with_delivery_totals(self):
        # Analyse an engine, raising alerts.
        self.analyze(5)
        # Read the admin's alert log.
        log = self.admin.get("/api/alerts").get_json()["alerts"]
        # Keep only the engine alerts.
        engine_alerts = [a for a in log if a["kind"] == "engine"]
        # Two engine alerts were logged.
        self.assertEqual(len(engine_alerts), 2)
        # Each alert shows its delivery counts.
        self.assertEqual(engine_alerts[0]["deliveries"],
                         {"inApp": 2, "emailDelivered": 0, "emailFailed": 0, "emailSkipped": 0})
        # An unknown alert has no deliveries: 404.
        self.assertEqual(self.admin.get("/api/alerts/missing/deliveries").status_code, 404)


# Tests what happens when e-mail cannot be sent. The server address is fake, so every e-mail fails.
class EmailDeliveryTests(AppTestCase):
    # Turn e-mail on with an address that cannot be reached.
    app_overrides = {"smtp_host": "smtp.invalid.example"}

    # Use the fake runner with a Critical result, so an alert fires.
    def make_runner(self):
        # A fake AI with RUL 5.
        return StubRunner(rul=5)

    # The failed e-mails are recorded, while the in-app alerts are still delivered.
    def test_email_failure_is_recorded_and_does_not_block_the_in_app_alert(self):
        # Analyse an engine, raising alerts.
        self.engineer.post(f"/api/engines/{ENGINE}/analyses")
        # Read the first notification's alert id.
        alert_id = self.engineer.get("/api/notifications").get_json()["notifications"][0]["alertId"]
        # Read the alert's deliveries.
        rows = self.admin.get(f"/api/alerts/{alert_id}/deliveries").get_json()["deliveries"]
        # Keep only the e-mail deliveries.
        email = [d for d in rows if d["channel"] == "email"]
        # Two e-mails were attempted.
        self.assertEqual(len(email), 2)
        # Every e-mail is marked failed, and carries the reason text.
        self.assertTrue(all(d["status"] == "failed" and d["detail"] for d in email))
        # The two in-app deliveries still succeeded.
        self.assertEqual(len([d for d in rows if d["channel"] == "in_app" and d["status"] == "delivered"]), 2)
