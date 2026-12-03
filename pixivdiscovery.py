"""pixivdiscovery.py - shared ID-existence and frontier-detection logic for
pixiv content-type seeders (pixiv-ugoira-items, pixiv-novel-items, and any
future sibling that needs to sweep one of pixiv's numeric id spaces).

Extracted out of pixiv-ugoira-items/pixiv-novel-items after a real bug
(see `detect_frontier`'s docstring) was found and fixed in one of them
and then had to be manually re-applied to the other, byte-for-byte --
exactly the kind of duplicated-logic cost a shared module avoids. The two
callers' id spaces are NOT the same (illustration ids and novel ids are
confirmed-live to be entirely separate, independently-issued sequences on
pixiv -- this module does not assume or require otherwise), so this does
not run any discovery "twice" against the same space; it just means the
one, previously-duplicated ALGORITHM only has to be fixed once.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


def fetch(url, ua, retries=4, log=print):
    """(http_status, raw_bytes) for one GET, with the same retry/backoff
    policy every caller in this warrior family uses."""
    last_exc = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": ua, "Referer": "https://www.pixiv.net/"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except Exception as exc:
            last_exc = exc
            log("retrying %s after %s" % (url, exc))
            time.sleep(2.0 * (attempt + 1))
    raise last_exc


def id_exists(url_fmt, item_id, ua, retries=4, log=print):
    """True if pixiv has issued this id (it exists now, or did and was
    deleted) for the ajax endpoint named by `url_fmt % item_id` -- False
    only for pixiv's own "not yet issued" signature (`error: true` with
    an EMPTY `message`; confirmed live, on both the illustration and
    novel ajax endpoints, to be the specific shape of a truly-never-issued
    id, distinct from a deleted one's non-empty Japanese message).

    `url_fmt` is a `%s`/`%d`-style template, e.g.
    `"https://www.pixiv.net/ajax/illust/%d"` -- the caller owns which
    pixiv content type (and therefore which id space) this checks.
    """
    status, body = fetch(url_fmt % item_id, ua, retries=retries, log=log)
    if status != 200:
        return False
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return False
    if not data.get("error"):
        return True
    return bool(data.get("message"))


def exists_confirmed(url_fmt, start_id, run, ua, log=print):
    """True if ANY id in [start_id, start_id+run) exists -- the id space
    around here is still "issued", a local gap notwithstanding. False
    only if the ENTIRE run comes back not-yet-issued, treated as
    genuinely past the frontier. See `detect_frontier`'s docstring for
    why a single-probe check is not reliable here."""
    return any(id_exists(url_fmt, start_id + i, ua, log=log) for i in range(run))


def detect_frontier(url_fmt, ua, log=print, margin=2_000_000, seed=1,
                    coarse_step=5_000_000, max_coarse_steps=200,
                    confirm_run=30):
    """Coarse step scan, then a run-confirmed binary search, for the
    current id ceiling of whichever pixiv content type `url_fmt` names.

    A real bug was found live during this module's original development
    (as pixiv-novel-items' own frontier detection): a naive single-probe
    binary search (exists below the frontier, doesn't above) converged on
    `229` as the "current ceiling" for pixiv's novel id space -- wrong by
    many orders of magnitude (real novel ids reach past 29 million as of
    this writing). Root cause, confirmed live: id existence has real,
    scattered gaps (deleted/cancelled works) -- novel id 230 and the
    entire 1,000,000-1,000,005 range return pixiv's own "not yet issued"
    signature even though ids immediately on either side of those gaps
    exist fine, which is wide enough to fool a single-probe binary search
    into stopping at a gap instead of the true frontier. The identical
    shape of bug was then found to also threaten pixiv-ugoira-items'
    OWN, separately-written frontier detection for the illustration id
    space (a different space, but not immune to the same kind of gap) --
    which is exactly the duplicated-fix cost that led to this module
    being extracted out as shared code in the first place.

    Fixed with `exists_confirmed`: a position is only treated as "past
    the frontier" once an entire run of consecutive ids (default 30) all
    come back not-yet-issued -- the real gaps found live during testing
    (at most about 100 ids wide) don't survive that. A coarse step scan
    first narrows to the window containing the true transition, then the
    run-confirmed binary search narrows further, before the usual safety
    margin is added on top.
    """
    if not id_exists(url_fmt, seed, ua, log=log):
        raise RuntimeError("seed id %s does not exist; cannot detect frontier" % seed)
    lo = seed
    hi = None
    pos = seed
    for _ in range(max_coarse_steps):
        pos += coarse_step
        if exists_confirmed(url_fmt, pos, confirm_run, ua, log=log):
            lo = pos
        else:
            hi = pos
            break
    else:
        raise RuntimeError("frontier not found after %d coarse steps of %d "
                           "from seed %s" % (max_coarse_steps, coarse_step, seed))

    while hi - lo > confirm_run:
        mid = (lo + hi) // 2
        if exists_confirmed(url_fmt, mid, confirm_run, ua, log=log):
            lo = mid
        else:
            hi = mid

    frontier = lo + margin
    log("detected id frontier for %r: last-confirmed-active-window %d "
       "(+%d margin) = %d" % (url_fmt, lo, margin, frontier))
    return frontier
