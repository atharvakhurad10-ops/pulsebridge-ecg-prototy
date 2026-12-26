"""Bounded-memory technical review for finalized recordings."""
import json
from math import ceil, isfinite


def summarize(rows, count):
    width = max(1, ceil(count / 180))
    metrics = ("bpm", "rr_ms", "sqi")
    sums = dict.fromkeys(metrics, 0)
    valid = sums.copy()
    trend, sources = [], set()
    previous = None
    samples = missing = flat = off = packets = uncertain = 0
    for row in rows:
        p = json.loads(row["payload"])
        if packets % width == 0:
            block = dict.fromkeys(metrics, 0)
            n = block.copy()
            trend.append({})
        packets += 1
        sources.add("Simulation" if p.get("simulated") else "Device" if p.get("simulated") is False else "Unknown")
        values = p["samples"]
        size = len(values)
        samples += size
        flat += int(size >= 20 and min(values) == max(values))
        off += int(p.get("lead_status") == "disconnected")
        start, end = p.get("sequence_start"), p.get("sequence")
        if (start is None or end is None or not size or end-start+1 < size
                or (previous is not None and start <= previous)):
            uncertain += 1
        else:
            missing += end-start+1-size
            if previous is not None:
                missing += start-previous-1
        previous = end
        for key in metrics:
            v = p.get(key)
            if isinstance(v, (int, float)) and isfinite(v) and (v > 0 or (key == "sqi" and v == 0)):
                sums[key] += v
                valid[key] += 1
                block[key] += v
                n[key] += 1
            trend[-1][key] = round(block[key]/n[key], 2) if n[key] else None
    return dict(source=next(iter(sources)) if len(sources)==1 else "Mixed" if sources else "Empty",
                packets=packets, samples=samples, uncertain=uncertain, flat=flat, off=off,
                missing=None if uncertain or not samples else missing,
                coverage=round(100*samples/(samples+missing), 2) if samples and not uncertain else None,
                means={k: round(sums[k]/valid[k], 2) if valid[k] else None for k in metrics},
                valid=valid, trend=trend, group_size=width)
