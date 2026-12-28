"""Director, cast, writers and country of the focused item for the video library's cards. Kodi's lists carry no cast, and a show
has no directors or writers of its own: those of most of its episodes are taken.

    Facts.wait()    the pause between two ticks of district_studio.videos: looks at the focused item every LOOK seconds, so its
                    names do not wait for the tick (0.5 s when nothing moved for a while)
    Facts.check()   a new item has the focus: sets Window(Home).Property(district.facts.*):
                    cast, writer (several names, VidView_HasFill_*), director1, cast1, writer1, country1 (one name each, the
                    flat card, VidView_PartsOn), .tagline ("all seasons": the show's), .none (1: nothing of that is known,
                    no card), .done (1: nobody is asked any more) and .id, .type, .label (the item they belong to; the skin
                    compares them). An add-on's item brings its names itself (NAMED)
                    On a season also Window(Home).Property(district.show.title/.seasons), for the list's header
                    An add-on's list is counted for the header, too (count)
    Facts.tick()    every tick after that: what the library does not know (a show's country) comes from TMDb Helper's
                    service, which answers later. True while it is waited for
    Facts.keep()    those names, once the service has finished the item, go to district_helpercache.py: check() has them at once
                    the next time, also after a restart
"""
import json
import random
import re
import time
from collections import Counter
from urllib.parse import quote

import xbmc

from district_common import TMDBH, flag, info_labels, rpc
from district_helpercache import NAMES as SAVED, cache as helper_cache

LABELS = ('ListItem.DBType', 'ListItem.DBID', 'ListItem.FolderPath', 'ListItem.Season', 'ListItem.Label',
          'ListItem.Country')
LIST = ('Container.FolderPath', 'Container.NumItems', 'Container.TotalUnWatched')
NAMED = ('ListItem.Director', 'ListItem.Writer', 'ListItem.Cast(comma)')
ONE = ('director1', 'cast1', 'writer1', 'country1')
SINGLE = {'movie': ('VideoLibrary.GetMovieDetails', 'movieid', 'moviedetails'),
          'episode': ('VideoLibrary.GetEpisodeDetails', 'episodeid', 'episodedetails')}
NAMES = 4        # names in the cast line (one line, cut at the card's edge)
WRITERS = 3      # a show's or season's most frequent writers
TOP = 3          # cast1 is one of the first so many, another one each time the item gets the focus
KEEP = 300
LOOK = 0.08      # seconds between two looks at the focused item
REST_LOOK = 0.25 # the same while the library rests (no key for 15 s)
SCROLL = 0.25    # focus changes closer than this are scrolling: an item not read yet waits until it rests
WAIT = 6.0       # seconds the service is waited for
LATE = 1.5       # and once it holds the item: for the names it adds a moment later
# $VAR[VidView_SvcOn]: the service holds this item
SERVICE = {'director': 'Window(Home).Property(TMDbHelper.ListItem.director)',
           'writer': 'Window(Home).Property(TMDbHelper.ListItem.writer)',
           'country': 'Window(Home).Property(TMDbHelper.ListItem.country)'}

# what an item is known by in district_helpercache.py: not its library id, a new library gives that to another title
TITLE = ('ListItem.UniqueID(tmdb)', 'ListItem.TVShowTitle', 'ListItem.Title', 'ListItem.Year', 'ListItem.Season',
         'ListItem.Episode')
KEEP_LABELS = LABELS[:5] + TITLE + ('$VAR[VidView_SvcOn]', 'Window(Home).Property(TMDbHelper.IsUpdating)') + tuple(SERVICE.values())


def saved_key(dbtype, tmdb_id, show, title, year, season, episode):
    """The key of an item in district_helpercache.py, '' when it cannot be told from others."""
    if tmdb_id:
        return '%s%s:%s' % (SAVED, dbtype, tmdb_id)
    if not (title or show) or not (year or show):
        return ''
    return SAVED + '|'.join((dbtype, show, title, year, season, episode)).lower()


def shown(found):
    """The names the skin's font can show: Latin, Greek or Cyrillic (TMDb has some in Japanese, Korean ... only)."""
    return [name.strip() for name in found
            if name.strip() and all(ord(char) < 0x590 or 0x1e00 <= ord(char) < 0x2100 for char in name)]


