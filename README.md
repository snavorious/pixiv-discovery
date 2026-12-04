# pixiv-discovery

Shared id-existence and frontier-detection logic for pixiv content-type
seeders in this warrior family --
[`pixiv-ugoira-items`](https://github.com/snavorious/pixiv-ugoira-items)
and [`pixiv-novel-items`](https://github.com/snavorious/pixiv-novel-items)
both depend on this rather than each carrying their own copy.

## Why this exists

pixiv's illustration id space and novel id space are separate,
independently-issued sequences (confirmed live) -- this package does not
assume or need otherwise, and does not run any discovery "twice" against
the same space. What WAS duplicated, until this package existed, was the
*algorithm* for sweeping either one: a real bug (see `detect_frontier`'s
docstring) was found live in one seeder's frontier detection and had to
be manually, separately re-applied to the other's nearly-identical copy.
That is the specific, concrete cost this package removes -- fix the
algorithm once, both callers get the fix.

## What it provides

* `fetch(url, ua, retries=4, log=print)` -- a GET with this family's
  standard retry/backoff policy.
* `id_exists(url_fmt, item_id, ua, ...)` -- True if pixiv has issued an
  id (exists now, or did and was deleted), False only for pixiv's own
  "not yet issued" signature. `url_fmt` is a `%d`-style template (e.g.
  `"https://www.pixiv.net/ajax/illust/%d"`); the caller owns which pixiv
  content type, and therefore which id space, this checks.
* `exists_confirmed(url_fmt, start_id, run, ua, ...)` -- the local-gap-
  tolerant building block `detect_frontier` uses internally; exposed for
  callers that want it directly (e.g. a caller's own coarse scan).
* `detect_frontier(url_fmt, ua, ...)` -- a coarse step scan plus a
  run-confirmed binary search for the current id ceiling of whichever
  pixiv content type `url_fmt` names. See its own docstring for the real
  bug (a naive single-probe binary search converging on id `229` instead
  of pixiv's real ~30-million novel id ceiling) that led to this specific
  design.

## Live verification

Confirmed live against the real novel endpoint as of 2026-12-03:
`detect_frontier("https://www.pixiv.net/ajax/novel/%d", ua, seed=129,
margin=0)` correctly converges on `29792893`, consistent with the
previously-duplicated implementations' own live results before this
package replaced them.

## Deployment

A plain, dependency-free module -- callers add this repo's checkout
directory to `sys.path` (see either sibling seeder's own `DISCOVERY_DIR`
handling) and `import pixivdiscovery`.
