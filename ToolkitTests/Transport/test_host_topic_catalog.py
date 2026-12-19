from pathlib import Path
import tempfile
import unittest

from aerospatial_tools.Data.protocol import ProtocolError, TransportPacket
from aerospatial_tools.Data.topic_catalog import TopicCatalog
from aerospatial_tools.Transport.bus_audit import BusAudit
from aerospatial_tools.Transport.bus_events import BusEnvelope, InvalidBusEvent, read_bus_envelopes


def packet(stream=1024, **updates):
    data = dict(version=2, stream=stream, timestampNs=70, clockDomain=90001, sequence=1,
                quality=1, payloadBytes=2, kind=0, traceId=0, missed=0)
    return dict(data, **updates)


class HostTopicCatalogTests(unittest.TestCase):
    def test_custom_catalog_requires_declared_topics(self):
        catalog = TopicCatalog({1024: "range", 2048: "velocity"}, payload_topics={1024})
        event = BusEnvelope.parse(packet(payloadBase64="DRU="), catalog=catalog)
        audit = BusAudit(catalog=catalog)
        audit.inspect(event)
        self.assertEqual(audit.report()["range"]["events"], 1)
        self.assertEqual(event.clock_domain, 90001)
        with self.assertRaises(InvalidBusEvent):
            BusEnvelope.parse(packet(), catalog=TopicCatalog({2048: "velocity"}))
        with self.assertRaises(ProtocolError):
            TransportPacket.from_dict(packet())
        with self.assertRaises(InvalidBusEvent):
            BusEnvelope.parse(packet(2048, payloadBase64="DRU="), catalog=catalog)
        with self.assertRaises(InvalidBusEvent):
            BusAudit().inspect(event)

    def test_duplicate_oversized_or_unknown_inputs_are_refused(self):
        for invalid in ({True: "boolean"}, {0: "zero"}, {1 << 32: "overflow"}, {1: "a", 2: "a"},
                        {index: str(index) for index in range(1, 66)}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                TopicCatalog(invalid)
        with self.assertRaises(ValueError):
            TopicCatalog({1024: "range"}, payload_topics={2048})
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "invalid.jsonl"
            path.write_bytes(b'{"version":2,broken}\n')
            with self.assertRaises(InvalidBusEvent):
                list(read_bus_envelopes(path, catalog=TopicCatalog({1024: "range"})))

    def test_observation_mount_is_normalized_at_intake(self):
        from aerospatial_tools.Observation.capture_mount import rigid_body_mount
        self.assertEqual(rigid_body_mount("aircraft-body"), "rig-body")
        self.assertEqual(rigid_body_mount("rig-body"), "rig-body")
        for ambiguous in ("phone-handle", ["rig-body"], "rig-body "):
            with self.subTest(ambiguous=ambiguous), self.assertRaises(ValueError):
                rigid_body_mount(ambiguous)