def pick(found):
    return ''.join(shown(found)[:1])


def top(cast):
    """Of the first TOP names those that can be shown; when none can, the first one after them."""
    cast = list(dict.fromkeys(cast))
    return shown(cast[:TOP]) or shown(cast)[:1]


def first(label):
    return pick(label.split(' / '))


def names(cast):
    return ', '.join([person['name'] for person in cast if person.get('name')][:NAMES])


def ranked(lists):
    """The names, those in most of the lists first, equal ones in their order."""
    return [name for name, _ in Counter(name for one in lists for name in dict.fromkeys(one)).most_common()]


def most(lists):
    return pick(ranked(lists))


def read_set(dbid):
    """A collection: whoever is in most of its films, for the cast among each film's first five."""
    details = rpc('VideoLibrary.GetMovieSetDetails', {
        'setid': int(dbid), 'movies': {'properties': ['cast', 'writer', 'director', 'country'],
                                       'sort': {'method': 'year', 'order': 'ascending'}}}).get('setdetails') or {}
    films = details.get('movies') or []
    return {'director1': most(film.get('director') or [] for film in films),
            'writer1': most(film.get('writer') or [] for film in films),
            'top': top(ranked([person['name'] for person in (film.get('cast') or [])[:5]] for film in films)),
            'country1': most(film.get('country') or [] for film in films)}


def show_tagline(show, title):
    """A show's tagline. GetTVShowDetails has none, the list of shows has: the one of that title and id."""
    xsp = {'type': 'tvshows', 'rules': {'and': [{'field': 'title', 'operator': 'is', 'value': [title]}]}}
    files = rpc('Files.GetDirectory', {
        'directory': 'videodb://tvshows/titles/?xsp=' + quote(json.dumps(xsp, separators=(',', ':')), safe=''),
        'media': 'video', 'properties': ['tagline']}).get('files') or []
    return next((item.get('tagline') or '' for item in files if item.get('id') == int(show)), '')


def read(dbtype, dbid, folder, season):
    """{property: text} of a library item, {} for anything else."""
    valid = dbid.isdigit() and int(dbid) > 0
    tagline = title = seasons = ''
    if dbtype == 'set':
        return read_set(dbid) if valid else {}
    if dbtype in SINGLE and valid:
        method, key, answer = SINGLE[dbtype]
        item = rpc(method, {key: int(dbid), 'properties': ['cast', 'writer', 'director']}).get(answer) or {}
        cast = item.get('cast') or []
        directors = item.get('director') or []
        writers = list(dict.fromkeys(item.get('writer') or []))
        # several writers: not when the line above already names them
        several = [] if set(writers) == set(directors) else writers
    else:
        params = {'properties': ['writer', 'director']}
        show = ''
        if dbtype == 'tvshow' and valid:
            show = dbid
        elif dbtype == 'season':  # "all seasons" too, which has no id
            found = re.search(r'[?&]tvshowid=(\d+)', folder) or re.match(r'videodb://tvshows/titles/(\d+)/', folder)
            show = found.group(1) if found else ''
            if season.isdigit():
                params['season'] = int(season)
        if not show:
            return {}
        params['tvshowid'] = int(show)
        item = rpc('VideoLibrary.GetTVShowDetails',
                   {'tvshowid': int(show), 'properties': ['cast', 'season']}).get('tvshowdetails') or {}
        cast = item.get('cast') or []
        if dbtype == 'season':
            title, seasons = item.get('label') or '', str(item.get('season') or '')
        if dbtype == 'season' and '/-1/' in folder and item.get('label'):  # "all seasons" shows the show's
            tagline = show_tagline(show, item['label'])
        episodes = rpc('VideoLibrary.GetEpisodes', params).get('episodes') or []
        directors, writers = [[name for name, _ in Counter(
            name for episode in episodes for name in dict.fromkeys(episode.get(key) or [])).most_common(WRITERS)]
            for key in ('director', 'writer')]
        several = writers
    return {'title': title, 'seasons': seasons, 'tagline': tagline, 'cast': names(cast),
            'writer': ' / '.join(several), 'director1': pick(directors),
            'top': top(person.get('name') or '' for person in cast), 'writer1': pick(writers)}


