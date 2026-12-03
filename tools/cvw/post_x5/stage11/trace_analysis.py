"""Validate Wally's cache trace and replay bounded next-line/stride predictors."""

import argparse
from bisect import bisect_left
from collections import Counter, OrderedDict
import gzip
import json
from pathlib import Path


class Cache:
    def __init__(self, sets, ways):
        if ways != 4:
            raise ValueError("model requires four-way Wally tree PLRU")
        self.sets = sets
        self.tags = [[None] * ways for _ in range(sets)]
        self.dirty = [[False] * ways for _ in range(sets)]
        self.plru = [0] * sets

    def snapshot(self, row):
        index, bits = map(int, row[:2])
        self.plru[index] = bits
        for w in range(4):
            valid, dirty, tag = row[2 + 3*w:5 + 3*w]
            self.tags[index][w] = int(tag, 16) if int(valid) else None
            self.dirty[index][w] = bool(int(dirty))

    def has(self, line):
        tag, index = divmod(line, self.sets)
        return tag in self.tags[index]

    def access(self, line, write):
        tag, index = divmod(line, self.sets)
        ways = self.tags[index]
        bits = self.plru[index]
        miss = tag not in ways
        evicted = None
        dirty = False
        if miss:
            if None in ways:
                way = ways.index(None)
            else:
                upper = (bits >> 2) & 1
                way = 2 * upper + ((bits >> (1 - upper)) & 1)
                evicted = ways[way] * self.sets + index
                dirty = self.dirty[index][way]
            ways[way] = tag
            self.dirty[index][way] = False
        else:
            way = ways.index(tag)
        self.dirty[index][way] |= write
        pair, lane = divmod(way, 2)
        leaf = 1 - pair
        self.plru[index] = (bits & (3 ^ (1 << leaf))) | ((1-pair) << 2) | ((1-lane) << leaf)
        return miss, 1 << way, evicted, dirty


def remember(entries, key, value, limit):
    entries[key] = value
    entries.move_to_end(key)
    while len(entries) > limit:
        entries.popitem(last=False)


class Window:
    def __init__(self, sets, ways, start, limit, spans, detailed, idle):
        self.start = start
        self.limit = limit
        self.cache = Cache(sets, ways)
        self.spans = spans
        self.detailed = detailed
        self.idle = idle
        self.count = Counter()
        self.types = Counter()
        self.first_disagreements = []
        self.last_seen = set()
        self.shadows = {n: OrderedDict() for n in (8, 32, 128, 256, 512)}
        self.victim = OrderedDict()
        self.buffers = {"next_line": OrderedDict(), "pc_stride": OrderedDict()}
        self.stride = {}
        self.prefetch = {k: Counter() for k in self.buffers}

    def trace_access(self, fields):
        tick, pc, _insn, address, _size, write, observed, way, committed = fields
        tick = int(tick)
        address = int(address, 16)
        line = address // 64
        write, observed = bool(int(write)), bool(int(observed))
        predicted, predicted_way, evicted, dirty = self.cache.access(line, write)
        self.count.update(accesses=1, writes=int(write), observed_misses=int(observed),
                          writebacks=int(dirty), predicted_misses=int(predicted),
                          committed=int(committed))
        if (predicted, predicted_way) != (observed, int(way, 16)):
            self.count["model_disagreements"] += 1
            if len(self.first_disagreements) < 5:
                self.first_disagreements.append({
                    "cycle": tick, "address": f"{address:x}", "observed_miss": observed,
                    "predicted_miss": predicted, "observed_way": way,
                    "predicted_way": f"{predicted_way:x}",
                })
        if not self.detailed:
            return
        kind = next((key for key, start, end in self.spans if start <= address < end), "other")
        self.types[(kind, "misses" if observed else "hits")] += 1
        first = line not in self.last_seen
        self.last_seen.add(line)
        lower = next((n for n, entries in self.shadows.items() if line in entries), None)
        self.count["first_touch" if first else f"reuse_within_{lower}" if lower else "reuse_beyond_512"] += 1
        if observed:
            self.count["miss_first_touch" if first else "miss_fa_256_hit"
                       if line in self.shadows[256] else "miss_fa_256_miss"] += 1
        for size, entries in self.shadows.items():
            remember(entries, line, None, size)
        if observed and line in self.victim:
            self.count["ideal_four_line_victim_coverage"] += 1
        self.victim.pop(line, None)
        if evicted is not None:
            remember(self.victim, evicted, None, 4)

        for name, entries in self.buffers.items():
            issued = entries.pop(line, None)
            if issued is not None:
                lead = tick - issued
                stat = self.prefetch[name]
                stat["used"] += 1
                if observed:
                    stat["covered_misses"] += 1
                    if lead >= 8:
                        stat["covered_at_8cycle_lead"] += 1
                    if lead >= 168:
                        stat["covered_at_168cycle_lead"] += 1
                    for cost, (starts, ends) in self.idle.items():
                        gap = bisect_left(ends, issued + cost)
                        if gap < len(starts) and max(issued, starts[gap]) + cost <= tick:
                            stat[f"covered_with_idle_{cost}cycle_span"] += 1
        if write:
            return
        previous, old_stride = self.stride.get(pc, (line, 0))
        stride = line - previous
        targets = {}
        if observed:
            targets["next_line"] = line + 1
        if stride and stride == old_stride:
            targets["pc_stride"] = line + stride
        if stride:
            self.stride[pc] = (line, stride)
        else:
            self.stride.setdefault(pc, (line, 0))
        for name, target in targets.items():
            entries = self.buffers[name]
            if 0x80000000 // 64 <= target < 0x88000000 // 64 and not (
                target in entries or self.cache.has(target)
            ):
                remember(entries, target, tick, 4)
                self.prefetch[name]["issued"] += 1

    def summary(self, end, count):
        return {
            "start": self.start, "end": end, "access_limit": self.limit,
            "total_window_accesses": count,
            "complete": self.count["accesses"] == count,
            "observed_counts": dict(self.count),
            "classification": {f"{kind}_{metric}": n for (kind, metric), n in self.types.items()},
            "first_model_disagreements": self.first_disagreements,
            "prefetch": {name: dict(counts) for name, counts in self.prefetch.items()},
        }


