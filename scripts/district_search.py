"""The search window's loop: the query, the searches it starts, the recent searches and the genre tiles.

main() is the task "search" of District's one Python instance (district_service.py), asked for by
Custom_1150_Search.xml (DS_PyRun), so opening the search starts no Python interpreter of its own. Run on its
own it works as before: RunScript(special://skin/scripts/district_search.py).

The query is Window(Home).Property(District.Search.Text). It is written here only, from two sources:

    the letter keys on the page   each press adds one character to the property District.Search.Keys (KEYS below),
                                  which is only ever added to while the window is open: no press gets lost between
                                  two ticks. Small letters, digits and signs stand for themselves, capitals are
                                  commands
    the edit field 9001           a real keyboard while it has the focus, or Kodi's keyboard dialog. It takes over
                                  the query when it gets the focus (JSON-RPC Input.SendText, which writes into the
                                  focused edit field; xbmcgui's getControl() is not safe in Kodi 22, see RowStarts)

The lists follow while one types (properties of Window(Home)):

    District.Search.Encoded       the library, SETTLE seconds after the last change. Escaped as $ESCINFO does
                                  (backslash and double quote get a backslash, the text sits inside the JSON of the
                                  library's xsp rules) and encoded with quote_plus
    District.Search.Encoded2      the same encoded once more, for the library row: its multipath holds the paths of
                                  the films and of the shows encoded
    District.Search.Movie / .Show / .Person
                                  TMDb, ONLINE seconds after the last change and from ONLINE_MIN characters on: the
                                  query of TMDb Helper's search path, without the titles the library row shows
    District.Search.Busy          set from a change until all of that has been handed over
    District.Search.Total         the number of hits of all rows

    District.Search.Last          where the focus is on the right side (list, item, query): back from the show, film or
                                  genre opened there it goes to the same one again. Cleared when the search is opened from
                                  Home (Custom_1150_Search.xml)

The window's <onunload> clears the keys. The query and what was handed to the lists stay for the next visit, so
the hits are there at once, back from a show too.
"""
import json
import sys
import threading
import traceback
from urllib.parse import quote, quote_plus

import xbmc
import xbmcgui
import xbmcvfs

# the skin's scripts folder, for the helper module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import HOME, TMDBH, info_labels, logger, read_items, write_items  # noqa: E402

log = logger('district_search')

TEXT = 'District.Search.Text'
SHOWN = 'District.Search.Shown'
KEYS = 'District.Search.Keys'
ENCODED = 'District.Search.Encoded'
ENCODED2 = 'District.Search.Encoded2'
ONLINE_PROPS = {'movie': 'District.Search.Movie', 'tvshow': 'District.Search.Show', 'person': 'District.Search.Person'}
BUSY = 'District.Search.Busy'
TOTAL = 'District.Search.Total'
FILTER = 'District.Search.Filter'
LAST = 'District.Search.Last'
RECENT = 'district.search.recent.%d'
RECENT_COUNT = 'district.search.recents'
GENRE = 'district.search.genre.%d.%s'
GENRE_COUNT = 'district.search.genres'
LOCK = 'district.search.running'

# the commands among the keys; A to H: a recent search
SPACE, BACKSPACE, CLEAR, FORGET = 'S', 'X', 'Z', 'D'
RECENTS = 'ABCDEFGH'

# the rows (ids of Includes_Search.xml) and the filters that show one of them alone
ROWS = (9101, 9105, 9106, 9107, 9103, 9104)
GRIDS = (9120, 9121)
LEFT_SIDE = ('9001', '9300', '9311', '9312', '9313', '9320', '9321')
# everything on the right side: those, and the genres and new films of the empty page
HITS = tuple(str(row) for row in ROWS + GRIDS + (9171, 9172))
FILTER_ROWS = {'library': (9101,), 'movies': (9105,), 'shows': (9106,), 'people': (9107,), 'music': (9103, 9104)}

