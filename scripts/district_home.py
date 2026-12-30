"""Loops of Home (home_main) and of the ratings in the Video OSD (player_main), tasks of district_service.py.

Home: turns the spotlight every district.herorotate seconds, and writes awards, ratings and the trailer of the item
the hero shows to Window(Home).Property(district.heroaw.* / district.rt.* / district.tr.*).

Ratings are cached in memory and in addon_data/skin.district. A missing one is taken from TMDb Helper's service, which
looks the focused item up anyway; a plugin call would cost a Python start per title. Only the spotlight makes one
(hidden list 9102) when the service has not answered within FETCH_TIMEOUT seconds.
"""
import os
import sys
import time
from collections import namedtuple
from contextlib import closing
from urllib.parse import quote

import xbmc
import xbmcgui
import xbmcvfs

# Kodi does not always add this folder to sys.path
SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import (HOME, TMDBH, Labels, flag, info_labels, logger, put, read_items, rpc,  # noqa: E402
                             window_labels, write_items)

HERO = 9101
TOKEN = 'district.home.token'
PLAYER_TOKEN = 'district.player.token'
# the file whose ratings are done: the OSD does not ask again (DSOSD_PlayerDone)
PLAYER_DONE = 'district.player.done'
TICK = 0.2            # while something moves
IDLE_AFTER = 3.0      # nothing changed this long: look only every IDLE_TICK seconds
IDLE_TICK = 0.5       # a new title is noticed within this time
SLOW_EVERY = 5.0      # the settings are read this often
SAVE_EVERY = 60.0     # new ratings are saved this often while the user moves, at once when Home rests or closes
SETTLE = 0.6          # an item must stand this long before anything is fetched for it
TOKEN_EVERY = 1.0     # whether a newer run has taken over
AWAY_MAX = 3.0        # Home gone this long: the loop is over
# rest: no key for 15 seconds and nothing loads ($VAR[DSPy_HomeRest]). Then one label per tick, and TMDb Helper's
# service pauses (TMDbHelper.ServicePause)
REST_LEAD = 1.0       # the rest ends this long before the spotlight turns, so TMDb Helper sees the new item
PAUSE = 'TMDbHelper.ServicePause'
FETCH_TIMEOUT = 8.0   # give up on a plugin call after this many seconds (not cached)
# the second page loads after the spotlight: ROWS_AFTER seconds later, at once with the focus on a card, at the latest
# after ROWS_MAX seconds
ROWS = 'district.home.rows'
ROWS_AFTER = 0.0
ROWS_MAX = 4.0
ROWS_NOW = 'Control.HasFocus(9140)'
HERO_LOADED = 'Integer.IsGreater(Container(9101).NumItems,0) + !Container(9101).IsUpdating'
# a row that stays empty hides with the focus on it: rescue() moves on to the next one (Home_RowsLost,
# scripts/district_rowsgen.py). C = the fixed row
ROW_FIRST, ROWS_OWN = 9741, 10
ROW_LABELS = ('System.CurrentControlId', '$VAR[DSPy_HomeRowC]') \
    + tuple('$VAR[DSPy_HomeRow%d]' % n for n in range(1, ROWS_OWN + 1))

# --- cache ---
CACHE_DIR = 'special://profile/addon_data/skin.district/'
CACHE_FILE = CACHE_DIR + 'tmdbcache.json'
CACHE_VERSION = 1
TTL_RATINGS = 3 * 24 * 3600   # online ratings change slowly
TTL_TRAILER = 30 * 24 * 3600
TTL_EMPTY = 3600              # nothing found: try again after an hour
CACHE_MAX = 1500              # entries on disk, the oldest are dropped
RATINGS = ('imdb_rating', 'tmdb_rating', 'metacritic_rating', 'rottentomatoes_rating',
           'rottentomatoes_usermeter', 'rottentomatoes_image', 'trakt_rating', 'letterboxd_rating',
           'metacriticuser_rating', 'rogerebert_rating', 'myanimelist_rating', 'top250')
RT = 'district.rt.'
TR = 'district.tr.'
PLUGIN = 'plugin://plugin.video.themoviedb.helper/'

# --- conditions ---
# ServicePause also stops Cycle fanart: no pause while that is on
FANART_CYCLE = TMDBH + ' + !String.IsEmpty(Skin.String(district.fanart.cycle))'
RATINGS_ON = TMDBH + ' + !Skin.HasSetting(district.info.hide.ratings) + !Skin.HasSetting(district.home.hideratings)'
OSD_RATINGS_ON = TMDBH + ' + !Skin.HasSetting(district.info.hide.ratings) + !Skin.HasSetting(district.osd.hideratings)'
TRAILER_ON = TMDBH + ' + Skin.HasSetting(district.trailer)'
# DSPy_HomeReady: the spotlight may turn, DSPy_HomeFront: Home is in front (its lists can be read only then),
# DSPy_HomeCard: a card is focused whose item the hero shows
TRAILER_LOST = 'Control.HasFocus(9112) + String.IsEmpty(Container(%d).ListItem(1).Trailer)' % HERO
TRAILER_FOUND = 'Container(9157).ListItemAbsolute(0).FileNameAndPath'
ONLINE = 'System.InternetState'
OSD_VISIBLE = 'Window.IsVisible(videoosd) | Window.IsVisible(fullscreeninfo)'