def idle_intervals(path, opener):
    """Find observed RAM-free intervals for the detailed windows."""
    busy = {}
    bounds = {}
    detailed = set()
    with opener(path, "rt") as stream:
        next(stream)
        for line in stream:
            action = line[0]
            if action not in "UBE":
                continue
            row = line.split()
            node = int(row[1])
            if action == "U" and int(row[3]) > 8192:
                detailed.add(node)
                bounds[node] = [int(row[2]), None]
                busy[node] = []
            elif action == "E" and node in detailed:
                bounds[node][1] = int(row[2])
            elif action == "B" and node in detailed:
                start, end = map(int, row[2:4])
                spans = busy[node]
                if spans and start <= spans[-1][1]:
                    spans[-1][1] = max(end, spans[-1][1])
                else:
                    spans.append([start, end])
    windows = {}
    for node, spans in busy.items():
        start, end = bounds[node]
        if end is None:
            continue
        left = start
        gaps = []
        for begin, stop in spans:
            if begin > left:
                gaps.append((left, min(begin, end)))
            left = max(left, stop)
        if left < end:
            gaps.append((left, end))
        windows[node] = {
            cycles: ([a for a,b in gaps if b-a >= cycles],
                     [b for a,b in gaps if b-a >= cycles])
            for cycles in (8, 168)
        }
    return windows


def analyze(path, spans, sample=False):
    opener = gzip.open if path.suffix == ".gz" else open
    idle = idle_intervals(path, opener)
    results = {}
    active = None
    ended = set()
    active_index = None
    with opener(path, "rt") as stream:
        header = stream.readline().split()
        if header[0] != "G" or int(header[3]) != 64:
            raise ValueError("trace geometry")
        sets, ways = map(int, header[1:3])
        for line in stream:
            row = line.split()
            if not row:
                continue
            action = row[0]
            index = int(row[1])
            if action == "U":
                active_index = index
                active = Window(sets, ways, int(row[2]), int(row[3]),
                                spans.get(str(index), []), int(row[3]) > 8192, idle.get(index, {}))
            elif action == "S":
                active.cache.snapshot(row[2:])
            elif action == "A":
                active.trace_access(row[2:])
            elif action == "B":
                if index not in ended:
                    active.count["ram_write_beats" if row[5] == "1" else "ram_read_beats"] += 1
            elif action == "E":
                results[str(index)] = active.summary(int(row[2]), int(row[3]))
                ended.add(index)
            else:
                raise ValueError(f"unknown trace record {action}")
    if sample and active_index is not None and active_index not in ended:
        results[str(active_index)] = active.summary(None, -1)
    if not sample and len(results) != 64:
        raise ValueError("missing committed operator windows")
    return {"sets": sets, "ways": ways, "wait": int(header[4]), "windows": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("spans", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    args.output.write_text(json.dumps(analyze(args.trace, json.loads(args.spans.read_text()),
                                              args.sample), indent=2) + "\n")


if __name__ == "__main__":
    main()