FIELD = 'Control.GetLabel(9001).index(1)'
# what a tick reads, in one info label call (each call takes Kodi's GUI lock): the search window still open (2: with a
# dialog over it, the labels of its controls are then not to be relied on), the edit field's text, the control with the
# focus, the keys pressed, the filter, and how many hits each row has
TICK_LABELS = ('$VAR[DSPy_SearchOpen]', FIELD, 'System.CurrentControlID',
               'Window(Home).Property(%s)' % KEYS, 'Window(Home).Property(%s)' % FILTER,
               ) + tuple('Container(%d).NumItems' % row for row in ROWS)
POLL = 0.05
SETTLE = 0.2
RETURN_WAIT = 4.0  # how long the hits are awaited to go back to the last one
ONLINE = 0.6
ONLINE_MIN = 2
SHOWN_MAX = 17   # characters the field has room for
OWN_MAX = 60     # library titles left out of TMDb's rows
GENRES_MAX = 12
GENRE_SAMPLE = 800

FILE = xbmcvfs.translatePath('special://profile/addon_data/skin.district/searches.json')
FILE_VERSION = 1


def encode(text):
    return quote_plus(text.replace('\\', '\\\\').replace('"', '\\"')) if text else ''


def rpc(method, **params):
    """The result of a JSON-RPC call, {} when it failed."""
    try:
        answer = json.loads(xbmc.executeJSONRPC(json.dumps(
            {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})))
    except ValueError:
        return {}
    result = answer.get('result')
    return result if isinstance(result, dict) else {}


def press(text, keys, recents):
    """The query after the given keys, and whether the recent searches are to be forgotten."""
    forget = False
    for key in keys:
        if key == SPACE:
            text += ' ' if text and not text.endswith(' ') else ''
        elif key == BACKSPACE:
            text = text[:-1]
        elif key == CLEAR:
            text = ''
        elif key == FORGET:
            forget = True
        elif key in RECENTS:
            i = RECENTS.index(key)
            text = recents[i] if i < len(recents) else text
        else:
            text += key
    return text, forget


def own_ids(method, answer, text):
    """The TMDb ids of the library's titles that match, for the part of the path that leaves them out."""
    rules = [{'field': field, 'operator': 'contains', 'value': text} for field in ('title', 'originaltitle')]
    items = rpc(method, properties=['uniqueid'], filter={'or': rules}, limits={'end': OWN_MAX}).get(answer) or []
    return [item['uniqueid']['tmdb'] for item in items if str((item.get('uniqueid') or {}).get('tmdb', '')).isdigit()]


def online_query(kind, text):
    """The end of TMDb Helper's search path: the query, and the ids it is to leave out."""
    query = quote_plus(text)
    ids = {'movie': ('VideoLibrary.GetMovies', 'movies'), 'tvshow': ('VideoLibrary.GetTVShows', 'tvshows')}.get(kind)
    own = own_ids(*ids, text) if ids else []
    if own:
        query += '&exclude_key=tmdb_id&exclude_operator=eq&exclude_value=' + quote(' / '.join(own), safe='')
    return query


class Recents:
    """The recent searches, the newest first: a file, and the properties the page lists them from."""

    def __init__(self, home):
        self.home = home
        saved = read_items(FILE, FILE_VERSION).get('recent')
        self.items = [text for text in saved if isinstance(text, str) and text] if isinstance(saved, list) else []
        self.show()

    def show(self):
        for i in range(len(RECENTS)):
            if i < len(self.items):
                self.home.setProperty(RECENT % (i + 1), self.items[i])
            else:
                self.home.clearProperty(RECENT % (i + 1))
        self.home.setProperty(RECENT_COUNT, str(len(self.items)))

    def add(self, text):
        text = text.strip()
        if len(text) < ONLINE_MIN or (self.items and self.items[0].lower() == text.lower()):
            return
        self.items = ([text] + [old for old in self.items if old.lower() != text.lower()])[:len(RECENTS)]
        self.save()

    def forget(self):
        self.items = []
        self.save()

    def save(self):
        self.show()
        try:
            write_items(FILE, FILE_VERSION, {'recent': self.items})
        except OSError as error:
            log('recent searches not saved: %s' % error, xbmc.LOGWARNING)