# --- awards ---
AWARDS_DB = 'special://home/addons/plugin.video.themoviedb.helper/resources/databases/awards.db'
AW = 'district.heroaw.'
AWARDS = {
    'Academy Awards': 'academy',
    'Golden Globe Awards': 'goldenglobe',
    'BAFTA Awards': 'bafta',
    'Primetime Emmy Awards': 'emmy',
}
AWARD_KEYS = ['%s_awards_%s' % (key, kind) for key in AWARDS.values() for kind in ('won', 'nominated')]
AWARD_QUERY = '''SELECT category.award, nomination.is_winner, COUNT(*)
           FROM nomination JOIN category ON category.tvdb_id=nomination.category_id
           WHERE nomination.tmdb_type=? AND nomination.tvdb_id IN (
               SELECT tvdb_id FROM item WHERE tmdb_type=? AND tmdb_id=?)
           GROUP BY category.award, nomination.is_winner'''


log = logger('district_home')


class Cache:
    """{key: {'r': {ratings} | None, 'rt': saved, 'tr': url | '', 'trt': saved}}"""

    def __init__(self):
        self.path = xbmcvfs.translatePath(CACHE_FILE)
        self.data = {}
        self.dirty = False
        self.load()

    def load(self):
        self.data = read_items(self.path, CACHE_VERSION)

    def save(self):
        if not self.dirty:
            return
        # the library loop has a cache of its own: merge, newer entries win
        disk = read_items(self.path, CACHE_VERSION)
        for key, entry in self.data.items():
            old = disk.get(key)
            if not isinstance(old, dict):
                disk[key] = entry
                continue
            for stamp, value in (('rt', 'r'), ('trt', 'tr')):
                if entry.get(stamp, 0) > old.get(stamp, 0):
                    old[stamp] = entry[stamp]
                    old[value] = entry.get(value)
        self.data = disk
        if len(self.data) > CACHE_MAX:
            newest = sorted(self.data.items(), key=lambda kv: -max(kv[1].get('rt', 0), kv[1].get('trt', 0)))
            self.data = dict(newest[:CACHE_MAX])
        try:
            write_items(self.path, CACHE_VERSION, self.data)
            self.dirty = False
        except OSError as exc:
            log('cache not saved (%s)' % exc, xbmc.LOGWARNING)

    def _fresh(self, entry, stamp, value, ttl):
        if not entry or stamp not in entry:
            return False
        age = time.time() - entry[stamp]
        return age < (ttl if entry.get(value) else TTL_EMPTY)

    def ratings(self, key):
        """dict of ratings ({} = nothing found), None when not cached."""
        entry = self.data.get(key)
        if self._fresh(entry, 'rt', 'r', TTL_RATINGS):
            return entry.get('r') or {}
        return None

    def set_ratings(self, key, ratings):
        self.data.setdefault(key, {}).update({'r': ratings or {}, 'rt': time.time()})
        self.dirty = True

    def trailer(self, key):
        """url ('' = none found), None when not cached."""
        entry = self.data.get(key)
        if self._fresh(entry, 'trt', 'tr', TTL_TRAILER):
            return entry.get('tr') or ''
        return None

    def set_trailer(self, key, url):
        self.data.setdefault(key, {}).update({'tr': url or '', 'trt': time.time()})
        self.dirty = True


def write_ratings(home, ratings, tmdb_id, src, item=''):
    """item: what the skin compares a focused card with (see listitem_item)."""
    for name in RATINGS:
        put(home, RT + name, (ratings or {}).get(name))
    if ratings is None:
        home.clearProperty(RT + 'tmdb_id')
        home.clearProperty(RT + 'src')
        home.clearProperty(RT + 'item')
    else:
        home.setProperty(RT + 'item', item or '')
        home.setProperty(RT + 'tmdb_id', tmdb_id or '-')
        home.setProperty(RT + 'src', src)


# TMDb Helper's service: what it has looked up, and whether it is done
SVC = 'TMDbHelper.ListItem.'
SVC_DONE = ('String.IsEmpty(Window(Home).Property(TMDbHelper.IsUpdating))'
            ' + String.IsEmpty(Window(Home).Property(TMDbHelper.IsUpdatingRatings))')
SVC_IDENT = window_labels(*(SVC + name for name in ('monitor.tmdb_id', 'monitor.tmdb_type', 'monitor.season',
                                                    'monitor.episode', 'title', 'tvshowtitle')))
