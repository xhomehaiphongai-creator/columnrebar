# -*- coding: utf-8 -*-

import os
import sys
import codecs

THIS_DIR = os.path.dirname(__file__)
if THIS_DIR not in sys.path:
    sys.path.append(THIS_DIR)

from rb_common import safe_str


def read_utf8_lines(path):
    if not os.path.exists(path):
        return []

    f = codecs.open(path, "r", "utf-8")
    try:
        return [x.rstrip("\r\n") for x in f.readlines()]
    finally:
        f.close()


def parse_key_value_file(path):
    data = {}
    for line in read_utf8_lines(path):
        s = line.strip()
        if not s or "=" not in s:
            continue
        k, v = s.split("=", 1)
        data[k.strip()] = v.strip()
    return data


def parse_run_file(path):
    lines = read_utf8_lines(path)

    general = {}
    segments = []

    current_section = None
    current_seg = None

    for raw in lines:
        s = raw.strip()
        if not s:
            continue

        if s == "[GENERAL]":
            current_section = "GENERAL"
            current_seg = None
            continue

        if s == "[SEGMENT]":
            current_section = "SEGMENT"
            current_seg = {
                "meta": {},
                "TC": [],
                "DC": [],
                "DK": []
            }
            segments.append(current_seg)
            continue

        if current_section == "GENERAL":
            if "=" in s:
                k, v = s.split("=", 1)
                general[k.strip()] = v.strip()
            continue

        if current_section == "SEGMENT" and current_seg is not None:
            if s.startswith("TC;"):
                item = {}
                parts = s.split(";")
                for p in parts[1:]:
                    if "=" in p:
                        k, v = p.split("=", 1)
                        item[k.strip()] = v.strip()
                current_seg["TC"].append(item)
                continue

            if s.startswith("DC;"):
                current_seg["DC"].append(s)
                continue

            if s.startswith("DK;"):
                current_seg["DK"].append(s)
                continue

            if "=" in s:
                k, v = s.split("=", 1)
                current_seg["meta"][k.strip()] = v.strip()

    return general, segments


def get_lowest_segment(segments):
    if not segments:
        return None
    return segments[0]


def get_value_with_source(run_general, segment, inf_data, keys, default_value=None):
    if inf_data is not None:
        for k in keys:
            if k in inf_data and safe_str(inf_data.get(k)):
                return inf_data.get(k), "INF", k

    if segment is not None:
        meta = segment.get("meta", {})
        for k in keys:
            if k in meta and safe_str(meta.get(k)):
                return meta.get(k), "SEGMENT.meta", k

    if run_general is not None:
        for k in keys:
            if k in run_general and safe_str(run_general.get(k)):
                return run_general.get(k), "GENERAL", k

    return default_value, "DEFAULT", ""