def genres(home):
    """The tiles of the empty page: the genres with the most films, each with the fanart of one of them. Once per
    session, from a random part of a large library."""
    try:
        ids = {item['label']: item['genreid']
               for item in rpc('VideoLibrary.GetGenres', type='movie').get('genres') or []}
        films = {}
        for movie in rpc('VideoLibrary.GetMovies', properties=['genre', 'art'], limits={'end': GENRE_SAMPLE},
                         sort={'method': 'random'}).get('movies') or []:
            for name in movie.get('genre') or []:
                if name in ids:
                    films.setdefault(name, []).append(movie)
        used, count = set(), 0
        for name in sorted(films, key=lambda name: (-len(films[name]), name))[:GENRES_MAX]:
            pictures = [movie for movie in films[name] if (movie.get('art') or {}).get('fanart')]
            # a film no other tile shows, best one that names this genre first
            pictures.sort(key=lambda movie: (movie['movieid'] in used, movie['genre'][0] != name))
            count += 1
            home.setProperty(GENRE % (count, 'name'), name)
            home.setProperty(GENRE % (count, 'id'), str(ids[name]))
            home.setProperty(GENRE % (count, 'art'), pictures[0]['art']['fanart'] if pictures else '')
            if pictures:
                used.add(pictures[0]['movieid'])
        home.setProperty(GENRE_COUNT, str(count))
    except Exception:  # the page works without them
        log('genres failed:\n%s' % traceback.format_exc(), xbmc.LOGERROR)


