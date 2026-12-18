from copy import deepcopy
from datetime import date, datetime, timezone
import json
import unittest

from themes.close_publish_guard import check_render, expected_latest_close
from themes.config import BENCHMARKS, THEMES
from themes.data import missing_final_close_day, parse_bars, restore_verified_close

DAY = date(2026, 12, 17)
START, END = 1797517800, 1797541200
NOW = datetime(2026, 12, 18, 1, 30, tzinfo=timezone.utc)


def chart(stamp, close):
    return {
        'meta': {'symbol': 'SPY', 'dataGranularity': '1d', 'exchangeTimezoneName': 'America/New_York',
                 'currentTradingPeriod': {'regular': {'start': START, 'end': END}}},
        'timestamp': [stamp], 'indicators': {'quote': [{
            'open': [700], 'high': [720], 'low': [698], 'close': [close], 'volume': [74581650],
        }]},
    }


class ExactDateRepair(unittest.TestCase):
    def test_regression_recovers_and_preserves_overlapping_row(self):
        h, d = chart(START, None), chart(END, 719.14)
        self.assertEqual(missing_final_close_day(h, NOW), DAY)
        self.assertTrue(restore_verified_close(h, d, DAY))
        self.assertEqual(h, chart(START, 719.14))
        self.assertEqual(parse_bars(h)[0][0]['close'], 719.14)

    def test_normal_close_never_repaired(self):
        h = chart(START, 719.14)
        self.assertIsNone(missing_final_close_day(h, NOW))
        self.assertFalse(restore_verified_close(h, chart(END, 719), DAY))
        self.assertEqual(h, chart(START, 719.14))

    def test_no_request_before_close_or_without_session_match(self):
        self.assertIsNone(missing_final_close_day(chart(START, None), datetime.fromtimestamp(END-1, timezone.utc)))
        self.assertIsNone(missing_final_close_day(chart(START-86400, None), NOW))

    def test_wrong_timestamp_symbol_or_missing_and_mismatched_values_reject(self):
        for field, val in [('open', None), ('high', 721), ('low', 699), ('close', None), ('volume', 12)]:
            d = chart(END, 719.14)
            d['indicators']['quote'][0][field][0] = val
            self.assertFalse(restore_verified_close(chart(START, None), d, DAY))
        self.assertFalse(restore_verified_close(chart(START, None), chart(END+86400, 719.14), DAY))
        d = chart(END, 719.14)
        d['meta']['symbol'] = 'QQQ'
        self.assertFalse(restore_verified_close(chart(START, None), d, DAY))

    def test_premarket_manual_close_still_uses_prior_session(self):
        self.assertEqual(expected_latest_close(datetime(2026, 12, 18, 13, tzinfo=timezone.utc)), str(DAY))
        self.assertEqual(expected_latest_close(NOW), str(DAY))
        self.assertEqual(expected_latest_close(datetime(2026, 12, 21, 13, tzinfo=timezone.utc)), '2026-12-18')

    def test_render_requires_all_underlying_rows_not_just_current_metadata(self):
        close = {'as_of': str(DAY), 'intraday': False, 'quote_time': '2026-12-17T21:00:01Z'}
        body = {'errors': [], 'themes': [{'symbol': x['symbol'], 'as_of': str(DAY)} for x in THEMES],
                'benchmarks': [{'symbol': x['symbol'], 'as_of': str(DAY)} for x in BENCHMARKS]}
        read = lambda f: json.dumps(body if f.endswith('snapshots.json') else close)
        check_render(read, str(DAY))
        body['benchmarks'][0]['as_of'] = '2026-12-16'
        with self.assertRaises(ValueError):
            check_render(read, str(DAY))
        body['benchmarks'].pop(0)
        with self.assertRaises(ValueError):
            check_render(read, str(DAY))
