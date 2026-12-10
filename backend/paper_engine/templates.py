"""Deterministic MCQ templates. Every correct answer is COMPUTED (or taken from a small
curated fact table); distractors model common mistakes. Each generator takes a
random.Random and returns (stem, correct, distractors, complexity in [0, 1]).

All content is original synthetic material written for this prototype.
"""

from __future__ import annotations

import ipaddress
import math
import random
from collections import deque
from fractions import Fraction
from itertools import product
from typing import Callable

Item = tuple[str, str, list[str], float]
Gen = Callable[[random.Random], Item]

WORDS = [
    "algorithm", "compiler", "variable", "function", "pointer", "iterator", "database",
    "network", "protocol", "firewall", "encryption", "processor", "register", "kernel",
    "scheduler", "semaphore", "transaction", "recursion", "abstraction", "interface",
    "inheritance", "bandwidth", "throughput", "cache", "memory", "thread", "socket",
    "packet", "router", "gateway", "integer", "boolean", "string", "boundary", "module",
    "library", "framework", "deadlock", "mutex", "binary",
]


def fmt(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}"


def _code(s: str) -> str:
    return f"`{s}`"


# =========================== T01 Programming Fundamentals ===========================

def t01_intdiv(r: random.Random) -> Item:
    a = r.randint(10, 999) * r.choice([1, 1, -1])
    b = r.randint(2, 19) * r.choice([1, 1, 1, -1])
    op = r.choice(["//", "%"])
    expr = f"{a} {op} {b}"
    correct = a // b if op == "//" else a % b
    trunc_div = int(a / b)
    trunc_mod = int(math.fmod(a, b))
    d = [trunc_div, trunc_mod, correct + 1, correct - 1, a // b if op == "%" else a % b]
    cx = 0.25 + 0.5 * (a < 0 or b < 0) + 0.1 * (op == "%")
    return f"In Python 3, what does the expression {_code(expr)} evaluate to?", str(correct), [str(x) for x in d], cx


def t01_range(r: random.Random) -> Item:
    if r.random() < 0.3:
        s, e, st = r.randint(20, 90), r.randint(-20, 15), -r.randint(1, 7)
    else:
        s, e, st = r.randint(-10, 30), r.randint(31, 150), r.randint(1, 9)
    n = len(range(s, e, st))
    naive = abs(e - s) // abs(st)
    d = [naive, naive + 1, n + 1, n - 1, abs(e - s)]
    cx = 0.2 + 0.25 * (st != 1) + 0.35 * (st < 0)
    return (f"How many times does the body of the Python loop {_code(f'for i in range({s}, {e}, {st}):')} execute?",
            str(n), [str(x) for x in d], cx)


def t01_precedence(r: random.Random) -> Item:
    a, b, c, d = r.randint(2, 20), r.randint(2, 12), r.randint(2, 9), r.randint(2, 15)
    forms = [
        (f"{a} + {b} * {c} - {d}", f"({a} + {b}) * {c} - {d}", 0.15),
        (f"{a} - {b} // {c} * {d}", f"({a} - {b}) // {c} * {d}", 0.45),
        (f"({a} + {b}) * {c} % {d}", f"({a} + {b}) * ({c} % {d})", 0.55),
        (f"{a} ** 2 % {b} + {c}", f"{a} ** (2 % {b}) + {c}", 0.7),
        (f"-{a} ** 2 + {b} * {c}", f"(-{a}) ** 2 + {b} * {c}", 0.85),
    ]
    expr, alt, cx = r.choice(forms)
    val, wrong = eval(expr), eval(alt)  # noqa: S307  (integer literals generated above)
    return (f"What is the value of the Python 3 expression {_code(expr)}?", str(val),
            [str(wrong), str(val + 1), str(val - 2), str(val * 2)], cx)


def t01_bitwise(r: random.Random) -> Item:
    a, b = r.randint(5, 255), r.randint(5, 255)
    ops = {"&": a & b, "|": a | b, "^": a ^ b}
    if r.random() < 0.35:
        k = r.randint(1, 4)
        if r.random() < 0.5:
            expr, val, d = f"{a} << {k}", a << k, [a >> k, a * k, a << (k + 1)]
        else:
            expr, val, d = f"{a} >> {k}", a >> k, [a << k, a // k, a >> (k + 1)]
        return f"In Python, what does {_code(expr)} evaluate to?", str(val), [str(x) for x in d], 0.5
    op = r.choice(list(ops))
    d = [v for k2, v in ops.items() if k2 != op] + [a + b]
    cx = {"&": 0.4, "|": 0.45, "^": 0.65}[op]
    return f"In Python, what does {_code(f'{a} {op} {b}')} evaluate to?", str(ops[op]), [str(x) for x in d], cx


def t01_slice(r: random.Random) -> Item:
    w = r.choice(WORDS)
    n = len(w)
    if r.random() < 0.3:
        k = r.randint(2, n - 2)
        expr, val = f"s[-{k}:]", w[-k:]
        d = [w[-k - 1:], w[-k + 1:], w[:k]]
        cx = 0.6
    elif r.random() < 0.2:
        expr, val = "s[::-1]", w[::-1]
        d = [w[1:][::-1], w[:-1][::-1], w[::2]]
        cx = 0.5
    else:
        i = r.randint(0, n - 3)
        j = r.randint(i + 2, n)
        expr, val = f"s[{i}:{j}]", w[i:j]
        d = [w[i:j + 1], w[i + 1:j + 1], w[max(i - 1, 0):j - 1]]
        cx = 0.3
    return f'Given {_code(f"s = {w!r}")} in Python, what is {_code(expr)}?', repr(val), [repr(x) for x in d if x], cx


# ================================ T02 Data Structures ================================

def _ops_sequence(r: random.Random) -> tuple[list[str], list[int]]:
    vals = r.sample(range(10, 99), 8)
    ops, size, vi = [], 0, 0
    while vi < len(vals) and len(ops) < r.randint(6, 11):
        if size > 1 and r.random() < 0.35:
            ops.append("pop")
            size -= 1
        else:
            ops.append(f"push {vals[vi]}")
            vi += 1
            size += 1
    return ops, vals


def t02_stack_queue(r: random.Random) -> Item:
    ops, vals = _ops_sequence(r)
    st: list[int] = []
    q: deque[int] = deque()
    for op in ops:
        if op == "pop":
            st.pop()
            q.popleft()
        else:
            v = int(op.split()[1])
            st.append(v)
            q.append(v)
    if r.random() < 0.5:
        kind, ans = "stack", st[-1]
        names = [x.replace("push", "push").replace("pop", "pop") for x in ops]
        d = [q[0], st[0], vals[0]] + vals
        q_txt = "which element is at the top of the stack"
    else:
        kind, ans = "queue", q[0]
        names = [x.replace("push", "enqueue").replace("pop", "dequeue") for x in ops]
        d = [st[-1], q[-1], vals[0]] + vals
        q_txt = "which element is at the front of the queue"
    cx = min(1.0, 0.1 + 0.07 * len(ops) + 0.15 * (kind == "queue"))
    return (f"Starting from an empty {kind}, the operations {', '.join(names)} are performed. Afterwards, {q_txt}?",
            str(ans), [str(x) for x in d], cx)


def t02_heap_index(r: random.Random) -> Item:
    i = r.randint(3, 999)
    one = r.random() < 0.4
    rel = r.choice(["parent", "left child", "right child"])
    if one:
        f = {"parent": i // 2, "left child": 2 * i, "right child": 2 * i + 1}
        g = {"parent": (i - 1) // 2, "left child": 2 * i + 1, "right child": 2 * i + 2}
    else:
        f = {"parent": (i - 1) // 2, "left child": 2 * i + 1, "right child": 2 * i + 2}
        g = {"parent": i // 2, "left child": 2 * i, "right child": 2 * i + 1}
    d = [g[rel]] + [v for k, v in f.items() if k != rel] + [f[rel] + 1]
    base = "1-indexed" if one else "0-indexed"
    cx = 0.3 + 0.15 * one + 0.2 * (rel == "parent")
    return (f"A binary heap is stored in a {base} array. At which index is the {rel} of the node stored at index {i}?",
            str(f[rel]), [str(x) for x in d], cx)


def t02_tree_counts(r: random.Random) -> Item:
    k = r.randint(0, 2)
    if k == 0:
        h = r.randint(2, 30)
        ans = 2 ** (h + 1) - 1
        return (f"What is the maximum number of nodes in a binary tree of height {h} (a single root node has height 0)?",
                str(ans), [str(2 ** h - 1), str(2 ** (h + 1)), str(2 ** h)], 0.35)
    if k == 1:
        n = r.randint(5, 100000)
        ans = n.bit_length() - 1
        return (f"What is the minimum possible height of a binary tree containing {n} nodes (a single node has height 0)?",
                str(ans), [str(ans + 1), str(ans - 1), str(math.ceil(math.sqrt(n)))], 0.6)
    i = r.randint(3, 5000)
    return (f"A full binary tree (every node has 0 or 2 children) has {i} internal nodes. How many leaves does it have?",
            str(i + 1), [str(i), str(2 * i), str(i - 1)], 0.55)


def t02_hash_probe(r: random.Random) -> Item:
    m = r.choice([7, 11, 13, 17, 19, 23])
    home = r.randrange(m)
    keys = []
    while len(keys) < r.randint(3, 5):
        k = home + m * r.randint(1, 9) if r.random() < 0.6 else r.randint(10, 199)
        if k not in keys:
            keys.append(k)
    table: dict[int, int] = {}
    for k in keys:
        idx = k % m
        while idx in table:
            idx = (idx + 1) % m
        table[idx] = k
    last = keys[-1]
    ans = next(i for i, v in table.items() if v == last)
    d = [last % m, (ans + 1) % m, (last % m + len(keys)) % m, (ans - 1) % m]
    cx = 0.35 + 0.12 * ((ans - last % m) % m)
    return (f"Keys {', '.join(map(str, keys))} are inserted in this order into an empty hash table of size {m} "
            f"using h(k) = k mod {m} and linear probing. At which index is key {last} stored?",
            str(ans), [str(x) for x in d], min(cx, 1.0))


def t02_bst(r: random.Random) -> Item:
    vals = r.sample(range(1, 100), r.randint(5, 9))

    def height(seq: list[int]) -> tuple[int, int]:
        root: dict = {}
        hmax = 0
        leaves_tree: dict[int, list] = {}
        for v in seq:
            if not root:
                root = {"v": v, "l": None, "r": None}
                continue
            node, depth = root, 0
            while True:
                depth += 1
                side = "l" if v < node["v"] else "r"
                if node[side] is None:
                    node[side] = {"v": v, "l": None, "r": None}
                    break
                node = node[side]
            hmax = max(hmax, depth)

        def leaves(nd: dict | None) -> int:
            if nd is None:
                return 0
            if nd["l"] is None and nd["r"] is None:
                return 1
            return leaves(nd["l"]) + leaves(nd["r"])

        del leaves_tree
        return hmax, leaves(root)

    h, lv = height(vals)
    seq = ", ".join(map(str, vals))
    if r.random() < 0.5:
        return (f"The keys {seq} are inserted in this order into an empty binary search tree. What is the height of "
                f"the resulting tree (a single node has height 0)?", str(h),
                [str(h + 1), str(h - 1), str(len(vals) - 1), str(math.floor(math.log2(len(vals))))], 0.5 + 0.05 * len(vals) / 2)
    return (f"The keys {seq} are inserted in this order into an empty binary search tree. How many leaf nodes "
            f"does the resulting tree have?", str(lv), [str(lv + 1), str(lv - 1), str(len(vals) - lv), str(lv + 2)],
            0.55 + 0.04 * len(vals))


# ==================================== T03 Algorithms ====================================

def t03_binsearch(r: random.Random) -> Item:
    n = r.randint(10, 2_000_000)
    ans = n.bit_length()  # floor(log2 n) + 1
    return (f"What is the worst-case number of element comparisons made by binary search on a sorted array of {n} "
            f"elements (one comparison per probe)?", str(ans), [str(ans - 1), str(ans + 1), str(n // 2), str(ans + 2)],
            0.3 + 0.3 * (n > 10000))


def _theta(exp: Fraction | float | str, log: bool = False) -> str:
    if isinstance(exp, str):
        body = f"n^({exp})"
    elif exp == 0:
        body = "1"
    elif exp == 1:
        body = "n"
    else:
        body = f"n^{exp}"
    if log:
        body = "log n" if body == "1" else f"{body} log n"
    return f"Θ({body})"


def t03_master(r: random.Random) -> Item:
    a, b, dd = r.randint(1, 16), r.choice([2, 3, 4]), r.randint(0, 3)
    crit = math.log(a, b)
    if abs(crit - round(crit)) < 1e-9:
        crit_s: int | str = int(round(crit))
    else:
        crit_s = f"log_{b} {a}"
    if abs(crit - dd) < 1e-9:
        ans = _theta(dd, log=True)
    elif crit < dd:
        ans = _theta(dd)
    else:
        ans = _theta(crit_s) if isinstance(crit_s, str) else _theta(crit_s)
    f_txt = {0: "Θ(1)", 1: "Θ(n)"}.get(dd, f"Θ(n^{dd})")
    cands = [_theta(dd), _theta(dd, log=True), _theta(crit_s) if isinstance(crit_s, str) else _theta(crit_s),
             _theta(dd + 1), _theta(a), _theta(crit_s, log=True) if isinstance(crit_s, str) else _theta(crit_s, True)]
    cx = 0.55 + 0.25 * isinstance(crit_s, str) + 0.1 * (abs(crit - dd) < 1e-9)
    return (f"Using the Master Theorem, what is the solution of T(n) = {a}T(n/{b}) + {f_txt}?", ans, cands, cx)


def t03_gcd(r: random.Random) -> Item:
    g = r.randint(2, 40)
    a, b = g * r.randint(3, 60), g * r.randint(3, 60)
    if a == b:
        b += g
    if r.random() < 0.4:
        x, y, steps = max(a, b), min(a, b), 0
        while y:
            x, y = y, x % y
            steps += 1
        return (f"How many modulo (division) steps does Euclid's algorithm perform to compute gcd({max(a, b)}, {min(a, b)})?",
                str(steps), [str(steps + 1), str(steps - 1), str(math.gcd(a, b)), str(steps + 2)], 0.75)
    gg = math.gcd(a, b)
    return (f"What is gcd({a}, {b}) as computed by Euclid's algorithm?", str(gg),
            [str(a * b // gg), str(gg * 2), str(abs(a - b)), str(min(a, b) % gg + gg // 2 or 1)], 0.3)


def t03_coins(r: random.Random) -> Item:
    c2 = r.randint(3, 7)
    c3 = r.randint(c2 + 2, 15)
    amt = r.randint(c3 + 1, 40)
    inf = 10 ** 9
    dp = [0] + [inf] * amt
    for x in range(1, amt + 1):
        dp[x] = min(dp[x - c] + 1 for c in (1, c2, c3) if c <= x)
    greedy, rem = 0, amt
    for c in (c3, c2, 1):
        greedy += rem // c
        rem %= c
    cx = 0.5 + 0.35 * (greedy != dp[amt])
    return (f"Using dynamic programming, what is the minimum number of coins needed to make {amt} with unlimited "
            f"coins of denominations 1, {c2} and {c3}?", str(dp[amt]),
            [str(greedy), str(dp[amt] + 1), str(dp[amt] - 1), str(amt // c3 + 1)], cx)


def t03_sort_counts(r: random.Random) -> Item:
    n = r.randint(5, 400)
    k = r.randint(0, 2)
    if k == 0:
        return (f"How many comparisons does bubble sort (without the early-exit optimisation) perform on {n} elements?",
                str(n * (n - 1) // 2), [str(n * n), str(n * (n + 1) // 2), str((n - 1) ** 2)], 0.4)
    if k == 1:
        return (f"What is the maximum number of swaps performed by selection sort on an array of {n} elements?",
                str(n - 1), [str(n), str(n * (n - 1) // 2), str(n // 2)], 0.5)
    return (f"How many levels of merging does top-down merge sort perform on {n} elements?",
            str(math.ceil(math.log2(n))), [str(math.floor(math.log2(n)) + 2), str(n // 2), str(math.ceil(math.log2(n)) - 1)], 0.65)


def t03_fib(r: random.Random) -> Item:
    n = r.randint(8, 70)
    f = [0, 1]
    for _ in range(n + 1):
        f.append(f[-1] + f[-2])
    which = r.random() < 0.5
    if which:
        return (f"With F(0) = 0 and F(1) = 1, what is the Fibonacci number F({n}) computed bottom-up?",
                str(f[n]), [str(f[n - 1]), str(f[n + 1]), str(f[n] + 1)], 0.3 + 0.005 * n)
    calls = 2 * f[n + 1] - 1
    if n > 30:
        n = n % 25 + 5
        calls = 2 * f[n + 1] - 1
    return (f"How many calls (including the initial call) does the naive recursive fib(n) = fib(n-1) + fib(n-2) "
            f"with base cases n < 2 make for n = {n}?", str(calls), [str(f[n]), str(2 ** n), str(calls - 1)], 0.9)


# ================================= T04 Operating Systems =================================

def _waits(bursts: list[int]) -> tuple[float, float]:
    t, wt, tat = 0, 0, 0
    for b in bursts:
        wt += t
        t += b
        tat += t
    return wt / len(bursts), tat / len(bursts)


def t04_sched(r: random.Random) -> Item:
    bursts = [r.randint(1, 30) for _ in range(r.randint(3, 6))]
    names = ", ".join(f"P{i + 1}={b}" for i, b in enumerate(bursts))
    fw, ft = _waits(bursts)
    sw, st = _waits(sorted(bursts))
    pol = r.choice(["FCFS", "non-preemptive SJF"])
    metric = r.choice(["waiting", "turnaround"])
    vals = {("FCFS", "waiting"): fw, ("FCFS", "turnaround"): ft,
            ("non-preemptive SJF", "waiting"): sw, ("non-preemptive SJF", "turnaround"): st}
    ans = vals[(pol, metric)]
    d = [fmt(v) for k, v in vals.items() if k != (pol, metric)] + [fmt(ans + 1)]
    cx = 0.3 + 0.08 * len(bursts) + 0.15 * (pol != "FCFS")
    return (f"Processes arrive at time 0 in order with CPU bursts (ms) {names}. Under {pol} scheduling, what is the "
            f"average {metric} time in ms?", fmt(ans), d, min(cx, 1.0))


def t04_rr(r: random.Random) -> Item:
    bursts = [r.randint(2, 15) for _ in range(r.randint(3, 4))]
    qt = r.randint(2, 5)
    rem = list(bursts)
    q, t, done = deque(range(len(bursts))), 0, [0] * len(bursts)
    while q:
        i = q.popleft()
        run = min(qt, rem[i])
        t += run
        rem[i] -= run
        if rem[i]:
            q.append(i)
        else:
            done[i] = t
    tgt = r.randrange(len(bursts))
    names = ", ".join(f"P{i + 1}={b}" for i, b in enumerate(bursts))
    fc = sum(bursts[: tgt + 1])
    return (f"Processes arrive at time 0 in order P1, P2, ... with bursts (ms) {names}. With Round Robin and a time "
            f"quantum of {qt} ms (no switching overhead), at what time does P{tgt + 1} complete?", str(done[tgt]),
            [str(fc), str(done[tgt] + qt), str(sum(bursts)), str(done[tgt] - 1)], 0.8)


def t04_paging(r: random.Random) -> Item:
    p = r.randint(8, 13)
    ps = 2 ** p
    addr = r.randint(ps + 1, ps * 200)
    if r.random() < 0.5:
        return (f"With a page size of {ps} bytes, what is the page number of logical address {addr}?",
                str(addr // ps), [str(addr % ps), str(addr // ps + 1), str(addr // (ps // 2))], 0.4)
    return (f"With a page size of {ps} bytes, what is the page offset of logical address {addr}?",
            str(addr % ps), [str(addr // ps), str(ps - addr % ps), str((addr % ps) + 1)], 0.45)


def _faults(refs: list[int], frames: int, lru: bool) -> int:
    mem: list[int] = []
    faults = 0
    for x in refs:
        if x in mem:
            if lru:
                mem.remove(x)
                mem.append(x)
            continue
        faults += 1
        if len(mem) == frames:
            mem.pop(0)
        mem.append(x)
    return faults


def t04_faults(r: random.Random) -> Item:
    refs = [r.randint(0, 6) for _ in range(r.randint(9, 14))]
    fr = r.choice([3, 4])
    lru = r.random() < 0.5
    ans = _faults(refs, fr, lru)
    other = _faults(refs, fr, not lru)
    return (f"For the page reference string {' '.join(map(str, refs))} with {fr} initially empty frames, how many "
            f"page faults occur under {'LRU' if lru else 'FIFO'} replacement?", str(ans),
            [str(other), str(ans + 1), str(ans - 1), str(len(set(refs))), str(ans + 2)], 0.55 + 0.2 * lru)


def t04_addr(r: random.Random) -> Item:
    v, p = r.randint(24, 48), r.randint(10, 16)
    if r.random() < 0.5:
        return (f"A system uses {v}-bit virtual addresses and {2 ** p}-byte pages with a single-level page table. "
                f"How many page-table entries are needed?", f"2^{v - p}", [f"2^{v}", f"2^{p}", f"2^{v - p + 1}"], 0.6)
    k = r.randint(16, 40)
    unit = {10: "KiB", 20: "MiB", 30: "GiB", 40: "TiB"}
    base = max(u for u in unit if u <= k)
    return (f"How many address bits are needed to address every byte of a {2 ** (k - base)} {unit[base]} memory?",
            str(k), [str(k + 1), str(k - 1), str(k - base)], 0.25)


# ============================ T05 Database Management Systems ============================

def t05_cross(r: random.Random) -> Item:
    m, n = r.randint(3, 400), r.randint(3, 400)
    a, b = r.randint(2, 9), r.randint(2, 9)
    if r.random() < 0.5:
        return (f"Relation R has {m} tuples and relation S has {n} tuples. How many tuples are in R × S (Cartesian product)?",
                str(m * n), [str(m + n), str(max(m, n)), str(m * n - 1)], 0.15)
    return (f"Relation R has {a} attributes and {m} tuples; S has {b} attributes and {n} tuples. How many attributes "
            f"does R × S have?", str(a + b), [str(a * b), str(max(a, b)), str(a + b - 1)], 0.3)


def t05_sql_agg(r: random.Random) -> Item:
    vals: list[int | None] = [r.randint(1, 20) if r.random() > 0.25 else None for _ in range(r.randint(5, 8))]
    if all(v is None for v in vals) or None not in vals:
        vals[r.randrange(len(vals))] = None
        vals[r.randrange(len(vals))] = r.randint(1, 20)
    nn = [v for v in vals if v is not None]
    shown = ", ".join("NULL" if v is None else str(v) for v in vals)
    f = r.choice(["COUNT(*)", "COUNT(score)", "SUM(score)", "AVG(score)", "COUNT(DISTINCT score)"])
    res = {"COUNT(*)": str(len(vals)), "COUNT(score)": str(len(nn)), "SUM(score)": str(sum(nn)),
           "AVG(score)": fmt(sum(nn) / len(nn)), "COUNT(DISTINCT score)": str(len(set(nn)))}
    d = [v for k, v in res.items() if k != f] + [fmt(sum(nn) / len(vals)), str(len(nn) + 1)]
    cx = {"COUNT(*)": 0.2, "COUNT(score)": 0.5, "SUM(score)": 0.35, "AVG(score)": 0.7, "COUNT(DISTINCT score)": 0.6}[f]
    return (f"Table T has a column score with the values {shown}. What does SELECT {f} FROM T return?", res[f], d, cx)


def t05_blocking(r: random.Random) -> Item:
    rec = r.choice([60, 75, 100, 120, 150, 200, 250, 300])
    blk = r.choice([512, 1024, 2048, 4096])
    n = r.randint(1000, 100000)
    bfr = blk // rec
    ans = math.ceil(n / bfr)
    return (f"A file has {n} fixed-length records of {rec} bytes stored unspanned in {blk}-byte blocks. How many "
            f"blocks are needed?", str(ans), [str(math.ceil(n * rec / blk)), str(n // bfr), str(ans + bfr)], 0.65)


def t05_btree(r: random.Random) -> Item:
    m = r.randint(3, 400)
    k = r.randint(0, 2)
    if k == 0:
        return (f"In a B-tree of order {m} (at most {m} children per node), what is the maximum number of keys in a node?",
                str(m - 1), [str(m), str(m // 2), str(m + 1)], 0.35)
    if k == 1:
        return (f"In a B-tree of order {m}, what is the minimum number of children of a non-root internal node?",
                str(math.ceil(m / 2)), [str(m // 2 - 1 if m // 2 - 1 > 0 else m), str(m - 1), str(math.ceil(m / 2) + 1)], 0.6)
    return (f"In a B-tree of order {m}, what is the minimum number of keys in a non-root node?",
            str(math.ceil(m / 2) - 1), [str(math.ceil(m / 2)), str(m - 1), str(math.ceil(m / 2) + 1)], 0.7)


def t05_superkeys(r: random.Random) -> Item:
    n = r.randint(3, 12)
    k = r.randint(1, min(3, n - 1))
    return (f"A relation has {n} attributes and exactly one candidate key, consisting of {k} attribute(s). How many "
            f"superkeys does it have?", str(2 ** (n - k)), [str(2 ** n), str(2 ** (n - k) - 1), str(2 ** k), str(n - k)],
            0.75 + 0.05 * (k > 1))


def t05_join(r: random.Random) -> Item:
    rr = [(r.randint(1, 9), r.randint(1, 4)) for _ in range(r.randint(3, 5))]
    ss = [(r.randint(1, 4), r.randint(10, 99)) for _ in range(r.randint(3, 5))]
    rr, ss = sorted(set(rr)), sorted(set(ss))
    ans = sum(1 for _, b in rr for b2, _ in ss if b == b2)
    rt = ", ".join(f"({a},{b})" for a, b in rr)
    st = ", ".join(f"({b},{c})" for b, c in ss)
    return (f"R(A,B) = {{{rt}}} and S(B,C) = {{{st}}}. How many tuples are in the natural join R ⋈ S?",
            str(ans), [str(len(rr) * len(ss)), str(ans + 1), str(len(rr) + len(ss)), str(max(ans - 1, 0)), str(ans + 2)],
            0.6)


# ================================= T06 Computer Networks =================================

PORTS = [("HTTP", 80), ("HTTPS", 443), ("SSH", 22), ("FTP control", 21), ("SMTP", 25), ("DNS", 53),
         ("Telnet", 23), ("POP3", 110), ("IMAP", 143), ("SNMP", 161), ("RDP", 3389), ("LDAP", 389),
         ("NTP", 123), ("FTP data", 20), ("DHCP server", 67), ("MySQL", 3306), ("PostgreSQL", 5432)]


def t06_hosts(r: random.Random) -> Item:
    n = r.randint(8, 30)
    h = 32 - n
    return (f"How many usable host addresses does an IPv4 /{n} subnet provide?", str(2 ** h - 2),
            [str(2 ** h), str(2 ** h - 1), str(2 ** (h - 1))], 0.3 + 0.02 * (30 - n) / 2)


def t06_netaddr(r: random.Random) -> Item:
    n = r.randint(9, 30)
    ip = ipaddress.IPv4Address(r.randint(0x0A000000, 0xDFFFFFFF))
    net = ipaddress.IPv4Network(f"{ip}/{n}", strict=False)
    if r.random() < 0.5:
        ans, d = net.network_address, [net.broadcast_address, ip, net.network_address + 1]
        what = "network address"
    else:
        ans, d = net.broadcast_address, [net.network_address, net.broadcast_address - 1, ip]
        what = "broadcast address"
    cx = 0.45 + 0.35 * (n % 8 != 0)
    return f"What is the {what} of the subnet containing host {ip}/{n}?", str(ans), [str(x) for x in d], cx


def t06_delay(r: random.Random) -> Item:
    L = r.choice([500, 1000, 1250, 1500, 2000, 4000, 9000])
    R = r.choice([1, 2, 5, 10, 20, 100])
    if r.random() < 0.5:
        ms = L * 8 / (R * 1e6) * 1e3
        return (f"What is the transmission delay of a {L}-byte packet on a {R} Mbps link, in milliseconds?",
                fmt(ms, 3), [fmt(ms / 8, 3), fmt(ms * 1000, 3), fmt(ms * 2, 3)], 0.5)
    rtt = r.choice([10, 20, 40, 50, 80, 100, 150])
    bdp = R * 1e6 * rtt / 1e3 / 8
    return (f"What is the bandwidth-delay product, in bytes, of a {R} Mbps link with a round-trip time of {rtt} ms?",
            str(int(bdp)), [str(int(bdp * 8)), str(int(bdp / 2)), str(int(bdp * 2))], 0.75)


def t06_ports(r: random.Random) -> Item:
    svc, port = r.choice(PORTS)
    others = [p for s, p in PORTS if p != port]
    if r.random() < 0.5:
        return (f"Which well-known port number is assigned by default to {svc}?", str(port),
                [str(x) for x in r.sample(others, 3)], 0.2 if port in (80, 443, 22) else 0.45)
    return (f"Which protocol or service uses well-known port {port} by default?", svc,
            r.sample([s for s, p in PORTS if p != port and s.split()[0] != svc.split()[0]], 3),
            0.2 if port in (80, 443, 22) else 0.5)


def t06_subnetting(r: random.Random) -> Item:
    n = r.choice([8, 16, 20, 22, 24])
    k = r.randint(1, 30 - n - 1)
    if r.random() < 0.5:
        return (f"A /{n} network is divided by borrowing {k} host bits. How many subnets are created?",
                str(2 ** k), [str(2 ** k - 2), str(k * 2), str(2 ** (k + 1))], 0.45)
    return (f"A /{n} network is divided by borrowing {k} host bits. What is the prefix length of each subnet?",
            f"/{n + k}", [f"/{n - k}" if n - k > 0 else "/0", f"/{n + k + 1}", f"/{32 - k}"], 0.35)


# =================================== T07 Cybersecurity ===================================

HASHES = [("MD5", 128), ("SHA-1", 160), ("SHA-224", 224), ("SHA-256", 256), ("SHA-384", 384), ("SHA-512", 512)]
ATTACKS = [
    ("SQL injection", ["a login form concatenates the user-supplied username directly into a database query string",
                       "an attacker enters ' OR '1'='1 into a search box and receives every row of a table"]),
    ("Cross-site scripting (XSS)", ["a forum stores a post containing a <script> tag that runs in other users' browsers",
                                    "an error page echoes an unescaped URL parameter back into the HTML response"]),
    ("Cross-site request forgery (CSRF)", ["a hidden image tag on a malicious site triggers a funds transfer using the victim's existing session cookie",
                                           "a state-changing form on a banking site accepts requests without any anti-forgery token"]),
    ("Phishing", ["an email impersonating the IT department asks staff to re-enter their password on a look-alike site",
                  "a text message with a fake parcel-tracking link collects card details"]),
    ("Man-in-the-middle attack", ["an attacker on public Wi-Fi intercepts and relays traffic between a laptop and a website",
                                  "ARP spoofing lets an attacker read traffic between two hosts on a LAN"]),
    ("Denial of service (DoS)", ["thousands of half-open TCP connections exhaust a server's connection table",
                                 "a web server is flooded with requests until legitimate users cannot connect"]),
    ("Buffer overflow", ["a C program copies user input into a fixed 64-byte array with strcpy and overwrites the return address",
                         "an over-long input overwrites adjacent stack memory and redirects execution"]),
    ("Brute-force attack", ["an attacker systematically tries every 4-digit PIN against a login service",
                            "a script attempts millions of password guesses against an exposed SSH service"]),
    ("Ransomware", ["malware encrypts a hospital's file shares and demands cryptocurrency for the decryption key",
                    "files on a workstation are encrypted and a ransom note is left in every folder"]),
    ("Privilege escalation", ["a normal user exploits a misconfigured setuid binary to obtain a root shell",
                              "an application account gains administrator rights through an unpatched kernel flaw"]),
    ("Session hijacking", ["an attacker steals a valid session cookie and uses it to act as the logged-in user",
                           "a predictable session identifier lets an attacker take over another user's session"]),
    ("Directory traversal", ["a request for ../../etc/passwd returns a system file from a web server",
                             "a download endpoint accepts a filename containing ../ sequences and serves arbitrary files"]),
]
COUNTERMEASURE = {
    "SQL injection": "Parameterised queries (prepared statements)",
    "Cross-site scripting (XSS)": "Context-aware output encoding",
    "Cross-site request forgery (CSRF)": "Anti-CSRF tokens",
    "Brute-force attack": "Account lockout and rate limiting",
    "Buffer overflow": "Bounds-checked copying and stack canaries",
    "Directory traversal": "Canonicalising and whitelisting file paths",
    "Session hijacking": "Secure, HttpOnly session cookies with rotation",
    "Man-in-the-middle attack": "Authenticated encryption with certificate validation (TLS)",
}


def t07_caesar(r: random.Random) -> Item:
    w = r.choice(WORDS).upper()
    k = r.randint(1, 25)

    def sh(s: str, n: int) -> str:
        return "".join(chr((ord(c) - 65 + n) % 26 + 65) for c in s)

    if r.random() < 0.5:
        return (f"Encrypt the plaintext {w} with a Caesar cipher using a right shift of {k}.", sh(w, k),
                [sh(w, -k), sh(w, k + 1), sh(w, k - 1)], 0.3 + 0.01 * k)
    c = sh(w, k)
    return (f"The ciphertext {c} was produced by a Caesar cipher with a right shift of {k}. What is the plaintext?",
            w, [sh(c, k), sh(w, 1), sh(w, -1)], 0.45 + 0.01 * k)


def t07_keyspace(r: random.Random) -> Item:
    c, desc = r.choice([(10, "digits"), (26, "lowercase letters"), (36, "lowercase letters and digits"),
                        (52, "upper- and lowercase letters"), (62, "letters and digits"), (94, "printable ASCII symbols")])
    L = r.randint(4, 16)
    if r.random() < 0.5:
        return (f"How many distinct passwords of exactly {L} characters can be formed from an alphabet of {c} {desc}?",
                f"{c}^{L}", [f"{L}^{c}", f"{c}×{L}", f"{c}^{L - 1}"], 0.35)
    bits = L * math.log2(c)
    return (f"What is the entropy, in bits, of a uniformly random {L}-character password drawn from {c} {desc}?",
            fmt(bits, 1), [fmt(bits / 2, 1), fmt(c * L / 8, 1), fmt(L * math.log10(c), 1)], 0.7)


def t07_hash(r: random.Random) -> Item:
    name, bits = r.choice(HASHES)
    others = [b for n, b in HASHES if b != bits]
    if r.random() < 0.5:
        return (f"What is the digest length, in bits, of {name}?", str(bits), [str(x) for x in r.sample(others, 3)], 0.3)
    return (f"How many hexadecimal characters are needed to write a {name} digest?", str(bits // 4),
            [str(bits // 8), str(bits), str(bits // 2)], 0.55)


def t07_rsa(r: random.Random) -> Item:
    primes = [p for p in range(5, 120) if all(p % d for d in range(2, int(p ** 0.5) + 1))]
    p, q = r.sample(primes, 2)
    n = p * q
    if r.random() < 0.5:
        phi = (p - 1) * (q - 1)
        return (f"In textbook RSA with primes p = {p} and q = {q}, what is φ(n)?", str(phi),
                [str(n), str(n - 1), str((p + 1) * (q + 1))], 0.6)
    m, e = r.randint(2, min(n - 1, 50)), r.choice([3, 5, 7])
    return (f"In textbook RSA with n = {n} and public exponent e = {e}, what is the ciphertext of message m = {m}?",
            str(pow(m, e, n)), [str(m ** e), str((m * e) % n), str(pow(m, e - 1, n)), str(pow(m, e + 1, n))], 0.85)


def t07_xor(r: random.Random) -> Item:
    a, b = r.randint(0, 255), r.randint(0, 255)
    return (f"What is 0x{a:02X} XOR 0x{b:02X}?", f"0x{a ^ b:02X}",
            [f"0x{a & b:02X}", f"0x{a | b:02X}", f"0x{(a + b) & 0xFF:02X}", f"0x{(~(a ^ b)) & 0xFF:02X}"], 0.5)


def t07_attack(r: random.Random) -> Item:
    name, scen = r.choice(ATTACKS)
    s = r.choice(scen)
    others = [a for a, _ in ATTACKS if a != name]
    if name in COUNTERMEASURE and r.random() < 0.4:
        cm = [v for k, v in COUNTERMEASURE.items() if k != name]
        return (f"Which countermeasure most directly prevents the following: {s}?", COUNTERMEASURE[name],
                r.sample(cm, 3), 0.65)
    return f"Which attack is described by the following scenario: {s}?", name, r.sample(others, 3), 0.25


# ============================== T08 Computer Architecture ==============================

def t08_conv(r: random.Random) -> Item:
    n = r.randint(17, 4095)
    base = r.choice(["binary", "hexadecimal", "octal"])
    f = {"binary": lambda x: bin(x)[2:], "hexadecimal": lambda x: hex(x)[2:].upper(), "octal": lambda x: oct(x)[2:]}[base]
    d = [f(n + 1), f(n - 1), f(n ^ 1 << r.randint(1, 3)), f(n * 2)]
    return f"What is the decimal number {n} written in {base}?", f(n), d, 0.25 + 0.15 * (base == "octal") + 0.00005 * n


def t08_twos(r: random.Random) -> Item:
    k = r.choice([8, 12, 16])
    n = r.randint(1, 2 ** (k - 1) - 1)
    pat = format((-n) & (2 ** k - 1), f"0{k}b")
    if r.random() < 0.5:
        ones = format((~n) & (2 ** k - 1), f"0{k}b")
        return (f"What is the {k}-bit two's complement representation of -{n}?", pat,
                [ones, format(n, f"0{k}b"), "1" + format(n, f"0{k - 1}b")], 0.55)
    return (f"The {k}-bit pattern {pat} is interpreted as a two's complement integer. What is its value?", str(-n),
            [str(int(pat, 2)), str(-n - 1), str(n)], 0.7)


def t08_cache(r: random.Random) -> Item:
    a = r.choice([32, 40, 48])
    cs = r.randint(12, 20)
    bs = r.randint(4, 7)
    ways = r.choice([1, 2, 4, 8])
    wl = r.choice([1, 2, 3]) if ways > 1 else 0
    idx = cs - bs - wl
    tag = a - idx - bs
    org = "direct-mapped" if ways == 1 else f"{2 ** wl}-way set-associative"
    part = r.choice(["tag", "index", "offset"])
    vals = {"tag": tag, "index": idx, "offset": bs}
    d = [v for k, v in vals.items() if k != part] + [vals[part] + 1, vals[part] - 1]
    return (f"A {org} cache of {2 ** (cs - 10)} KiB with {2 ** bs}-byte blocks uses {a}-bit byte addresses. How many "
            f"{part} bits does an address have?", str(vals[part]), [str(x) for x in d],
            0.5 + 0.2 * (ways > 1) + 0.1 * (part == "tag"))


def t08_cpu_time(r: random.Random) -> Item:
    ic = r.randint(1, 50) * 10 ** 6
    cpi = r.choice([1.0, 1.2, 1.5, 2.0, 2.5, 3.0])
    ghz = r.choice([1.0, 1.5, 2.0, 2.5, 3.0, 4.0])
    ms = ic * cpi / (ghz * 1e9) * 1e3
    return (f"A program executes {ic // 10 ** 6} million instructions with an average CPI of {cpi} on a {ghz} GHz "
            f"processor. What is the CPU time in ms?", fmt(ms, 3), [fmt(ms * cpi, 3), fmt(ms / cpi, 3), fmt(ms * ghz, 3)], 0.55)


def t08_amdahl(r: random.Random) -> Item:
    f = r.choice([0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.9, 0.95])
    s = r.choice([2, 4, 5, 8, 10, 16, 20])
    sp = 1 / ((1 - f) + f / s)
    return (f"By Amdahl's law, what is the overall speedup if {int(f * 100)}% of a program's execution time is "
            f"accelerated by a factor of {s}?", fmt(sp), [fmt(f * s), fmt(s), fmt(1 / (1 - f)), fmt(1 + f * (s - 1) / 2)], 0.7)


# ================================= T09 Software Engineering =================================

def t09_cyclo(r: random.Random) -> Item:
    if r.random() < 0.5:
        n = r.randint(5, 60)
        e = n + r.randint(0, 25)
        p = r.choice([1, 1, 2])
        return (f"A control-flow graph has {e} edges, {n} nodes and {p} connected component(s). What is its "
                f"cyclomatic complexity?", str(e - n + 2 * p), [str(e - n), str(e - n + p), str(e + n)], 0.45 + 0.15 * (p == 2))
    d = r.randint(1, 40)
    return (f"A single function contains {d} binary decision points (if/while conditions). What is its McCabe "
            f"cyclomatic complexity?", str(d + 1), [str(d), str(2 * d), str(d + 2)], 0.3)


def t09_channels(r: random.Random) -> Item:
    n = r.randint(3, 60)
    return (f"How many pairwise communication channels exist in a project team of {n} people?", str(n * (n - 1) // 2),
            [str(n * (n - 1)), str(n), str(n * (n + 1) // 2)], 0.3)


def t09_avail(r: random.Random) -> Item:
    mtbf, mttr = r.randint(100, 5000), r.randint(1, 72)
    a = mtbf / (mtbf + mttr) * 100
    return (f"A system has an MTBF of {mtbf} hours and an MTTR of {mttr} hours. What is its availability (%)?", fmt(a),
            [fmt(mttr / (mtbf + mttr) * 100), fmt((mtbf - mttr) / mtbf * 100), fmt(mtbf / (mtbf + 2 * mttr) * 100)], 0.5)


def t09_bva(r: random.Random) -> Item:
    n = r.randint(1, 30)
    if r.random() < 0.5:
        return (f"Using standard (single-fault) boundary value analysis, how many test cases are needed for a function "
                f"with {n} independent input variables?", str(4 * n + 1), [str(6 * n + 1), str(5 ** n), str(4 * n)], 0.6)
    return (f"Using robustness testing (single-fault boundary value analysis including out-of-range values), how many "
            f"test cases are needed for {n} input variables?", str(6 * n + 1), [str(4 * n + 1), str(7 ** n), str(6 * n)], 0.75)


def t09_cocomo(r: random.Random) -> Item:
    mode, (a, b) = r.choice([("organic", (2.4, 1.05)), ("semi-detached", (3.0, 1.12)), ("embedded", (3.6, 1.20))])
    kloc = r.randint(5, 400)
    e = a * kloc ** b
    return (f"Using Basic COCOMO for an {mode} project of {kloc} KLOC (effort = {a} × KLOC^{b}), what is the "
            f"estimated effort in person-months?", fmt(e, 1), [fmt(a * kloc, 1), fmt(e * b, 1), fmt(kloc ** b, 1)], 0.8)


def t09_defect(r: random.Random) -> Item:
    loc = r.randint(2, 200) * 1000
    dft = r.randint(5, 600)
    dd = dft / (loc / 1000)
    return (f"A release of {loc} lines of code had {dft} defects reported. What is the defect density per KLOC?",
            fmt(dd), [fmt(dft / loc * 100), fmt(loc / 1000 / dft), fmt(dd * 10)], 0.35)


# ============================ T10 Discrete Mathematics and Logic ============================

def t10_comb(r: random.Random) -> Item:
    n = r.randint(5, 30)
    k = r.randint(2, min(8, n - 1))
    if r.random() < 0.5:
        return (f"In how many ways can a committee of {k} be chosen from {n} people?", str(math.comb(n, k)),
                [str(math.perm(n, k)), str(n ** k), str(math.comb(n, k - 1))], 0.35)
    return (f"In how many ways can {k} distinct prizes be awarded to {k} different people chosen from {n} candidates?",
            str(math.perm(n, k)), [str(math.comb(n, k)), str(k ** n), str(n ** k)], 0.5)


def t10_truth(r: random.Random) -> Item:
    lits = ["p", "q", "r", "¬p", "¬q", "¬r"]
    ops = [("∧", "and"), ("∨", "or"), ("→", "imp")]
    a, b, c = r.sample(lits, 3)
    (o1, k1), (o2, k2) = r.choice(ops), r.choice(ops)
    shape = r.random() < 0.5
    txt = f"({a} {o1} {b}) {o2} {c}" if shape else f"{a} {o1} ({b} {o2} {c})"

    def ev(x: bool, y: bool, kind: str) -> bool:
        return {"and": x and y, "or": x or y, "imp": (not x) or y}[kind]

    def val(lit: str, env: dict) -> bool:
        return (not env[lit[1]]) if lit.startswith("¬") else env[lit]

    cnt = 0
    for pv, qv, rv in product([False, True], repeat=3):
        env = {"p": pv, "q": qv, "r": rv}
        A, B, C = val(a, env), val(b, env), val(c, env)
        res = ev(ev(A, B, k1), C, k2) if shape else ev(A, ev(B, C, k2), k1)
        cnt += res
    return (f"In the 8-row truth table over p, q, r, in how many rows is {txt} true?", str(cnt),
            [str(8 - cnt), str((cnt + 1) % 9), str((cnt + 2) % 9), str(abs(cnt - 2))], 0.45 + 0.15 * ("imp" in (k1, k2)))


def t10_modpow(r: random.Random) -> Item:
    a, b, m = r.randint(2, 30), r.randint(5, 60), r.randint(5, 40)
    ans = pow(a, b, m)
    return (f"What is {a}^{b} mod {m}?", str(ans), [str((a * b) % m), str((ans + 1) % m), str(pow(a, b - 1, m)),
                                                       str((ans + 2) % m)], 0.65)


def t10_graph(r: random.Random) -> Item:
    k = r.randint(0, 2)
    n = r.randint(4, 300)
    if k == 0:
        return (f"How many edges does the complete graph K_{n} have?", str(n * (n - 1) // 2),
                [str(n * (n - 1)), str(n - 1), str(n * n)], 0.3)
    if k == 1:
        return (f"How many edges does a tree with {n} vertices have?", str(n - 1), [str(n), str(n + 1), str(2 * n - 2)], 0.2)
    e = r.randint(n, 3 * n)
    return (f"A simple undirected graph has {n} vertices and {e} edges. What is the sum of the degrees of all vertices?",
            str(2 * e), [str(e), str(n * e), str(e + n)], 0.4)


def t10_pigeon(r: random.Random) -> Item:
    n, k = r.randint(3, 40), r.randint(2, 9)
    return (f"What is the minimum number of objects that must be placed into {n} boxes to guarantee that some box "
            f"contains at least {k} objects?", str(n * (k - 1) + 1), [str(n * k), str(n * (k - 1)), str(n + k)], 0.6)


def t10_bitstrings(r: random.Random) -> Item:
    n = r.randint(5, 24)
    if r.random() < 0.5:
        k = r.randint(1, n - 1)
        return (f"How many bit strings of length {n} contain exactly {k} ones?", str(math.comb(n, k)),
                [str(2 ** n), str(math.perm(n, k)), str(n * k)], 0.5)
    return (f"How many subsets does a set with {n} elements have?", str(2 ** n), [str(n * n), str(2 ** n - 1), str(math.factorial(n) if n < 10 else 2 ** (n + 1))], 0.2)


TOPIC_GENERATORS: dict[str, list[Gen]] = {
    "T01": [t01_intdiv, t01_range, t01_precedence, t01_bitwise, t01_slice],
    "T02": [t02_stack_queue, t02_heap_index, t02_tree_counts, t02_hash_probe, t02_bst],
    "T03": [t03_binsearch, t03_master, t03_gcd, t03_coins, t03_sort_counts, t03_fib],
    "T04": [t04_sched, t04_rr, t04_paging, t04_faults, t04_addr],
    "T05": [t05_cross, t05_sql_agg, t05_blocking, t05_btree, t05_superkeys, t05_join],
    "T06": [t06_hosts, t06_netaddr, t06_delay, t06_ports, t06_subnetting],
    "T07": [t07_caesar, t07_keyspace, t07_hash, t07_rsa, t07_xor, t07_attack],
    "T08": [t08_conv, t08_twos, t08_cache, t08_cpu_time, t08_amdahl],
    "T09": [t09_cyclo, t09_channels, t09_avail, t09_bva, t09_cocomo, t09_defect],
    "T10": [t10_comb, t10_truth, t10_modpow, t10_graph, t10_pigeon, t10_bitstrings],
}