class Search:
    """The query and what follows from it."""

    def __init__(self, home):
        self.home = home
        self.text = home.getProperty(TEXT)
        self.recents = Recents(home)
        self.keys = 0          # how many of the keys pressed have been taken
        self.field = None      # the edit field's text when last looked at, None while it has no focus
        self.since = ONLINE    # seconds since the last change; an old query is searched at once
        self.library = None    # the query the library / TMDb was last asked for
        self.online = None
        self.chosen = ''       # the filter
        self.quiet = 0.0       # seconds since everything was handed over
        self.total = None
        self.waited = 0.0
        self.start = None      # where the focus was when the window opened: control, key
        self.last = home.getProperty(LAST)
        last = self.last.split(',', 2)
        # (list, item) to go back to, None when there is none
        self.back = (last[0], int(last[1])) if len(last) == 3 and last[1].isdigit() and last[2] == self.text else None
        self.returning = self.back is not None  # the rows then stay where they are
        self.show()

    def show(self):
        text = self.text
        self.home.setProperty(TEXT, text)
        # the end of a long one, where one types
        self.home.setProperty(SHOWN, text if len(text) <= SHOWN_MAX else '\u2026' + text[1 - SHOWN_MAX:])

    def change(self, text):
        if text == self.text:
            return
        self.text = text
        self.since = self.quiet = 0.0
        if text:
            self.home.setProperty(BUSY, '1')
        if self.chosen == 'music':  # the other rows do not load under it (Search_On* in Includes_Search.xml)
            self.home.clearProperty(FILTER)
        self.show()

    def go_back(self, focus, keys):
        """The focus to the hit it was on when the window was left, as soon as that is there again; unless one has
        moved on the keys by then."""
        self.waited += POLL
        row, item = self.back
        key, there = info_labels('Container(9300).CurrentItem', 'Container(%s).NumItems' % row)
        if focus in ('9300', '9001') and not self.start:
            self.start = focus, key
        if keys or self.waited > RETURN_WAIT or (self.start and self.start != (focus, key)):
            self.back = None
        elif self.start and there.isdigit() and int(there) >= item:
            xbmc.executebuiltin('SetFocus(%s,%d,absolute)' % (row, item - 1))
            self.back = None

    def remember(self, focus):
        last = ''
        if focus in HITS:
            last = '%s,%s,%s' % (focus, info_labels('Container(%s).CurrentItem' % focus)[0], self.text)
        elif self.back or focus not in LEFT_SIDE:  # while the window changes it is a control of the next one
            return
        if last != self.last:
            self.last = last
            if last:
                self.home.setProperty(LAST, last)
            else:
                self.home.clearProperty(LAST)

    def tick(self, field, focus, keys, chosen, counts):
        self.chosen = chosen
        # typed with a real keyboard, or in Kodi's keyboard dialog. Only with the focus: while the window closes the
        # label is empty
        if focus != '9001':
            self.field = None
        elif self.field is not None and field != self.field:
            self.field = field
            self.change(field)
        if len(keys) < self.keys:  # cleared with the window
            self.keys = 0
        if len(keys) > self.keys:
            text, forget = press(self.text, keys[self.keys:], self.recents.items)
            self.keys = len(keys)
            if forget:
                self.recents.forget()
            self.change(text)
        if self.back:
            self.go_back(focus, keys)
        self.remember(focus)
        if focus == '9001':
            if field != self.text:
                rpc('Input.SendText', text=self.text, done=False)
                field = info_labels(FIELD)[0]
            self.field = field
        elif focus in HITS and self.library == self.text:
            self.recents.add(self.text)
        self.search(focus)
        self.count(chosen, counts)

    def search(self, focus):
        text = self.text.strip()
        if not text:
            if self.library != '':
                self.library = self.online = ''
                for prop in (ENCODED, ENCODED2, BUSY, FILTER) + tuple(ONLINE_PROPS.values()):
                    self.home.clearProperty(prop)
            return
        self.since += POLL
        if self.since >= SETTLE and self.library != self.text:
            self.library = self.text
            if focus not in HITS and not self.returning:
                self.rewind()
            self.returning = False
            encoded = encode(text)
            self.home.setProperty(ENCODED2, quote(encoded, safe=''))
            self.home.setProperty(ENCODED, encoded)
        if self.since >= ONLINE and self.online != self.text:
            self.online = self.text
            there = len(text) >= ONLINE_MIN and xbmc.getCondVisibility(TMDBH)
            for kind, prop in ONLINE_PROPS.items():
                if there:
                    self.home.setProperty(prop, online_query(kind, text))
                else:
                    self.home.clearProperty(prop)
        if self.library == self.online == self.text:
            self.quiet += POLL
            if 0.3 <= self.quiet < 0.3 + POLL:  # by now the lists say themselves that they load
                self.home.clearProperty(BUSY)

    @staticmethod
    def rewind():
        """The rows back to their first item: a list keeps its position when its content changes."""
        lists = ROWS + GRIDS
        for row, position in zip(lists, info_labels(*('Container(%d).CurrentItem' % row for row in lists))):
            if position.isdigit() and int(position) > 1:
                xbmc.executebuiltin('Control.Move(%d,%d)' % (row, 1 - int(position)))

    def count(self, chosen, counts):
        hits = {row: int(value) if value.isdigit() else 0 for row, value in zip(ROWS, counts)}
        total = str(sum(hits.values()))
        if total != self.total:
            self.total = total
            self.home.setProperty(TOTAL, total)
        # the row shown alone has nothing for the new query: back to all of them
        if chosen and self.quiet > 3 and not any(hits[row] for row in FILTER_ROWS.get(chosen, ())):
            self.home.clearProperty(FILTER)


def main():
    home = xbmcgui.Window(HOME)
    if home.getProperty(LOCK):
        return
    home.setProperty(LOCK, '1')
    try:
        monitor = xbmc.Monitor()
        if home.getProperty(GENRE_COUNT) in ('', '0'):
            threading.Thread(target=genres, args=(home,), name='district_genres').start()
        search = Search(home)
        while not monitor.abortRequested():
            is_open, field, focus, keys, chosen, *counts = info_labels(*TICK_LABELS)
            if not is_open:
                break
            if is_open == '1':
                search.tick(field, focus, keys, chosen, counts)
            else:
                search.search(HITS[0])
            if monitor.waitForAbort(POLL):
                break
    finally:
        home.clearProperty(LOCK)


if __name__ == '__main__':
    main()
