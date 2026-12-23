"""Director, cast, writers and country of the focused item for the video library's cards. Kodi's lists carry no cast, and a show
has no directors or writers of its own: those of most of its episodes are taken.

    Facts.wait()    the pause between two ticks of eclipse_studio.videos: looks at the focused item every LOOK seconds, so its
                    names do not wait for the tick (0.5 s when nothing moved for a while)
    Facts.check()   a new item has the focus: sets Window(Home).Property(eclipse.facts.*):
                    cast, writer (several names, VidView_HasFill_*), director1, cast1, writer1, country1 (one name each, the
                    flat card, VidView_PartsOn), .none (1: nothing of that is known, no card), .done (1: nobody is asked any more) and .id, .type, .label (the item they
                    belong to; the skin compares them). An add-on's item brings its names itself (NAMED)
    Facts.tick()    every tick after that: what the library does not know (a show's country) comes from TMDb Helper's
                    service, which answers later. True while it is waited for
"""
import random
import re
import time
from collections import Counter

import xbmc

import eclipse_next
from eclipse_common import info_labels

LABELS = ('ListItem.DBType', 'ListItem.DBID', 'ListItem.FolderPath', 'ListItem.Season', 'ListItem.Label',
          'ListItem.Country')
NAMED = ('ListItem.Director', 'ListItem.Writer', 'ListItem.Cast(comma)')
ONE = ('director1', 'cast1', 'writer1', 'country1')
SINGLE = {'movie': ('VideoLibrary.GetMovieDetails', 'movieid', 'moviedetails'),
          'episode': ('VideoLibrary.GetEpisodeDetails', 'episodeid', 'episodedetails')}
NAMES = 4        # names in the cast line (one line, cut at the card's edge)
WRITERS = 3      # a show's or season's most frequent writers
TOP = 10         # cast1 is one of the first so many, another one each time the item gets the focus
KEEP = 300
LOOK = 0.08      # seconds between two looks at the focused item
SCROLL = 0.25    # focus changes closer than this are scrolling: an item not read yet waits until it rests
WAIT = 6.0       # seconds the service is waited for
LATE = 1.5       # and once it holds the item: for the names it adds a moment later
# $VAR[VidView_SvcOn]: the service holds this item
SERVICE = {'director': 'Window(Home).Property(TMDbHelper.ListItem.director)',
           'writer': 'Window(Home).Property(TMDbHelper.ListItem.writer)',
           'country': 'Window(Home).Property(TMDbHelper.ListItem.country)'}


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
    films = (eclipse_next.rpc('VideoLibrary.GetMovieSetDetails', {
        'setid': int(dbid), 'movies': {'properties': ['cast', 'writer', 'director', 'country'],
                                       'sort': {'method': 'year', 'order': 'ascending'}}}).get('setdetails') or {}).get('movies') or []
    return {'director1': most(film.get('director') or [] for film in films),
            'writer1': most(film.get('writer') or [] for film in films),
            'top': top(ranked([person['name'] for person in (film.get('cast') or [])[:5]] for film in films)),
            'country1': most(film.get('country') or [] for film in films)}


def read(dbtype, dbid, folder, season):
    """{property: text} of a library item, {} for anything else."""
    valid = dbid.isdigit() and int(dbid) > 0
    if dbtype == 'set':
        return read_set(dbid) if valid else {}
    if dbtype in SINGLE and valid:
        method, key, answer = SINGLE[dbtype]
        item = eclipse_next.rpc(method, {key: int(dbid), 'properties': ['cast', 'writer', 'director']}).get(answer) or {}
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
        item = eclipse_next.rpc('VideoLibrary.GetTVShowDetails',
                                {'tvshowid': int(show), 'properties': ['cast']}).get('tvshowdetails') or {}
        cast = item.get('cast') or []
        episodes = eclipse_next.rpc('VideoLibrary.GetEpisodes', params).get('episodes') or []
        directors, writers = [[name for name, _ in Counter(
            name for episode in episodes for name in dict.fromkeys(episode.get(key) or [])).most_common(WRITERS)]
            for key in ('director', 'writer')]
        several = writers
    return {'cast': names(cast), 'writer': ' / '.join(several), 'director1': pick(directors),
            'top': top(person.get('name') or '' for person in cast), 'writer1': pick(writers)}


class Facts(object):

    def __init__(self, home):
        self.home = home
        self.cache = {}
        self.until = 0.0    # the service is waited for until then
        self.missing = []
        self.item = None    # the item looked at last
        self.moved = 0.0    # when the focus came to it
        self.due = False    # it is not written yet

    def wait(self, monitor, seconds):
        """monitor.waitForAbort(seconds), writing a newly focused item meanwhile."""
        end = time.time() + seconds
        while True:
            self.check()
            left = end - time.time()
            if left <= 0:
                return monitor.abortRequested()
            if monitor.waitForAbort(min(LOOK, left)):
                return True

    def check(self):
        *item, country = info_labels(*LABELS)
        item, now = tuple(item), time.time()
        if item != self.item:
            scrolling = now - self.moved < SCROLL
            self.item, self.moved, self.due = item, now, True
            self.until = 0.0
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
        cast = facts.get('top') or ['']
        facts['cast1'] = random.choice([name for name in cast if name != facts.get('cast1')] or cast)
        # no item while the lines change
        self.home.clearProperty('eclipse.facts.type')
        for key in ('cast', 'writer') + ONE:
            self.home.setProperty('eclipse.facts.' + key, facts.get(key, ''))
        self.home.setProperty('eclipse.facts.none', '' if any(facts.get(key) for key in ONE) else '1')
        self.home.setProperty('eclipse.facts.id', item[1])
        self.home.setProperty('eclipse.facts.label', item[4])
        self.home.setProperty('eclipse.facts.type', item[0])
        # a country given as a code (US) is shown until the service has its name
        self.missing = [key for key in SERVICE if item[0] != 'set'
                        and (not facts.get(key + '1') or key == 'country' and len(facts[key + '1']) == 2)]
        if self.missing:
            self.until = time.time() + (LATE if facts.get('asked') else WAIT)
        self.home.setProperty('eclipse.facts.done', '' if self.until else '1')

    def tick(self):
        if not self.until:
            return False
        now = time.time()
        if now > self.until:
            self.until = 0.0
        elif xbmc.getInfoLabel('$VAR[VidView_SvcOn]') == '1':
            facts = self.cache.get(self.item, {})
            facts['asked'] = '1'
            self.until = min(self.until, now + LATE)
            for key in list(self.missing):
                name = first(xbmc.getInfoLabel(SERVICE[key]))
                if name:
                    self.home.setProperty('eclipse.facts.%s1' % key, name)
                    self.home.clearProperty('eclipse.facts.none')
                    facts[key + '1'] = name
                    self.missing.remove(key)
            if not self.missing:
                self.until = 0.0
        if not self.until:
            self.home.setProperty('eclipse.facts.done', '1')
        return bool(self.until)