SVC_RATINGS = window_labels(*(SVC + name for name in RATINGS))
SVC_ITEM = Labels('DSPy_TickService', SVC_IDENT)


def service_key(tmdb_id, tmdb_type, season, episode):
    """The cache key (see listitem_item, hero_key) of the item the service shows."""
    if not tmdb_id or not tmdb_type:
        return None
    tmdb_type = 'movie' if tmdb_type == 'movie' else 'tv'
    key = '%s:%s' % (tmdb_type, tmdb_id)
    if tmdb_type == 'tv' and season:
        key += ':s%s' % season + ('e%s' % episode if episode else '')
    return key


def service_matches(key):
    """True when the service's item is the one behind key."""
    tmdb_id, tmdb_type, season, episode, title, show = SVC_ITEM.read()
    if not key.startswith('q:'):
        return service_key(tmdb_id, tmdb_type, season, episode) == key
    rest = key[2:].split(':', 1)[1]
    name, last = rest.rsplit(':', 1)
    if last.startswith('s') and last[1:2].isdigit():  # season or episode of a show without a TMDb id
        part = 's%s' % season + ('e%s' % episode if episode else '')
        return part == last and show.lower() == name
    return title.lower() == name


class ServiceRatings:
    """The service's ratings of the item behind key once it has finished it, else None. Two looks in a row, as its
    ratings come a moment later."""

    def __init__(self, home):
        self.home = home
        self.key = None
        self.seen = 0

    def poll(self, key):
        if key != self.key:
            self.key, self.seen = key, 0
        if service_matches(key) and xbmc.getCondVisibility(SVC_DONE):
            self.seen += 1
        else:
            self.seen = 0
        if self.seen < 2:
            return None
        return {name: value for name, value in zip(RATINGS, info_labels(*SVC_RATINGS)) if value}


def read_list(list_id):
    """The first item of a hidden data list as a dict of ratings."""
    values = info_labels(*('Container(%d).ListItem(0).Property(%s)' % (list_id, name) for name in RATINGS))
    return {name: value for name, value in zip(RATINGS, values) if value}


class Fetch:
    """One plugin call through a hidden list: path in a property, result read back."""

    def __init__(self, home, prop, list_id):
        self.home = home
        self.prop = prop
        self.list_id = list_id
        self.key = None
        self.began = 0.0

    @property
    def busy(self):
        return self.key is not None

    def start(self, key, path):
        self.key = key
        self.began = time.time()
        self.home.setProperty(self.prop, path)

    def stop(self):
        self.key = None
        self.home.clearProperty(self.prop)

    def pause(self, secs):
        """Another window is in front: the timeout waits too."""
        if self.key is not None:
            self.began += secs

    def poll(self):
        """None while loading, else 'done' / 'empty' / 'timeout'."""
        if self.key is None:
            return None
        waited = time.time() - self.began
        if waited < 0.3 or xbmc.getCondVisibility('Container(%d).IsUpdating' % self.list_id):
            return 'timeout' if waited > FETCH_TIMEOUT else None
        if xbmc.getCondVisibility('Integer.IsGreater(Container(%d).NumItems,0)' % self.list_id):
            return 'done'
        # the list may not have started yet
        return 'empty' if waited > 2.5 else None


def details_path(tmdb_type, tmdb_id):
    return '%s?info=details&tmdb_type=%s&tmdb_id=%s&ratings=true' % (PLUGIN, tmdb_type, tmdb_id)


def videos_path(tmdb_type, tmdb_id):
    return '%s?info=videos&nextpage=false&tmdb_type=%s&tmdb_id=%s' % (PLUGIN, tmdb_type, tmdb_id)


# --- awards ---
def awards_db():
    path = xbmcvfs.translatePath(AWARDS_DB)
    return path if os.path.exists(path) else None


def get_awards(path, tmdb_type, tmdb_id):
    counts = {}
    if not path or not tmdb_type or not tmdb_id:
        return counts
    import sqlite3  # here, as loading them takes long
    from pathlib import Path
    try:
        uri = Path(path).as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as connection:
            rows = connection.execute(AWARD_QUERY, (tmdb_type, tmdb_type, int(tmdb_id))).fetchall()
    except (sqlite3.Error, ValueError) as exc:
        log('awards: %s' % exc, xbmc.LOGWARNING)
        return counts
    for award, is_winner, count in rows:
        key = AWARDS.get(award)
        if key:
            counts['%s_awards_%s' % (key, 'won' if is_winner else 'nominated')] = count
    return counts


def write_awards(home, tmdb_id, counts):
    for key in AWARD_KEYS:
        put(home, AW + key, str(counts.get(key) or ''))
    put(home, AW + 'tmdb_id', tmdb_id)


