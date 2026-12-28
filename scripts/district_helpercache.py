"""What TMDb Helper's service told about a title, kept over a restart of Kodi (imported, never run).

special://profile/addon_data/skin.district/helpercache.json, {key: [saved, value]}, two kinds of key:

    fanart:<movie|tv>:<tmdb id>   the title's online fanart, a list of addresses (district_host.OnlineFanart)
    names:<title>                 director, writer and country Kodi does not know, {name: text} (district_facts.Facts)

The service looks every focused title up all the same: this is only there at once. One object (cache) for all threads of District's
Python instance; the host loop saves it (tick), at most every SAVE_EVERY seconds, and when it ends.
"""
import threading
import time

import xbmc
import xbmcvfs

from district_common import logger, read_items, write_items

log = logger('district_helpercache')

FILE = 'special://profile/addon_data/skin.district/helpercache.json'
VERSION = 1
DAY = 24 * 3600
FANART = 'fanart:'
NAMES = 'names:'
KINDS = {FANART: (30 * DAY, list), NAMES: (90 * DAY, dict)}  # how long an entry counts, and what its value is
MAX = 1500           # titles of each kind (the oldest are dropped)
SAVE_EVERY = 60.0
RENEW = DAY          # an unchanged value gets a new date only after this long: no writing for every title seen again


def valid(key, entry, now):
    if key.endswith(':'):  # of no title
        return False
    for kind, (ttl, form) in KINDS.items():
        if key.startswith(kind):
            return (isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], (int, float))
                    and isinstance(entry[1], form) and -DAY < now - entry[0] < ttl)
    return False


def trimmed(items, now):
    """The entries that still count, at most MAX of each kind."""
    kept = {}
    for kind in KINDS:
        mine = [(key, entry) for key, entry in items.items() if key.startswith(kind) and valid(key, entry, now)]
        mine.sort(key=lambda pair: pair[1][0], reverse=True)
        kept.update(mine[:MAX])
    return kept


class HelperCache:

    def __init__(self):
        self.lock = threading.Lock()    # items
        self.saving = threading.Lock()  # the file
        self.items = None               # read with the first use
        self.dirty = False
        self.due = 0.0

    def _load(self):
        if self.items is None:
            self.items = trimmed(read_items(xbmcvfs.translatePath(FILE), VERSION), time.time())

    def get(self, key):
        """The value, None when there is none or it is too old."""
        with self.lock:
            self._load()
            entry = self.items.get(key)
            return entry[1] if entry and valid(key, entry, time.time()) else None

    def put(self, key, value):
        now = time.time()
        with self.lock:
            self._load()
            entry = self.items.get(key)
            if entry and entry[1] == value and now - entry[0] < RENEW:
                return
            self.items[key] = [int(now), value]
            if not self.dirty:
                self.dirty, self.due = True, now + SAVE_EVERY

    def tick(self, now):
        """In the host loop: saves in a thread of its own once it is time."""
        if self.dirty and now >= self.due:
            self.due = now + SAVE_EVERY
            threading.Thread(target=self.save).start()

    def save(self):
        with self.saving:
            with self.lock:
                if not self.dirty:
                    return
                self.dirty = False
                mine = dict(self.items)
            path, now = xbmcvfs.translatePath(FILE), time.time()
            # an instance that is just ending may have saved as well: the newer entry wins
            merged = read_items(path, VERSION)
            for key, entry in mine.items():
                old = merged.get(key)
                if not valid(key, old, now) or old[0] <= entry[0]:
                    merged[key] = entry
            merged = trimmed(merged, now)
            try:
                write_items(path, VERSION, merged)
            except OSError as exc:
                log('not saved (%s)' % exc, xbmc.LOGWARNING)
                with self.lock:
                    self.dirty, self.due = True, now + SAVE_EVERY
                return
            with self.lock:  # what came meanwhile stays
                for key, entry in self.items.items():
                    if key not in mine or entry is not mine[key]:
                        merged[key] = entry
                self.items = merged


cache = HelperCache()
