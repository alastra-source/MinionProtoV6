# -*- coding: utf-8 -*-
import re


def _tokens(v):
    s = str(v or "").strip().lower()
    if not s:
        return []
    out = []
    for m in re.finditer(r"\d+|[a-z]+", s):
        t = m.group(0)
        out.append(int(t) if t.isdigit() else t)
    return out


def version_key(v):
    """Ключ для сортировки без TypeError."""
    return tuple((0, x) if isinstance(x, int) else (1, str(x)) for x in _tokens(v))


def cmp_versions(a, b):
    ta, tb = _tokens(a), _tokens(b)
    if ta == tb:
        return 0
    for x, y in zip(ta, tb):
        if x == y:
            continue
        if isinstance(x, int) and isinstance(y, int):
            return -1 if x < y else 1
        sx, sy = str(x), str(y)
        return -1 if sx < sy else 1
    return -1 if len(ta) < len(tb) else 1