# --- Home ---
def rescue(control, fixed, *rows):
    """Where the focus goes from a row that is gone: the next row below, else above, else the fixed row or the spotlight.
    The menu bar when the focus has left the rows."""
    at = int(control) - ROW_FIRST if control.isdigit() else -1
    if not 0 <= at < len(rows):
        return 9000
    for n in list(range(at + 1, len(rows))) + list(range(at - 1, -1, -1)):
        if rows[n]:
            return ROW_FIRST + n
    return 9140 if fixed else 9110


def rotate_interval():
    value = xbmc.getInfoLabel('Skin.String(district.herorotate)').strip()
    if not value:
        return 10
    try:
        return max(0, int(value))
    except ValueError:
        return 10


# a focused card (9140, the own rows). Seasons and episodes are asked for by their show
CARD_ITEMS = {}  # cache key -> (plugin path or None, what the skin compares the card with)
LISTITEM = ('ListItem.FileNameAndPath', 'ListItem.Label', 'ListItem.DBType', 'ListItem.UniqueID(tmdb)',
            'ListItem.Title', 'ListItem.Year', 'ListItem.Property(tvshow.tmdb_id)', 'ListItem.TVShowTitle',
            'ListItem.Season', 'ListItem.Episode', 'ListItem.DBID')
FOCUSED = Labels('DSPy_TickFocused', LISTITEM)
SET_FILMS = {}  # collection's library id -> (when read, TMDb id, title, year) of its first film
SET_FILMS_TTL = 600
# what one tick of the Home loop reads
HERO_IDENT = ('UniqueID(tmdb)', 'DBType', 'Property(tvshow.tmdb_id)', 'TVShowTitle', 'Season', 'Episode')
TICK_LABELS = (('Container(%d).CurrentItem' % HERO,)
               + tuple('Container(%d).ListItem(0).%s' % (HERO, name) for name in HERO_IDENT)
               + ('ListItem.FileNameAndPath', 'ListItem.Label',
                  'ListItem.UniqueID(tmdb)', 'Container(%d).ListItem.Trailer' % HERO)
               + window_labels(RT + 'src', SVC + 'tmdb_id')
               + ('$VAR[DSPy_HomeFront]', '$VAR[DSPy_HomeReady]', '$VAR[DSPy_HomeCard]', '$VAR[DSPy_HomeRowsLost]'))
TICK_READ = Labels('DSPy_TickHome', TICK_LABELS)
Look = namedtuple('Look', 'pos tmdb_id hero_type show_id show season episode path label uid hero_trailer ratings_src '
                          'service_id front ready card rows_lost')


def first_film(dbid):
    """(TMDb id, title, year) of a collection's oldest film, empty when unknown."""
    if not dbid.isdigit() or int(dbid) < 1:
        return '', '', ''
    known = SET_FILMS.get(dbid)
    if known is None or time.time() - known[0] > SET_FILMS_TTL:
        details = rpc('VideoLibrary.GetMovieSetDetails', {
            'setid': int(dbid), 'movies': {'properties': ['uniqueid', 'title', 'year'], 'limits': {'end': 1},
                                           'sort': {'method': 'year', 'order': 'ascending'}}}).get('setdetails') or {}
        films = details.get('movies')
        film = films[0] if films else {}
        known = SET_FILMS[dbid] = (time.time(), str((film.get('uniqueid') or {}).get('tmdb') or ''),
                                   film.get('title') or '', str(film.get('year') or ''))
    return known[1:]


def listitem_item():
    """(key, type, id) of the focused item, a collection by its first film. The plugin path and the item's identity
    (path, else label) go to CARD_ITEMS[key]. Also used by district_studio.py."""
    file_path, label, dbtype, uid, title, year, show_id, show, season, episode, dbid = FOCUSED.read()
    ident = file_path or label
    if dbtype == 'set':
        dbtype, (uid, title, year) = 'movie', first_film(dbid)
    path = None
    tmdb_type, tmdb_id = None, None
    if dbtype in ('movie', 'tvshow'):
        tmdb_type = 'movie' if dbtype == 'movie' else 'tv'
        tmdb_id = uid
        if tmdb_id:
            key = '%s:%s' % (tmdb_type, tmdb_id)
            path = details_path(tmdb_type, tmdb_id)
        elif title:  # no TMDb id: TMDb Helper looks it up by title and year
            key = 'q:%s:%s:%s' % (tmdb_type, title.lower(), year)
            path = '%s?info=details&tmdb_type=%s&query=%s&year=%s&ratings=true' % (
                PLUGIN, tmdb_type, quote(title, safe=''), year)
    elif dbtype in ('season', 'episode'):
        tmdb_type, tmdb_id = dbtype, show_id
        part = 's%s' % season + ('e%s' % episode if dbtype == 'episode' else '')
        extra = '&season=%s' % season + ('&episode=%s' % episode if dbtype == 'episode' else '')
        if season and (dbtype == 'season' or episode):
            if tmdb_id:
                key = 'tv:%s:%s' % (tmdb_id, part)
                path = '%s?info=details&tmdb_type=tv&tmdb_id=%s%s&ratings=true' % (PLUGIN, tmdb_id, extra)
            elif show:
                key = 'q:tv:%s:%s' % (show.lower(), part)
                path = '%s?info=details&tmdb_type=tv&query=%s%s&ratings=true' % (PLUGIN, quote(show, safe=''), extra)
        elif dbtype == 'season' and show:  # "all seasons": the show's
            key = 'q:tv:%s:' % show.lower()
            path = '%s?info=details&tmdb_type=tv&query=%s&ratings=true' % (PLUGIN, quote(show, safe=''))
    if not path:  # nothing to ask TMDb for
        tmdb_type, tmdb_id = None, None
        key = 'none:%s' % ident
    if len(CARD_ITEMS) > 500:
        CARD_ITEMS.clear()
    CARD_ITEMS[key] = (path, ident)
    return key, tmdb_type, tmdb_id


