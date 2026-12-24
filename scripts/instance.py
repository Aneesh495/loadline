"""Strict, bounded transport for the native constraint model."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

MAX_BYTES = 1 << 20
JOBS = ("duration", "release", "deadline", "cpu", "memory", "power")
SLOTS = ("cpu_capacity", "memory_capacity", "power_capacity", "tariff")
EDGE = ("predecessor", "successor")
FIELDS = {"n", "horizon", "edges", *JOBS, *SLOTS, *EDGE}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strict_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f"duplicate field: {key}")
            result[key] = value
        return result

    def invalid(token):
        raise ValueError(f"invalid JSON constant: {token}")

    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=invalid)
    except RecursionError as error:
        raise ValueError("JSON nesting too deep") from error


def validate(data):
    require(isinstance(data, dict) and set(data) == FIELDS, "incorrect instance fields")
    def integer(name, value, low, high):
        require(type(value) is int and low <= value <= high, f"invalid {name}")
        return value
    n = integer("n", data["n"], 1, 40)
    h = integer("horizon", data["horizon"], 1, 96)
    e = integer("edges", data["edges"], 0, n*n)
    def vector(name, count, low, high):
        values = data[name]
        require(isinstance(values, list) and len(values) == count, f"invalid {name} length")
        for value in values:
            integer(name, value, low, high)
    for name in ("duration", "release"):
        vector(name, n, 1, h)
    vector("deadline", n, 2, h+1)
    for name in ("cpu", "memory", "power"):
        vector(name, n, 1, 1000)
    for name in SLOTS:
        vector(name, h, 0, 1000)
    for name in EDGE:
        vector(name, e, 1, n)
    require(all(r+d <= end for r,d,end in zip(data["release"],data["duration"],data["deadline"],strict=True)),
            "invalid job window")
    pairs = list(zip(data["predecessor"], data["successor"], strict=True))
    require(len(set(pairs)) == len(pairs) and all(a != b for a,b in pairs), "invalid or duplicate precedence edge")
    bound = sum(c*t for c,t in zip(data["power_capacity"],data["tariff"],strict=True))
    require(bound*(h+1)+h <= 1_000_000_000, "objective exceeds supported exact solver domain")
    return data


def parse_instance(text):
    require(isinstance(text, str), "instance must be UTF-8 JSON text")
    require(len(text.encode("utf-8")) <= MAX_BYTES, "instance exceeds byte limit")
    return validate(strict_json(text))


def read_bounded_text(path):
    path = Path(path)
    initial = path.lstat()
    require(stat.S_ISREG(initial.st_mode), "instance must be a regular file")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK",0) | getattr(os,"O_NOFOLLOW",0)
    with os.fdopen(os.open(path,flags),"rb") as stream:
        current = os.fstat(stream.fileno())
        require(stat.S_ISREG(current.st_mode) and (initial.st_dev, initial.st_ino) == (current.st_dev,current.st_ino),
                "instance changed before reading")
        require(current.st_size <= MAX_BYTES, "instance exceeds byte limit")
        raw = stream.read(MAX_BYTES+1)
    require(len(raw) == current.st_size and len(raw) <= MAX_BYTES, "instance size changed")
    return raw.decode("utf-8")


def read_instance(path):
    return parse_instance(read_bounded_text(path))
