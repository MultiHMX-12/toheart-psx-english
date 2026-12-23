"""Match a script's Japanese messages to the remake's text.ttb strings (ttb.py dump).
Used by tools/ps1/ps1_script.py match: Matcher(ja, en).scene([(line numbers, Japanese)])
gives one row per message:
      d        the message's line numbers ("3-5" for a run)
      method   exact     same reading as one remake string
               aligned   matched by character alignment between exact anchors
                         (several messages can share one remake string)
               gap       only candidate left between two matched neighbours
               reuse     same text as a nearby remake line the remake says fewer
                         times (sound effects, short replies)
               direction stage note like （教室１）, never shown
               date      calendar card like ３／１１（火）
               none      not in the remake
      score    share of the message's reading found in the remake string(s)
      index    remake string index, "a+b" when it spans several
      ja (the message), remake ja, remake en
Matching works on kana readings (pykakasi), so 布団/ふとん, punctuation and the
「」 the remake drops do not matter.
"""
from __future__ import annotations

import bisect
import difflib
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import pykakasi

NAME_TAGS = {"name": "浩之", "family": "藤田", "kata": "ヒロユキ", "hira": "ひろゆき", "nick": "ヒロ"}
NAME_TAG_RE = re.compile(r"<(name|family|kata|hira|nick)(?::(\d+))?>")
MSG_END = {"click_wait", "click_wait_auto", "click_wait_bare", "page_wait"}
DIRECTION_RE = re.compile(r"^\s*（[^「」]*$")
DATE_RE = re.compile(r"^\s*[０-９0-9]{1,2}／[０-９0-9]{1,2}（.）")
TAG_RE = re.compile(r"<[^>]*>")
DROP_RE = re.compile(r"[\s「」『』（）()【】〔〕“”\"'…‥・、。，．,.！？!?～〜ー－―─‐\-*＊♪☆★♥♡:：;；]+")
NUM_RE = re.compile(r"\d+")
ANCHOR_GAP = 60
MIN_SCORE = 0.5

_kks = pykakasi.kakasi()


def expand_names(text: str) -> str:
    def rep(m: re.Match) -> str:
        full = NAME_TAGS[m.group(1)]
        return full[: int(m.group(2))] if m.group(2) else full
    return NAME_TAG_RE.sub(rep, text)


@lru_cache(maxsize=None)
def reading(text: str) -> str:
    t = expand_names(text.replace("\\n", ""))
    t = unicodedata.normalize("NFKC", TAG_RE.sub("", t))
    t = DROP_RE.sub("", t)
    if not t:
        return ""
    return "".join(item["hira"] for item in _kks.convert(t))


def load_remake(path: Path) -> tuple[list[str], list[str]]:
    rows = []
    with path.open(encoding="utf-8", newline="\n") as f:
        header = f.readline().rstrip("\n").split("\t")
        ja_col, en_col, idx_col = header.index("ja"), header.index("en"), header.index("index")
        for line in f:
            c = line.rstrip("\n").split("\t")
            rows.append((int(c[idx_col]), c[ja_col], c[en_col]))
    rows.sort()
    return [r[1] for r in rows], [r[2] for r in rows]


def span(nums: list[int]) -> str:
    return str(nums[0]) if len(nums) == 1 else f"{nums[0]}-{nums[-1]}"


