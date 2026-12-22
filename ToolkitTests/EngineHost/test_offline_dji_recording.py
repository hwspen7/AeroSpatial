import datetime as dt
import io
import unittest
from aerospatial_tools.Observation.offline_dji_recording import matching_observations, parse_record, read_full_source

class OfflineDJIRecordingTests(unittest.TestCase):
    def row(self, timestamp="2026-12-21T19:27:49Z", clock="2.5"):
        return {"GPS:dateTimeStamp": timestamp, "Clock:offsetTime": clock,
                "IMU_ATTI(0):Latitude": "40", "IMU_ATTI(0):Longitude": "-80",
                "IMU_ATTI(0):roll:C": "1", "IMU_ATTI(0):pitch:C": "2",
                "IMU_ATTI(0):yaw:C": "3", "IMU_ATTI(0):relativeHeight:C": "",
                "IMU_ATTI(0):numSats": "17"}

    def test_full_source_retains_unknown_and_distinguishes_blank_from_missing(self):
        columns, rows = read_full_source(io.StringIO("known,unmodeled,optional\n1,raw,\n2,other\n"))
        self.assertEqual(columns, ["known", "unmodeled", "optional"])
        self.assertEqual(list(rows), [
            {"source_row": 1, "fields": {"known": "1", "unmodeled": "raw", "optional": ""}},
            {"source_row": 2, "fields": {"known": "2", "unmodeled": "other", "optional": None}},
        ])

    def test_ambiguous_source_schema_rejected(self):
        with self.assertRaises(ValueError):
            read_full_source(io.StringIO("duplicate,duplicate\n1,2\n"))

    def test_missing_height_not_invented(self):
        item = parse_record(self.row(), 1)
        self.assertIsNone(item["reported_relative_height"])
        self.assertEqual(item["log_clock_s"], 2.5)
        self.assertNotIn("receipt_ns", item)

    def test_invalid_clock_and_coordinate_rejected(self):
        self.assertIsNone(parse_record(self.row(clock="nan"), 1))
        row = self.row()
        row["IMU_ATTI(0):Latitude"] = "91"
        self.assertIsNone(parse_record(row, 1))

    def test_overlap_keeps_source_clock_and_coarse_utc(self):
        before = parse_record(self.row("2026-12-21T19:27:48Z"), 1)
        inside = parse_record(self.row(), 2)
        after = parse_record(self.row("2026-12-21T19:28:01Z"), 3)
        start = dt.datetime.fromisoformat("2026-12-21T19:27:49+00:00")
        self.assertEqual(matching_observations([before, inside, after], start, 10), [inside])
