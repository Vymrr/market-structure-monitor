import datetime as dt
import json
import unittest

from themes.close_publish_guard import already_live, check_output, inputs
from themes.session import CLOSE_CRON, CLOSE_RETRY_CRON, decide_run_mode


class ScheduledCloseTests(unittest.TestCase):
    def test_native_and_retry_regular_day(self):
        for cron, minute in ((CLOSE_CRON, 30), (CLOSE_RETRY_CRON, 47)):
            now = dt.datetime(2026, 12, 17, 22, minute, tzinfo=dt.timezone.utc)
            self.assertEqual(decide_run_mode("schedule", cron, now)[0], "close")

    def test_native_and_retry_skip_weekend_holiday_and_before_close(self):
        for now in ["2026-12-25T22:47:00+00:00", "2026-12-19T22:47:00+00:00", "2026-12-18T15:47:00+00:00"]:
            for cron in (CLOSE_CRON, CLOSE_RETRY_CRON):
                self.assertEqual(decide_run_mode("schedule", cron, dt.datetime.fromisoformat(now))[0], "skip")

    def test_other_schedule_and_manual_behavior_unchanged(self):
        cron = "*/30 13-21 * * 1-5"
        for now, mode in [("2026-12-17T18:06:41+00:00", "intraday"), ("2026-12-17T22:18:47+00:00", "skip")]:
            self.assertEqual(decide_run_mode("schedule", cron, dt.datetime.fromisoformat(now))[0], mode)
        self.assertEqual(decide_run_mode("workflow_dispatch", None, dt.datetime.fromisoformat("2026-12-17T23:55:00+00:00"))[0], "close")


class PublicationTests(unittest.TestCase):
    day = "2026-12-17"

    def setUp(self):
        self.r = {"as_of": self.day, "groups": []}
        self.v = {"meta": {"as_of": self.day}, "setups": []}
        self.close = {"as_of": self.day, "intraday": False, "quote_time": "2026-12-17T21:00:01Z"}
        self.files = {
            "radar.json": json.dumps(self.r), "vcp.json": json.dumps(self.v),
            "vcp.html": "<script>\nconst D=" + json.dumps(self.v) + ";let x=1;</script>",
            "themes/latest/manifest.json": json.dumps(self.close),
            "themes/latest/summary.json": json.dumps(self.close),
        }

    def test_exact_current_bundle_does_not_republish(self):
        self.assertEqual(inputs(self.files.__getitem__, self.day), (self.r, self.v))
        self.assertTrue(already_live(self.files.__getitem__, self.day, (self.r, self.v)))

    def test_intraday_same_date_needs_close(self):
        self.files["themes/latest/manifest.json"] = json.dumps(dict(self.close, intraday=True, quote_time="2026-12-17T18:07:03Z"))
        self.assertFalse(already_live(self.files.__getitem__, self.day, (self.r, self.v)))
        with self.assertRaises(ValueError):
            check_output(self.files.__getitem__, self.day)

    def test_stale_or_mismatched_vcp_blocks(self):
        self.files["vcp.json"] = json.dumps(dict(self.v, meta={"as_of": "2026-12-16"}))
        with self.assertRaisesRegex(ValueError, "VCP JSON"):
            inputs(self.files.__getitem__, self.day)
        self.files["vcp.json"] = json.dumps(self.v)
        self.files["vcp.html"] = "const D={};"
        with self.assertRaisesRegex(ValueError, "does not match"):
            inputs(self.files.__getitem__, self.day)

    def test_new_radar_revision_not_mistaken_for_published(self):
        self.assertFalse(already_live(self.files.__getitem__, self.day, (dict(self.r, groups=[{}]), self.v)))

    def test_previous_date_or_mixed_quote_bundle_not_current(self):
        for edited in (dict(self.close, as_of="2026-12-16"), dict(self.close, quote_time="2026-12-17T21:00:00Z")):
            self.files["themes/latest/summary.json"] = json.dumps(edited)
            self.assertFalse(already_live(self.files.__getitem__, self.day, (self.r, self.v)))

    def test_failed_live_fetch_does_not_suppress_retry(self):
        def fail(_):
            raise TimeoutError("test")
        self.assertFalse(already_live(fail, self.day, (self.r, self.v)))
