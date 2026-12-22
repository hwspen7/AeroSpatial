"""Bounded, explicit host topic identifiers and payload-sharing policy."""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping
import re


@dataclass(frozen=True, init=False)
class TopicCatalog:
    names: Mapping[int, str]
    payload_topics: frozenset[int]

    def __init__(self, names: Mapping[int, str], *, payload_topics=()):
        labels = dict(names)
        payloads = frozenset(payload_topics)
        if (not 1 <= len(labels) <= 64 or
                any(type(key) is not int or not 0 < key < (1 << 32) or
                    not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,96}", value)
                    for key, value in labels.items()) or len(set(labels.values())) != len(labels) or
                any(type(key) is not int or key not in labels for key in payloads)):
            raise ValueError("invalid host topic catalog or payload policy")
        object.__setattr__(self, "names", MappingProxyType(labels))
        object.__setattr__(self, "payload_topics", payloads)