def show_of(item):
    """The library id of the show an item belongs to, '' for anything else."""
    if item[0] == 'tvshow':
        return item[1]
    found = re.search(r'[?&]tvshowid=(\d+)', item[2]) or re.match(r'videodb://tvshows/titles/(\d+)/', item[2])
    return found.group(1) if found and item[0] in ('season', 'episode') else ''


class Facts:

    def __init__(self, home):
        self.home = home
        self.cache = {}
        self.until = 0.0    # the service is waited for until then
        self.missing = []
        self.key = ''       # the item's in district_helpercache.py, while its names are still to be kept there
        self.asked = []     # these of them
        self.seen = None    # what the service had for them at the last look
        self.item = None    # the item looked at last
        self.moved = 0.0    # when the focus came to it
        self.due = False    # it is not written yet
        self.list = None    # the list looked at last

    def wait(self, monitor, seconds, look=LOOK):
        """monitor.waitForAbort(seconds), writing a newly focused item meanwhile. look: REST_LOOK until the focus moves."""
        end, item = time.time() + seconds, self.item
        while True:
            self.check()
            if self.item != item:
                look = LOOK
            left = end - time.time()
            if left <= 0:
                return monitor.abortRequested()
            if monitor.waitForAbort(min(look, left)):
                return True

    def count(self, folder, items, left):
        """An add-on's list for the header: district.list.count and .left (unwatched), .for and .items (the list they belong
        to). Kodi counts "next page" behind the titles, and TMDb Helper's "Groups" behind the seasons, as unwatched titles."""
        self.list = (folder, items, left)
        # .sub: a list below the add-on's first page, for the header's title
        below = folder.startswith('plugin://') and folder[len('plugin://'):].partition('/')[2]
        self.home.setProperty('district.list.sub', folder if below else '')
        if not folder.startswith('plugin://') or not items.isdigit() or not int(items):
            return
        total, extra = int(items), 0
        types = info_labels(*['Container.ListItemAbsolute(%d).DBType' % index for index in (0, total - 1, total - 2)])
        if types[0] and total > 2:
            for dbtype in types[1:]:
                if dbtype and not (types[0] == 'season' and dbtype != 'season'):
                    break
                extra += 1
        if not extra and total > 2:     # "next page" given as a video: the one folder behind things to play
            first, before, last = (xbmc.getCondVisibility('Container.ListItemAbsolute(%d).IsFolder' % index)
                                   for index in (0, total - 2, total - 1))
            extra = int(last and not first and not before)
        self.home.clearProperty('district.list.for')
        self.home.setProperty('district.list.count', str(total - extra))
        self.home.setProperty('district.list.left', str(max(0, int(left or 0) - extra)))
        self.home.setProperty('district.list.items', items)
        self.home.setProperty('district.list.for', folder)

    def check(self):
        *item, country, folder, items, left = info_labels(*(LABELS + LIST))
        if (folder, items, left) != self.list:
            self.count(folder, items, left)
        item, now = tuple(item), time.time()
        if item != self.item:
            scrolling = now - self.moved < SCROLL
            self.item, self.moved, self.due = item, now, True
            self.until = 0.0
            self.key = ''
            if scrolling and item not in self.cache:
                return
        if not self.due or (item not in self.cache and now - self.moved < LOOK and self.moved != now):
            return
        self.due = False
        if item[0] not in ('movie', 'set', 'tvshow', 'season', 'episode'):
            return
        known = self.cache.get(item)
        library = item[1] or item[2].startswith('videodb://')
        # an add-on's list can come without the cast at first and with it the next time
        if known is None or not (library or known.get('top')):
            if len(self.cache) >= KEEP:
                self.cache.clear()
            if library:
                facts = read(*item[:4])
            else:
                *again, _, director, writer, cast = info_labels(*(LABELS + NAMED))
                if tuple(again) != item:  # the focus went on meanwhile
                    self.due = True
                    return
                facts = {'director1': first(director), 'writer1': first(writer), 'top': top(cast.split(', '))}
            facts['country1'] = facts.get('country1') or first(country)
            self.cache[item] = dict(known or {}, **{key: value for key, value in facts.items() if value})
        facts = self.cache[item]
        self.saved(item, facts)
        if not facts.get('country1') and show_of(item):
            # the show, or another of its seasons, may have told it already
            facts['country1'] = next((other['country1'] for key, other in self.cache.items()
                                      if other.get('country1') and show_of(key) == show_of(item)), '')
        cast = facts.get('top') or ['']
        facts['cast1'] = random.choice([name for name in cast if name != facts.get('cast1')] or cast)
        # no item while the lines change
        self.home.clearProperty('district.facts.type')
        for key in ('cast', 'writer', 'tagline') + ONE:
            self.home.setProperty('district.facts.' + key, facts.get(key, ''))
        self.home.setProperty('district.facts.none', '' if any(facts.get(key) for key in ONE) else '1')
        self.home.setProperty('district.facts.id', item[1])
        self.home.setProperty('district.facts.label', item[4])
        self.home.setProperty('district.facts.type', item[0])
        if facts.get('title'):  # stays while the focus moves over the seasons
            self.home.setProperty('district.show.seasons', facts.get('seasons', ''))
            self.home.setProperty('district.show.title', facts['title'])
        # a country given as a code (US) is shown until the service has its name
        self.missing = self.lacking(item, facts)
        if self.missing:
            self.until = time.time() + (LATE if facts.get('asked') else WAIT)
        self.home.setProperty('district.facts.done', '' if self.until else '1')

    @staticmethod
    def lacking(item, facts):
        """What the service is asked for."""
        return [key for key in SERVICE if item[0] != 'set'
                and (not facts.get(key + '1') or key == 'country' and len(facts[key + '1']) == 2)]

    def saved(self, item, facts):
        """Fills in what the service told about the item before."""
        self.key, self.asked, self.seen = '', self.lacking(item, facts), None
        if not self.asked or not xbmc.getCondVisibility(TMDBH):
            return
        values = info_labels(*(LABELS[:5] + TITLE))
        if tuple(values[:5]) != item:  # the focus went on meanwhile
            return
        self.key = saved_key(item[0], *values[5:])
        names = helper_cache.get(self.key) if self.key else None
        for key in self.asked:
            if names and names.get(key):
                facts[key + '1'] = names[key]

    def keep(self):
        """Keeps the service's names once it has finished the item: it writes them one by one, for a moment the last item's
        still stand there. So only when two looks in a row find the same."""
        if not self.key:
            return
        values = info_labels(*KEEP_LABELS)
        at = 5 + len(TITLE)
        if tuple(values[:5]) != self.item or saved_key(self.item[0], *values[5:at]) != self.key:
            return
        on, updating = values[at:at + 2]
        if on != '1' or updating:
            self.seen = None
            return
        found = {key: first(value) for key, value in zip(SERVICE, values[at + 2:]) if key in self.asked}
        found = {key: name for key, name in found.items() if name}
        if found != self.seen:
            self.seen = found
            return
        facts = self.cache.get(self.item, {})
        for key, name in found.items():
            if facts.get(key + '1') != name:
                facts[key + '1'] = name
                self.home.setProperty('district.facts.%s1' % key, name)
                self.home.clearProperty('district.facts.none')
        if found:
            helper_cache.put(self.key, dict(helper_cache.get(self.key) or {}, **found))
        self.key = ''

    def tick(self):
        self.keep()
        if not self.until:
            return False
        now = time.time()
        if now > self.until:
            self.until = 0.0
        elif flag('VidView_SvcOn'):
            facts = self.cache.get(self.item, {})
            facts['asked'] = '1'
            self.until = min(self.until, now + LATE)
            for key in list(self.missing):
                name = first(xbmc.getInfoLabel(SERVICE[key]))
                if name:
                    self.home.setProperty('district.facts.%s1' % key, name)
                    self.home.clearProperty('district.facts.none')
                    facts[key + '1'] = name
                    self.missing.remove(key)
            if not self.missing:
                self.until = 0.0
        if not self.until:
            self.home.setProperty('district.facts.done', '1')
        return bool(self.until)