def hero_key(tmdb_id, dbtype, show_id='', show='', season='', episode=''):
    """(key, type, id) of a spotlight item from HERO_IDENT, or Nones. An episode's id is its own, as the skin compares
    it."""
    if dbtype == 'episode' and season and episode and (show_id or show):
        whose = 'tv:%s' % show_id if show_id else 'q:tv:%s' % show.lower()
        return '%s:s%se%s' % (whose, season, episode), dbtype, tmdb_id or None
    tmdb_type = {'movie': 'movie', 'tvshow': 'tv'}.get(dbtype)
    if not tmdb_id or not tmdb_type:
        return None, None, None
    return '%s:%s' % (tmdb_type, tmdb_id), tmdb_type, tmdb_id


def hero_item(offset=0):
    label = 'Container(%d).ListItem(%d).' % (HERO, offset)
    return hero_key(*info_labels(*(label + name for name in HERO_IDENT)))


def hero_path(key, tmdb_type, tmdb_id):
    """The plugin path for the ratings of a spotlight item (hero_key)."""
    if tmdb_type != 'episode':
        return details_path(tmdb_type, tmdb_id)
    whose, part = key.rsplit(':', 1)
    season, episode = part[1:].split('e')
    whose = 'query=' + quote(whose[len('q:tv:'):], safe='') if whose.startswith('q:') else 'tmdb_id=' + whose[len('tv:'):]
    return '%s?info=details&tmdb_type=tv&%s&season=%s&episode=%s&ratings=true' % (PLUGIN, whose, season, episode)


