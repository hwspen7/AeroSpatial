"""Historical observation stream and clock aliases; hosts may opt out."""

from enum import IntEnum
from aerospatial_tools.Data.topic_catalog import TopicCatalog


class SensorClock(IntEnum):
    AIRPODS = 1
    IPHONE = 2
    AIRCRAFT = 3


OBSERVATION_TOPIC_CATALOG = TopicCatalog(
    {1: "head", 2: "telemetry", 3: "video", 4: "perception", 5: "diagnostic"},
    payload_topics={1, 2, 4, 5},
)