def longest_increasing(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if not points:
        return []
    tails: list[int] = []
    tail_ids: list[int] = []
    prev = [-1] * len(points)
    for i, (_, r) in enumerate(points):
        k = bisect.bisect_left(tails, r)
        if k == len(tails):
            tails.append(r)
            tail_ids.append(i)
        else:
            tails[k] = r
            tail_ids[k] = i
        prev[i] = tail_ids[k - 1] if k else -1
    out = []
    i = tail_ids[-1]
    while i >= 0:
        out.append(points[i])
        i = prev[i]
    return out[::-1]


def densest_run(chain: list[tuple[int, int]]) -> list[tuple[int, int]]:
    best, cur = [], []
    for p in chain:
        if cur and p[1] - cur[-1][1] > ANCHOR_GAP:
            best = max(best, cur, key=len)
            cur = []
        cur.append(p)
    return max(best, cur, key=len)


class Matcher:
    def __init__(self, ja: list[str], en: list[str]):
        en = list(en)
        by_ja = defaultdict(list)
        for i, (j, e) in enumerate(zip(ja, en)):
            if e.strip():
                by_ja[j].append(i)
        ctx = lambda i, d: ja[i + d] if 0 <= i + d < len(ja) else None
        for i, (j, e) in enumerate(zip(ja, en)):
            if e.strip():
                continue
            for k in by_ja.get(j, ()):
                if any(ctx(i, d) is not None and ctx(i, d) == ctx(k, d) for d in (-2, -1, 1, 2)):
                    en[i] = en[k]
                    break
        self.ja, self.en = ja, en
        self.read = [reading(s) for s in ja]
        self.by_key: dict[str, list[int]] = defaultdict(list)
        for i, r in enumerate(self.read):
            if r:
                self.by_key[r].append(i)

    def align_gap(self, keys, msg_ids, lo, hi, result):
        p_chars, p_owner = [], []
        for n in msg_ids:
            p_chars.extend(keys[n])
            p_owner.extend([n] * len(keys[n]))
        r_chars, r_owner = [], []
        for i in range(lo, hi + 1):
            r_chars.extend(self.read[i])
            r_owner.extend([i] * len(self.read[i]))
        if not p_chars or not r_chars:
            return
        hits: dict[int, Counter] = defaultdict(Counter)
        sm = difflib.SequenceMatcher(None, p_chars, r_chars, autojunk=False)
        for a, b, size in sm.get_matching_blocks():
            if size < 2:
                continue
            for k in range(size):
                hits[p_owner[a + k]][r_owner[b + k]] += 1
        for n in msg_ids:
            if not keys[n] or not hits[n]:
                continue
            total = sum(hits[n].values())
            score = total / len(keys[n])
            if score < MIN_SCORE:
                continue
            idx = sorted(i for i, c in hits[n].items() if c >= 3 and c >= 0.2 * len(keys[n]))
            if not idx:
                idx = [hits[n].most_common(1)[0][0]]
            mine = set(NUM_RE.findall(keys[n]))
            theirs = set(NUM_RE.findall("".join(self.read[i] for i in idx)))
            if mine and theirs and not mine & theirs:
                continue
            result[n] = ("aligned", round(min(score, 1.0), 3), idx)

    def scene(self, msgs: list[tuple[list[int], str]]) -> list[tuple]:
        keys = ["" if DIRECTION_RE.match(t) or DATE_RE.match(t) else reading(t) for _, t in msgs]
        result: list[tuple | None] = [None] * len(msgs)

        points = []
        for n, k in enumerate(keys):
            for i in self.by_key.get(k, ()) if k else ():
                points.append((n, i))
        points.sort(key=lambda p: (p[0], -p[1]))
        chain = densest_run(longest_increasing(points))
        for n, i in chain:
            result[n] = ("exact", 1.0, [i])

        for n, k in enumerate(keys):
            if result[n] or not k or k not in self.by_key:
                continue
            p = next((result[j][2][-1] for j in range(n - 1, -1, -1) if result[j]), None)
            q = next((result[j][2][0] for j in range(n + 1, len(msgs)) if result[j]), None)
            near = p if p is not None else q
            if near is None:
                continue
            pick = min(self.by_key[k], key=lambda i: abs(i - near))
            if abs(pick - near) <= ANCHOR_GAP:
                result[n] = ("reuse", 1.0, [pick])

        bounds = [(-1, chain[0][1] - 8 if chain else 0)] + chain + \
                 [(len(msgs), chain[-1][1] + 8 if chain else -1)]
        for (n0, i0), (n1, i1) in zip(bounds, bounds[1:]):
            ids = [n for n in range(n0 + 1, n1) if result[n] is None]
            if not ids or not chain:
                continue
            lo, hi = max(0, i0 + (0 if n0 >= 0 else 0)), min(len(self.ja) - 1, i1)
            if n0 >= 0 and n1 < len(msgs):
                lo, hi = i0, i1
            self.align_gap(keys, ids, max(lo, 0), hi, result)

        used = {i for r in result if r for i in r[2]}
        n = 0
        while n < len(msgs):
            if result[n]:
                n += 1
                continue
            end = n
            while end < len(msgs) and result[end] is None:
                end += 1
            run = [j for j in range(n, end)
                   if not DIRECTION_RE.match(msgs[j][1]) and not DATE_RE.match(msgs[j][1])]
            if n > 0 and end < len(msgs) and run:
                p, q = result[n - 1][2][-1], result[end][2][0]
                free = [i for i in range(p + 1, q) if i not in used]
                if len(free) == len(run):
                    for j, i in zip(run, free):
                        result[j] = ("gap", 0.0, [i])
                        used.add(i)
            n = end

        rows = []
        for (nums, text), h in zip(msgs, result):
            if h:
                method, score, idx = h
                rows.append((span(nums), method, score, "+".join(map(str, idx)), text,
                             "".join(self.ja[i] for i in idx), " ".join(self.en[i] for i in idx)))
            else:
                if DIRECTION_RE.match(text):
                    method = "direction"
                elif DATE_RE.match(text):
                    method = "date"
                else:
                    method = "none"
                rows.append((span(nums), method, 0, "", text, "", ""))
        return rows


METHODS = ("exact", "aligned", "gap", "reuse", "direction", "date", "none")
