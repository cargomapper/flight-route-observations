"""Ephemeral UTC boundary evidence. Never publish aircraft identifiers."""
import math

def split_at_midnight(doc, midnight, previous):
    """Retain the last departure or the first landing, never intermediate legs."""
    base = doc['timestamp']
    trace = doc['trace']
    part = []
    for row in reversed(trace) if previous else trace:
        t = base + row[0]
        if not math.isfinite(t) or not (midnight-86400 <= t < midnight if previous else midnight <= t < midnight+86400):
            return
        if not part and abs(t-midnight)>300:
            return
        if row[6] & 3 and not (previous and row[3]=='ground'):
            return
        part.append([t,*row[1:7]])
        if row[3]=='ground':
            if len(part)>1:
                return part[::-1] if previous else part

def join_boundary(doc, midnight, tail):
    head = split_at_midnight(doc, midnight, False)
    if head and 0 < head[0][0]-tail[-1][0] <= 300:
        return dict(t=doc['t'],trace=tail+head)
