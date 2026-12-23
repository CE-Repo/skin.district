"""Cast and writers of the focused library item, for the lines that fill the video library's card under a short plot
(VidView_FillLine). Kodi's lists carry no cast, and a show has no writers of its own.

    Facts.check()   called by eclipse_studio.videos when the focus rests: sets Window(Home).Property(eclipse.facts.cast /
                    .writer) and, last, .type and .id (the item they belong to; the skin compares both)
"""
import re
from collections import Counter

import xbmc

import eclipse_next

LABELS = ('ListItem.DBType', 'ListItem.DBID', 'ListItem.FolderPath', 'ListItem.Season')
SINGLE = {'movie': ('VideoLibrary.GetMovieDetails', 'movieid', 'moviedetails'),
          'episode': ('VideoLibrary.GetEpisodeDetails', 'episodeid', 'episodedetails')}
NAMES = 4        # names in the cast line (one line, cut at the card's edge)
WRITERS = 3      # a show's or season's most frequent writers
KEEP = 300


def names(cast):
    return ', '.join([person['name'] for person in cast if person.get('name')][:NAMES])


def read(dbtype, dbid, folder, season):
    """(cast, writers) of a library item, both '' for anything else."""
    if not dbid.isdigit() or int(dbid) < 1:
        return '', ''
    if dbtype in SINGLE:
        method, key, answer = SINGLE[dbtype]
        item = eclipse_next.rpc(method, {key: int(dbid), 'properties': ['cast', 'writer', 'director']}).get(answer) or {}
        writers = list(dict.fromkeys(item.get('writer') or []))
        if set(writers) == set(item.get('director') or []):
            writers = []  # the line above already names them
        return names(item.get('cast') or []), ' / '.join(writers)
    params = {'properties': ['writer']}
    if dbtype == 'tvshow':
        show = dbid
    elif dbtype == 'season':
        found = re.search(r'[?&]tvshowid=(\d+)', folder)
        show = found.group(1) if found else ''
        if season.isdigit():
            params['season'] = int(season)
    else:
        return '', ''
    if not show.isdigit():
        return '', ''
    params['tvshowid'] = int(show)
    item = eclipse_next.rpc('VideoLibrary.GetTVShowDetails',
                            {'tvshowid': int(show), 'properties': ['cast']}).get('tvshowdetails') or {}
    count = Counter(name for episode in eclipse_next.rpc('VideoLibrary.GetEpisodes', params).get('episodes') or []
                    for name in dict.fromkeys(episode.get('writer') or []))
    return names(item.get('cast') or []), ' / '.join(name for name, _ in count.most_common(WRITERS))


class Facts(object):

    def __init__(self, home):
        self.home = home
        self.cache = {}

    def check(self):
        item = tuple(xbmc.getInfoLabel(label) for label in LABELS)
        if item[0] not in ('movie', 'tvshow', 'season', 'episode'):
            return
        if item not in self.cache:
            if len(self.cache) >= KEEP:
                self.cache.clear()
            self.cache[item] = read(*item)
        cast, writer = self.cache[item]
        # no item while the lines change
        self.home.clearProperty('eclipse.facts.id')
        self.home.setProperty('eclipse.facts.cast', cast)
        self.home.setProperty('eclipse.facts.writer', writer)
        self.home.setProperty('eclipse.facts.type', item[0])
        self.home.setProperty('eclipse.facts.id', item[1])