class HomeLoop:
    """Runs while Home is open: turns the spotlight and gets the ratings, awards and trailer of the item the hero shows.

    Each read takes Kodi's GUI lock: a tick reads only the probe while something moves, and the item once the probe has
    stood still for a tick."""

    def __init__(self):
        self.home = xbmcgui.Window(HOME)
        self.token = '%.6f' % time.time()
        self.home.setProperty(TOKEN, self.token)
        self.monitor = xbmc.Monitor()
        self.cache = Cache()
        self.db = awards_db()
        self.fetch = Fetch(self.home, RT + 'path', 9102)  # when the service does not answer
        self.service = ServiceRatings(self.home)
        self.trailer = Fetch(self.home, TR + 'path', 9157)

        # the item the hero shows
        self.item = None       # (key, type, id)
        self.is_card = False
        self.item_ident = ''   # the card's identity: the same film can be on two cards
        self.ident = ''        # what its ratings are written with
        self.since = 0.0
        self.probe = self.read_probe = None
        # the keys whose ratings, trailer and awards are done
        self.done_ratings = self.done_trailer = self.done_awards = None
        self.fetch_tried = None
        # the id of the focused card: as last read, asked of the service since, answered or timed out
        self.uid = self.uid_asked = self.uid_settled = None
        self.uid_since = 0.0

        # the spotlight
        self.pos = None
        self.waited = 0.0
        self.secs = 10
        self.ratings_on = self.trailer_on = True

        # timers count the real time between ticks
        self.now = self.tick_at = self.activity = self.saved_at = time.time()
        self.token_at = self.slow_due = self.away = 0.0
        self.resting = False
        self.rows_at = None if self.home.getProperty(ROWS) else self.now + ROWS_MAX
        write_ratings(self.home, None, None, 'hero')
        self.clear_trailer()

    def run(self):
        while not self.monitor.abortRequested():
            wait = self.tick()
            if wait is None or self.monitor.waitForAbort(wait):
                break
        if self.resting:
            self.home.clearProperty(PAUSE)
        self.cache.save()
        for job in (self.fetch, self.trailer):
            job.stop()
        if self.home.getProperty(TOKEN) == self.token:
            self.home.clearProperty(TOKEN)

    def tick(self):
        """The seconds until the next tick, None when the loop is over."""
        now = self.now = time.time()
        if now - self.token_at >= TOKEN_EVERY:
            self.token_at = now
            if self.home.getProperty(TOKEN) != self.token:
                return None
        dt, self.tick_at = now - self.tick_at, now
        if self.resting and self.keep_resting(dt):
            return IDLE_TICK
        look = Look(*TICK_READ.read())
        front = look.front == '1'
        # Home in front implies that it is active: ask only while something covers it
        if front or xbmc.getCondVisibility('Window.IsActive(home)'):
            self.away = 0.0
        else:
            # Home is not shown: touch nothing, above all not the ratings the library writes meanwhile
            self.away += dt
            return None if self.away > AWAY_MAX else TICK
        if now >= self.slow_due:
            self.slow_due = now + SLOW_EVERY
            self.secs = rotate_interval()
            self.ratings_on = xbmc.getCondVisibility(RATINGS_ON)
            self.trailer_on = xbmc.getCondVisibility(TRAILER_ON)
        self.turn_spotlight(look, dt)
        current = self.read_item(look, front)
        if current is None:
            return TICK
        self.take_item(current, look.ratings_src == 'lib')
        if not front:
            for job in (self.fetch, self.trailer):
                job.pause(dt)
        self.load_rows(front, look.rows_lost == '1')
        self.update_awards()
        settled = self.item[0] and now - self.since >= SETTLE
        if front:
            self.ask_service()
            self.read_fetch()
            self.update_trailer(settled, look.hero_trailer)
            self.watch_card(look)
        if self.cache.dirty and now - self.saved_at > SAVE_EVERY:
            self.save()
        if self.busy(front, settled):
            self.activity = now
        elif now - self.activity >= IDLE_AFTER and flag('DSPy_HomeRest'):
            self.resting = True
            if not xbmc.getCondVisibility(FANART_CYCLE):
                self.home.setProperty(PAUSE, 'True')
            if self.cache.dirty:
                self.save()
        return TICK if now - self.activity < IDLE_AFTER else IDLE_TICK

    def keep_resting(self, dt):
        """One condition per tick until a key is pressed or the spotlight is about to turn."""
        due = self.secs > 0 and self.secs - (self.waited + dt) < REST_LEAD
        if not due and flag('DSPy_HomeRest'):
            if self.secs > 0:
                self.waited += dt
            return True
        self.resting = False
        self.home.clearProperty(PAUSE)
        self.activity = self.now
        return False

    def busy(self, front, settled):
        """Something moves or waits: short ticks."""
        key = self.item[0]
        return (self.fetch.busy or self.trailer.busy
                or (key and self.ratings_on and self.done_ratings != key and front)
                or (key and not settled) or self.rows_at is not None
                or (self.secs > 0 and self.secs - self.waited < IDLE_TICK))

    def save(self):
        self.cache.save()
        self.saved_at = self.now

    def turn_spotlight(self, look, dt):
        moved = look.pos != self.pos
        if moved:
            self.activity = self.now
        if self.secs <= 0 or moved or look.ready != '1':
            self.pos = look.pos
            self.waited = 0.0
        elif self.waited >= self.secs:
            # the Trailer button is about to go: its focus moves to Play first
            if xbmc.getCondVisibility(TRAILER_LOST):
                xbmc.executebuiltin('SetFocus(9110)')
            xbmc.executebuiltin('Control.Move(%d,1)' % HERO)
            self.waited = 0.0
        else:
            self.waited += dt

    def read_item(self, look, front):
        """(key, type, id) of the item the hero shows, None while it changes or before the first one. Only while Home is
        in front: with a dialog over it Kodi reads these labels from the dialog."""
        if not front:
            return self.item
        card_on = look.card == '1'
        if card_on:
            probe = ('card', look.path or look.label)
        elif not look.hero_type and self.item is not None:
            # nothing at all, not even a DBType: the labels came from a dialog over Home, so the item stays
            return self.item
        else:
            probe = ('hero', hero_key(*look[1:1 + len(HERO_IDENT)]))
        if probe != self.probe:
            self.probe = probe
            self.activity = self.now
            return None
        if self.probe == self.read_probe and self.item is not None:
            return self.item
        self.read_probe = self.probe
        card = listitem_item() if card_on else None
        current = card or (hero_item() if card_on else self.probe[1])
        if not current[0] and self.item is not None and not flag('DSPy_HomeFront'):
            # a dialog opened between the probe and this read: keep the item and read it again later
            self.read_probe = None
            return self.item
        self.is_card = card is not None
        return current

    def card(self, key):
        """(plugin path, identity) of the focused card, (None, '') for the spotlight."""
        return CARD_ITEMS.get(key, (None, '')) if self.is_card else (None, '')

    def take_item(self, current, lib_wrote):
        """A new item: what is cached of it shows at once. Else the previous ratings stay until its own are there.
        lib_wrote: the library wrote its ratings meanwhile, so these are written again."""
        item_ident = self.item_ident if current is self.item else self.card(current[0])[1]
        if lib_wrote:
            write_ratings(self.home, None, None, 'hero')  # once: an uncached title then waits as usual
        elif current == self.item and item_ident == self.item_ident:
            return
        self.item, self.item_ident = current, item_ident
        self.since = self.activity = self.now
        self.done_ratings = self.done_trailer = self.done_awards = None
        key, _tmdb_type, tmdb_id = self.item
        card_path, self.ident = self.card(key)
        cached = self.cache.ratings(key) if key else None
        if self.is_card and not card_path:
            self.show_ratings({}, None)  # nothing to ask TMDb: the Kodi rating
        elif cached is not None:
            self.show_ratings(cached, tmdb_id)
        elif not key:
            write_ratings(self.home, None, None, 'hero')
        if self.is_card:
            return
        url = self.cache.trailer(key) if key else None
        if url is not None:
            self.show_trailer(url)
        else:
            self.clear_trailer()

    def show_ratings(self, ratings, tmdb_id):
        write_ratings(self.home, ratings, tmdb_id, 'hero', self.ident)
        self.done_ratings = self.item[0]

    def show_trailer(self, url):
        self.home.setProperty(TR + 'url', url)
        self.home.setProperty(TR + 'tmdb_id', self.item[2])
        self.done_trailer = self.item[0]

    def clear_trailer(self):
        self.home.clearProperty(TR + 'url')
        self.home.clearProperty(TR + 'tmdb_id')

    def load_rows(self, front, lost):
        """The second page once it may load; then the focus leaves a row that is gone."""
        if self.rows_at is None:
            if lost:
                xbmc.executebuiltin('SetFocus(%d)' % rescue(*info_labels(*ROW_LABELS)))
            return
        if front:
            if xbmc.getCondVisibility(ROWS_NOW):
                self.rows_at = self.now
            elif self.rows_at - self.now > ROWS_AFTER and xbmc.getCondVisibility(HERO_LOADED):
                self.rows_at = self.now + ROWS_AFTER
        if self.now >= self.rows_at:
            self.home.setProperty(ROWS, '1')
            self.rows_at = None

    def update_awards(self):
        """Together with the ratings, so both change at the same time."""
        key, tmdb_type, tmdb_id = self.item
        if not key or self.done_awards == key or (self.ratings_on and self.done_ratings != key):
            return
        self.done_awards = key
        if self.ratings_on and tmdb_type in ('movie', 'tv') and tmdb_id:
            write_awards(self.home, tmdb_id, get_awards(self.db, tmdb_type, tmdb_id))
        elif self.ratings_on:
            write_awards(self.home, None, {})

    def ask_service(self):
        """The ratings from TMDb Helper's service; the spotlight makes a plugin call when that has not answered in
        time."""
        key, tmdb_type, tmdb_id = self.item
        if not key or self.done_ratings == key or not self.ratings_on or self.fetch.busy:
            return
        got = self.service.poll(key)
        if got is not None:
            if got:  # an empty answer may only mean that the service was not done: do not cache it
                self.cache.set_ratings(key, got)
            self.show_ratings(got, tmdb_id)
        elif self.now - self.since >= FETCH_TIMEOUT and self.fetch_tried != key:
            self.fetch_tried = key
            if self.is_card:
                self.show_ratings({}, tmdb_id)
            else:
                self.fetch.start(key, hero_path(key, tmdb_type, tmdb_id))

    def answer(self, job):
        """How the plugin call ended, None while it runs or when it was for an item that is gone. An error is shown as
        "nothing" but not cached."""
        state = job.poll()
        if not state and job.key != self.item[0] and self.now - job.began > 1.0:
            job.stop()
        return state

    def read_fetch(self):
        if not self.fetch.busy:
            return
        state = self.answer(self.fetch)
        if state:
            result = read_list(9102) if state == 'done' else {}
            if certain(state):
                self.cache.set_ratings(self.fetch.key, result)
            if self.fetch.key == self.item[0]:
                self.show_ratings(result, self.item[2])
            self.fetch.stop()

    def update_trailer(self, settled, hero_trailer):
        """Only when the item has no trailer of its own."""
        key, tmdb_type, tmdb_id = self.item
        if (settled and not self.is_card and self.done_trailer != key and not self.trailer.busy and self.trailer_on
                and tmdb_type in ('movie', 'tv') and not hero_trailer):
            self.trailer.start(key, videos_path(tmdb_type, tmdb_id))
        if not self.trailer.busy:
            return
        state = self.answer(self.trailer)
        if state:
            url = xbmc.getInfoLabel(TRAILER_FOUND) if state == 'done' else ''
            if certain(state):
                self.cache.set_trailer(self.trailer.key, url)
            if self.trailer.key == key:
                self.show_trailer(url)
            self.trailer.stop()

    def watch_card(self, look):
        """The focused card shows the Kodi rating when the service does not answer for it."""
        if not self.ratings_on:
            return
        uid = look.uid
        if uid != self.uid:
            self.uid, self.activity = uid, self.now
        if not uid or uid == self.uid_settled:
            self.uid_asked = None
        elif look.service_id == uid:
            self.uid_asked, self.uid_settled = None, uid
        elif uid != self.uid_asked:
            self.uid_asked, self.uid_since = uid, self.now
        elif self.now - self.uid_since >= FETCH_TIMEOUT:
            if self.home.getProperty('district.tmdb.timeout') != uid:
                self.home.setProperty('district.tmdb.timeout', uid)
            self.uid_asked, self.uid_settled = None, uid


def certain(state):
    """Whether the end of a plugin call (Fetch.poll) says what there is; an empty list may also be an error."""
    return state == 'done' or (state == 'empty' and xbmc.getCondVisibility(ONLINE))


def home_main():
    HomeLoop().run()


# --- Video OSD ---
def player_item():
    """(cache key, plugin path, tmdb id) of the playing video, or Nones."""
    tmdb_id, title, year, show = info_labels('VideoPlayer.UniqueID(tmdb)', 'VideoPlayer.Title',
                                             'VideoPlayer.Year', 'VideoPlayer.TvShowTitle')
    if xbmc.getCondVisibility('VideoPlayer.Content(movies)'):
        if tmdb_id:
            return 'movie:%s' % tmdb_id, details_path('movie', tmdb_id), tmdb_id
        if title:
            path = '%s?info=details&tmdb_type=movie&query=%s&year=%s&ratings=true' % (
                PLUGIN, quote(title, safe=''), year)
            return 'q:movie:%s:%s' % (title.lower(), year), path, ''
    elif xbmc.getCondVisibility('VideoPlayer.Content(episodes)'):
        if show:
            path = '%s?info=details&tmdb_type=tv&query=%s&ratings=true' % (PLUGIN, quote(show, safe=''))
            return 'q:tv:%s' % show.lower(), path, ''
    return None, None, None


def player_main():
    """While district.player.token is set the skin waits with the Kodi rating."""
    home = xbmcgui.Window(HOME)
    token = '%.6f' % time.time()
    home.setProperty(PLAYER_TOKEN, token)
    try:
        _player(home, token)
    finally:
        if home.getProperty(PLAYER_TOKEN) == token:
            home.clearProperty(PLAYER_TOKEN)


def _player(home, token):
    monitor = xbmc.Monitor()

    # awards (films with a TMDb id)
    tmdb_id = xbmc.getInfoLabel('VideoPlayer.UniqueID(tmdb)')
    if (xbmc.getCondVisibility(OSD_RATINGS_ON + ' + VideoPlayer.Content(movies)') and tmdb_id
            and home.getProperty(AW + 'tmdb_id') != tmdb_id):
        write_awards(home, tmdb_id, get_awards(awards_db(), 'movie', tmdb_id))

    playing = xbmc.getInfoLabel('Player.FilenameAndPath')
    home.clearProperty(PLAYER_DONE)
    key, path, tmdb_id = None, None, None
    if xbmc.getCondVisibility(OSD_RATINGS_ON) and not xbmc.getCondVisibility('VideoPlayer.HasEpg'):
        key, path, tmdb_id = player_item()
    cache = Cache() if key else None
    cached = cache.ratings(key) if key else None
    # an empty cache entry is not trusted here: the OSD asks once per file. Without a key: written as "nothing", so
    # district.rt.src stays "player"
    write_ratings(home, (cached or None) if key else {}, tmdb_id, 'player')
    if cached or not key:
        home.clearProperty(RT + 'osdpath')
        home.setProperty(PLAYER_DONE, playing)
        return

    fetch = Fetch(home, RT + 'osdpath', 9102)
    fetch.start(key, path)
    while not monitor.abortRequested():
        if home.getProperty(PLAYER_TOKEN) != token:
            break
        state = fetch.poll()
        if state == 'done':
            result = read_list(9102)
            cache.set_ratings(key, result)
            cache.save()
            write_ratings(home, result, tmdb_id, 'player')
            home.setProperty(PLAYER_DONE, playing)
            fetch.stop()
            break
        if state in ('empty', 'timeout'):
            # nothing readable: no ratings, an error, or a list a script cannot read. The skin reads list 9102 itself,
            # so keep the path and cache nothing. The token stays until FETCH_TIMEOUT, then the Kodi rating shows
            write_ratings(home, None, None, 'player')
            while (time.time() - fetch.began < FETCH_TIMEOUT and home.getProperty(PLAYER_TOKEN) == token
                   and xbmc.getCondVisibility(ONLINE) and not monitor.waitForAbort(TICK)):
                pass
            fetch.key = None
            break
        if not xbmc.getCondVisibility(OSD_VISIBLE):
            break  # closed too early: the next opening tries again
        if monitor.waitForAbort(TICK):
            break
    if fetch.busy:
        fetch.stop()
