"""Info dialog helper loop.

- Writes the first studio of the info dialog's item to Window(Home).Property(district.studio.first),
  the first writer / director to Window(Home).Property(district.writer.first / district.director.first) (each with a .src property: the full label).
- Lazy loading on person pages: the rows "films", "TV shows" and "behind the camera" load page 1
  (20 titles) at once; the next page is only asked for (Window(Home).Property(district.lazy.<row>))
  once the focus comes within PREFETCH titles of the end of what is loaded. Includes_VideoInfo.xml
  loads page N only while that property is >= N, for the person in Window(Home).Property(district.lazy.id).

- TMDb timeout: when TMDb Helper has not answered for the focused item after TMDB_TIMEOUT seconds (error,
  slow connection), Window(Home).Property(district.tmdb.timeout) gets its TMDb id; the skin then stops
  waiting and shows the Kodi rating (VidInfo_TmdbPending).

- Person pages have no buttons to start on: the focus goes to the first person row that is shown
  (films, else TV shows, else behind the camera), once per person.

- Rows that are still loading can take focus (they pulse meanwhile). When such a row then turns out
  empty its card hides with the focus in it; the focus goes to the nearest row above that is shown
  (or the buttons).

- The rows start at their first item: a new title's would otherwise start where the user left the last one's,
  and Regie & Crew (eleven sources) at whichever source answered first (RowStarts in district_common.py).

- Reviews: fetched in a thread of their own next to this loop, see Reviews below.

- Video library: the view remembered per add-on (ViewMemory below; the view picker saves it), and the ratings of the focused
  film, show, season or episode from district_home.py's TMDb cache (Window(Home).Property(district.rt.*),
  src "lib"): a title in the cache shows at once, a new one is taken from TMDb Helper's service (which
  looks the focused item up anyway; no plugin call of our own) once it has finished it. Until then the
  previous title's stay, so the row never drops to the Kodi rating while switching titles. Other items
  (sets, folders): the TMDb timeout above.

Like the other loops it looks every TICK seconds while something changes and only every IDLE_TICK
seconds once nothing has for IDLE_AFTER seconds. Every getInfoLabel / getCondVisibility takes Kodi's GUI
lock and so competes with drawing, so the loops read as little as they can while the user moves:
- info dialog: per tick only Window.IsTopMost, the focused control and (ROWS_SECS long) the rows' places, in one
  call; the item's labels (studio, writer,
  director, TMDb id, art) only when the focus rests, at most every FULL_EVERY (idle: FULL_IDLE) seconds. The review thread
  polls nothing: it waits until the main loop reports a new item.
- video library: per tick only the focused item's identity; ratings, TMDb timeout and the view per add-on
  only once the focus has rested on an item for one tick (not for every item scrolled past).
- the token property (a newer run takes over) is looked at once every TOKEN_EVERY seconds.

main      info dialog: a task of district_service.py (DialogVideoInfo.xml, DS_PyRun task "info")
videos    video library: task "videos" (MyVideoNav.xml)
On their own, as before: RunScript(special://skin/scripts/district_studio.py[,videos])
"""
import datetime
import json
import re
import sys
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import xbmc
import xbmcgui
import xbmcvfs

# the skin's scripts folder, for the helper modules below (Kodi does not always add it to sys.path)
sys.path.insert(0, xbmcvfs.translatePath('special://skin/scripts/'))
import district_home as mh  # noqa: E402  (TMDb cache, ratings / awards properties)
import district_next  # noqa: E402  (a show's next episode)
import district_facts
import district_spoiler  # noqa: E402  (blurred stills of unwatched episodes)
from district_common import HOME, TMDBH, RowStarts, flag, info_labels, logger, open_image, window_labels  # noqa: E402

LIBRARY = 10025
TOKEN = 'district.studio.token'
VIDEOS_TOKEN = 'district.studio.videos.token'
TICK = 0.33           # while something changes
IDLE_AFTER = 3.0      # nothing changed this long: look only every IDLE_TICK seconds
IDLE_TICK = 1.0
FULL_EVERY = 1.0      # info dialog: the item's labels at most this often (and never while the focus moves),
FULL_IDLE = 5.0       # and only this often once nothing has changed for IDLE_AFTER seconds
TOKEN_EVERY = 1.0     # look at the token property this often
SEPARATORS = (' / ', '/')
PAGE = 20
PAGES = 15
PREFETCH = 8
LAZY = 'district.lazy.'
LAZY_ROWS = (('pmovies', 9480), ('ptv', 9485), ('pcrew', 9490))
TMDB_TIMEOUT = 8.0
RATINGS_ON = TMDBH + ' + !Skin.HasSetting(district.info.hide.ratings)'  # TMDb Helper is optional
# who wrote Window(Home).Property(district.rt.*): "lib" = this loop
RT_SRC = 'district.rt.src'
# TmdbWatch: the item TMDb Helper's service has answered for, and the one marked as timed out
WATCH_LABELS = ('Window(Home).Property(TMDbHelper.ListItem.tmdb_id)', 'Window(Home).Property(district.tmdb.timeout)')
# video library: what each tick reads (one info label call): the library in front ($VAR[DSPy_LibFront],
# Includes_District.xml), the focused item's identity (its path, else its folder and label), who wrote the ratings last
LIB_TICK = ('$VAR[DSPy_LibFront]', 'ListItem.FileNameAndPath', 'ListItem.FolderPath', 'ListItem.Label',
            'Window(Home).Property(%s)' % RT_SRC) + WATCH_LABELS
# info dialog: what each tick reads: the dialog on top ($VAR[DSPy_InfoTop]), the focused control, the
# focused row's card hidden ($VAR[DSPy_InfoRowGone]: it loaded empty, rescue_focus moves the focus on)
INFO_TICK = ('$VAR[DSPy_InfoTop]', 'System.CurrentControlId', '$VAR[DSPy_InfoRowGone]') + WATCH_LABELS
# info dialog: the item's labels read when the focus rests (one info label call)
ITEM_LABELS = ('ListItem.Property(tmdb_type)', 'ListItem.UniqueID(tmdb)', 'ListItem.Studio', 'ListItem.Writer',
               'ListItem.Director', 'ListItem.Property(birthday)', 'ListItem.Property(deathday)')
# the video library in front (DSPy_LibFront): Window.IsTopMost only knows dialogs (always false for the library
# window), so Window.IsActive(videos) without a modal dialog
# library items whose ratings come from the cache (same as $EXP[VidInfo_RLib])
LIB_ITEM = ('[String.IsEqual(ListItem.DBType,movie) | String.IsEqual(ListItem.DBType,tvshow)'
            ' | String.IsEqual(ListItem.DBType,season) | String.IsEqual(ListItem.DBType,episode)'
            ' | String.IsEqual(ListItem.DBType,set)]')
SET_LIST = 9662  # hidden list: the details of a collection's first film (Includes_Views_Video.xml)
# the info dialog's rows: (list id, id of the card group around it), in the order chosen in the settings (rows_in_order);
# listed here in the default order, by their name in Skin.String(<prefix>.<place>). The cast has two lists, TMDb's and
# Kodi's own, and shows one of them
CAST_ROWS = ((9405, 9406), (50, 9401))
CAST_GROUP = 9407  # around both
TITLE_ROWS = {'cast': CAST_ROWS, 'crew': ((9410, 9411),), 'set': ((9420, 9421),), 'recs': ((9430, 9431),),
              'similar': ((9440, 9441),), 'videos': ((9450, 9451),), 'images': ((9460, 9461),), 'reviews': ((9470, 9471),)}
PERSON_ROWS = {'pmovies': ((9480, 9481),), 'ptv': ((9485, 9486),), 'pcrew': ((9490, 9491),)}
TITLE_ORDER, PERSON_ORDER = 'district.info.order', 'district.info.porder'
ROWS_SECS = 20.0   # the rows are kept on their first item this long after opening (they load in steps, until 5 s)
# which title the dialog shows (DialogVideoInfo.xml sets them once when it opens). Not its IMDb number or the show's
# name: TMDb Helper leaves them out when it opens the title again on the way back from a person
OPENED = window_labels('district.info.type', 'district.origin.tmdb_id', 'district.info.title', 'district.info.year',
                       'district.origin.season', 'district.origin.episode')
_opened = {}  # row_starts: the title shown last, and the title and the person whose rows were loaded last
BIO_BUTTON = 9002  # person pages: Biography
BIO_WAIT = 1.5     # seconds a biography is awaited before the focus goes to the rows


class TmdbWatch:
    """Marks the focused item as timed out when TMDb Helper's service has not answered for it."""

    def __init__(self, home):
        self.home = home
        self.uid = None      # uid still waited for
        self.since = 0.0
        self.settled = None  # uid the service answered for, or marked as timed out: nothing more to read

    def tick(self, uid, helper_id, timeout_id):
        """helper_id, timeout_id: TMDbHelper.ListItem.tmdb_id and district.tmdb.timeout, read with the
        loop's tick (WATCH_LABELS)."""
        if not uid or uid == self.settled:
            self.uid = None
            return
        if helper_id == uid:
            self.uid, self.settled = None, uid
            return
        now = time.time()
        if uid != self.uid:
            self.uid, self.since = uid, now
            return
        if now - self.since >= TMDB_TIMEOUT:
            if timeout_id != uid:
                self.home.setProperty('district.tmdb.timeout', uid)
            self.uid, self.settled = None, uid


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def lazy_pages(home, state, tmdb_type, person, focused):
    """Ask for the next page of a person row once the focus nears the end of what is loaded.
    state: {'id': person, row: pages}, what this loop has written (no property reads per tick)."""
    if tmdb_type != 'person':
        return
    if not person:
        return
    if state.get('id') != person:
        state.clear()
        if home.getProperty(LAZY + 'id') != person:  # once per person
            for row, _list_id in LAZY_ROWS:
                home.clearProperty(LAZY + row)
            home.setProperty(LAZY + 'id', person)
        else:  # the same person again (dialog reopened): carry on from the pages already asked for
            for row, _list_id in LAZY_ROWS:
                state[row] = max(1, _int(home.getProperty(LAZY + row), 1))
        state['id'] = person
    for row, list_id in LAZY_ROWS:
        if focused != list_id:
            continue
        pages = state.get(row, 1)
        if pages >= PAGES:
            continue
        loaded, position = (_int(v) for v in info_labels('Container(%d).NumItems' % list_id,
                                                         'Container(%d).CurrentItem' % list_id))
        if loaded < pages * PAGE:  # still loading, or the last page was not full: nothing more
            continue
        if position > loaded - PREFETCH:
            state[row] = pages + 1
            home.setProperty(LAZY + row, str(pages + 1))


def rows_in_order(prefix, rows):
    """The rows from top to bottom, as the info page shows them (nothing saved, or an incomplete order: the default one)"""
    chosen = info_labels(*['Skin.String(%s.%d)' % (prefix, place) for place in range(1, len(rows) + 1)])
    return [row for key in (chosen if set(chosen) == set(rows) else rows) for row in rows[key]]


def row_visible(group_id):
    """The card group of a row shows. Kodi leaves the two groups of the cast as they were when the one around them hides"""
    around = 'Control.IsVisible(%d) + ' % CAST_GROUP if group_id in [group for _list, group in CAST_ROWS] else ''
    return xbmc.getCondVisibility('%sControl.IsVisible(%d)' % (around, group_id))


def rescue_focus(focused):
    """Focus sits in a row whose card has just been hidden (it loaded empty): move it up."""
    rows = rows_in_order(TITLE_ORDER, TITLE_ROWS) + rows_in_order(PERSON_ORDER, PERSON_ROWS)
    for index, (list_id, group_id) in enumerate(rows):
        if list_id != focused:
            continue
        if row_visible(group_id):
            return
        # the other list of the cast, in the same place
        same = [row for row in CAST_ROWS if (list_id, group_id) in CAST_ROWS and row[0] != focused]
        # the rows above; person pages: nothing above (no buttons), so the next row below
        for other, other_group in same + rows[:index][::-1] + rows[index + 1:]:
            if row_visible(other_group):
                xbmc.executebuiltin('SetFocus(%d)' % other)
                return
        for fallback in (9001, 9002):  # story card, person hero card
            if xbmc.getCondVisibility('Control.IsVisible(%d)' % fallback):
                xbmc.executebuiltin('SetFocus(%d)' % fallback)
                return
        xbmc.executebuiltin('SetFocus(9000)')
        return


def row_starts():
    """The rows that start at their first item in the dialog just opened: all of them, but none on the way back
    (from a cast member to the film): they still hold this title's content and the place the user left."""
    tmdb_type, tmdb_id, *title = info_labels(*OPENED)
    kind = 'person' if tmdb_type == 'person' else 'title'
    if kind == 'person':
        title = [tmdb_id]
    back = _opened.get(kind) == title and _opened.get('last') != title
    _opened[kind] = _opened['last'] = title
    rows = (PERSON_ROWS if kind == 'person' else TITLE_ROWS).values()
    return RowStarts(() if back else [list_id for row in rows for list_id, _group in row])


def person_focus(state, tmdb_type, person, focused):
    """Person page: put the focus on the Biography button, once per person; without a biography (none after BIO_WAIT)
    into the first person row that is shown. True when it moved the focus."""
    if tmdb_type != 'person':
        state['person'] = state['opened'] = None
        return False
    if state.get('person') == person:
        return False
    if focused == BIO_BUTTON or focused in [row[0][0] for row in PERSON_ROWS.values()]:
        state['person'] = person
        return False
    now = time.time()
    if not state.get('opened') or state['opened'][0] != person:
        state['opened'] = (person, now)
    targets = [(BIO_BUTTON, BIO_BUTTON)]
    if now - state['opened'][1] >= BIO_WAIT:
        targets += rows_in_order(PERSON_ORDER, PERSON_ROWS)
    for control_id, shown_id in targets:
        if xbmc.getCondVisibility('Control.IsVisible(%d)' % shown_id):
            xbmc.executebuiltin('SetFocus(%d)' % control_id)
            state['person'] = person
            return True
    return False


def region_date(stamp):
    """TMDb's date (1954-03-04) as the region set in Kodi writes it (04.03.1954); anything else stays as it is."""
    match = re.match(r'(\d{4})-(\d{2})-(\d{2})$', stamp)
    if not match:
        return stamp
    try:
        return datetime.date(*map(int, match.groups())).strftime(xbmc.getRegion('dateshort')) or stamp
    except ValueError:
        return stamp


# where a person died: TMDb does not know it, Wikidata does (found by the person's TMDb id, P4985)
WIKIDATA = 'https://query.wikidata.org/sparql?'
WIKIDATA_TIMEOUT = 10
# place (P20), the state / province / part of the UK it is in, country; in English, as TMDb writes the birthplaces
DEATH_PLACE = """SELECT ?placeLabel ?stateLabel ?countryLabel WHERE {
  ?person wdt:P4985 "%s"; wdt:P20 ?place.
  OPTIONAL { ?place wdt:P17 ?country. }
  OPTIONAL { ?place wdt:P131* ?state. VALUES ?kind { wd:Q35657 wd:Q11828004 wd:Q3336843 } ?state wdt:P31 ?kind. }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul". }
} LIMIT 1"""
COUNTRY_SHORT = {'United States': 'USA', 'United States of America': 'USA', 'United Kingdom': 'UK'}
DEATH_CACHE = 'district.person.places'  # {TMDb id: place, '' = not known}, for this Kodi session
DEATH_CACHE_ITEMS = 100


def death_place(person):
    """Palo Alto, California, USA; '' when Wikidata does not know it."""
    request = Request(WIKIDATA + urlencode({'query': DEATH_PLACE % person, 'format': 'json'}),
                      headers={'User-Agent': 'Kodi skin script/1.0'})
    with urlopen(request, timeout=WIKIDATA_TIMEOUT) as response:
        rows = json.loads(response.read().decode('utf-8'))['results']['bindings']
    parts = []
    for name in ('placeLabel', 'stateLabel', 'countryLabel') if rows else ():
        value = rows[0].get(name, {}).get('value', '')
        value = COUNTRY_SHORT.get(value, value)
        if re.match(r'(Q\d+$|https?:)', value):  # no name for it
            value = ''
        if name == 'placeLabel' and not value:
            break
        if value and value not in parts:
            parts.append(value)
    return ', '.join(parts)


def show_death_place(home, person):
    """Window(Home).Property(district.person.place) for the person in district.person.place.id (VidInfo_PersonDeathLine).
    Runs in a thread of its own; a failed request is shown as not known and asked again next time."""
    try:
        cache = json.loads(home.getProperty(DEATH_CACHE) or '{}')
    except ValueError:
        cache = {}
    place = cache.get(person)
    if place is None:
        try:
            place = death_place(person)
            cache[person] = place
            home.setProperty(DEATH_CACHE, json.dumps(dict(list(cache.items())[-DEATH_CACHE_ITEMS:])))
        except Exception as exc:
            logger('district_studio')('death place: %s' % exc, xbmc.LOGWARNING)
            place = ''
        if xbmc.getInfoLabel('ListItem.UniqueID(tmdb)') != person:  # another page meanwhile
            return
    home.setProperty('district.person.place', place)
    home.setProperty('district.person.place.id', person)


def first_studio(studio):
    for separator in SEPARATORS:
        if separator in studio:
            return studio.split(separator)[0].strip()
    return studio.strip()


# ==============================================================================================
# view per add-on
# ==============================================================================================
# Kodi stores the view per folder path, and every page or sub folder of a plugin has a path of its
# own, so each new page fell back to the default view. The view picker (Custom_1161_ViewPicker.xml)
# saves the picked view per plugin and content type in Skin.String(district.view.<plugin id>.<content
# type or "none">); the video library loop below applies it to each new plugin folder.


class ViewMemory:
    """Call check() from a loop while the video window is in front."""

    def __init__(self):
        self.done = None    # folder path the saved view was applied to
        self.plugin = ''    # plugin of that folder ('' outside add-ons)
        self.loading = False

    def check(self):
        """True while it matters to look again soon: a folder is loading or new, or inside an add-on
        (its next page can come any moment). self.loading: check again next tick."""
        self.loading = xbmc.getCondVisibility('Container.IsUpdating')
        if self.loading:
            return True
        path = xbmc.getInfoLabel('Container.FolderPath')
        if path == self.done:
            return bool(self.plugin)
        self.done = path
        self.plugin = xbmc.getInfoLabel('Container.PluginName')  # only on a new folder
        if self.plugin:
            content = xbmc.getInfoLabel('Container.Content') or 'none'
            view = xbmc.getInfoLabel('Skin.String(district.view.%s.%s)' % (self.plugin, content))
            if view.isdigit() and not xbmc.getCondVisibility('Control.IsVisible(%s)' % view):
                xbmc.executebuiltin('Container.SetViewMode(%s)' % view)
        skip_parent()
        return True


def skip_parent():
    """A folder that has just opened with the focus on its ".." item (Kodi's 'Show parent folder items'):
    the focus goes to the first real item, so OK opens a title, not the folder above. Coming back up a
    level Kodi focuses the folder left, and a ".." picked on purpose stays (only new folders are looked at)."""
    control = xbmc.getInfoLabel('System.CurrentControlId')
    if not control.isdigit():
        return
    if xbmc.getCondVisibility('Container(%s).ListItem.IsParentFolder + Integer.IsEqual(Container(%s).Position,0)'
                              ' + Integer.IsGreater(Container(%s).NumItems,0)' % (control, control, control)):
        xbmc.executebuiltin('SetFocus(%s,1,absolute)' % control)


# ==============================================================================================
# reviews (runs in a thread next to the info dialog loop)
# ==============================================================================================
# Reviews for the info dialog, in every language that is there (Kodi's language first, then English).
#
# TMDb Helper asks TMDb for reviews in Kodi's language only, and TMDb filters reviews by that language,
# so most titles showed one review or none (nearly all reviews on TMDb are English). This loop fetches
# them itself, while the info dialog is open, and writes them to Window(Home):
#
#     district.reviews.count        number of reviews (0 while none / loading)
#     district.reviews.loading      '1' while they are fetched
#     district.review.<n>.author    n = 1 .. MAX
#     district.review.<n>.text
#     district.review.<n>.rating    "8.0" or empty
#     district.review.<n>.date      "24.12.2023" or empty
#
# The static list 9470 in Includes_VideoInfo.xml (VidInfo_ReviewItems) shows them. TMDb Helper's own
# API key is read from its add-on folder, so nothing has to be set up.
#
# Found reviews are also kept in Window(Home).Property(district.reviews.cache) (JSON, the last CACHE_ITEMS
# titles), so opening the same title again in this Kodi session asks TMDb nothing. Titles without reviews
# (or a failed request) are not kept there and are asked for again next time, as before.
REVIEWS_TOKEN = 'district.reviews.token'
REVIEWS_MAX = 20
REVIEWS_TIMEOUT = 10
API = 'https://api.themoviedb.org/3/'
KEY_FILE = 'special://home/addons/plugin.video.themoviedb.helper/resources/tmdbhelper/lib/api/api_keys/tmdb.py'
REVIEW_FIELDS = ('author', 'text', 'rating', 'date')
REVIEWS_CACHE = 'district.reviews.cache'
REVIEWS_CACHE_ITEMS = 12  # review texts are long: keep the property small


def reviews_api_key():
    try:
        with xbmcvfs.File(KEY_FILE) as handle:
            source = handle.read()
        match = re.search(r"API_KEY\s*=\s*'([0-9a-f]{32})'", source)
        return match.group(1) if match else ''
    except Exception:
        return ''


def reviews_get(key, path, **params):
    params['api_key'] = key
    try:
        with urlopen(API + path + '?' + urlencode(params), timeout=REVIEWS_TIMEOUT) as response:
            return json.loads(response.read().decode('utf-8'))
    except Exception as exc:
        xbmc.log('district_studio (reviews): %s failed (%s)' % (path, exc), xbmc.LOGDEBUG)
        return {}


REVIEW_LABELS = tuple('ListItem.' + name for name in (
    'DBType', 'UniqueID(tmdb)', 'IMDBNumber', 'Title', 'Year', 'Property(tvshow.tmdb_id)', 'TVShowTitle'))


def reviews_current_item():
    """(tmdb type, what identifies it) of the dialog's item, or None for items without reviews."""
    dbtype, uid, imdb, title, year, show_id, show = info_labels(*REVIEW_LABELS)
    if dbtype == 'movie':
        return ('movie', uid, imdb, title, year)
    if dbtype == 'tvshow':
        return ('tv', uid, '', title, year)
    if dbtype in ('season', 'episode'):
        return ('tv', show_id, '', show, '')
    return None


def reviews_resolve(key, item):
    """The TMDb id of the item: its own, else found by IMDb number, else by title (and year)."""
    tmdb_type, tmdb_id, imdb, title, year = item
    if tmdb_id.isdigit():
        return tmdb_id
    if imdb.startswith('tt'):
        found = reviews_get(key, 'find/' + imdb, external_source='imdb_id').get(tmdb_type + '_results') or []
        if found:
            return str(found[0]['id'])
    if title:
        params = {'query': title}
        if year.isdigit():
            params['year' if tmdb_type == 'movie' else 'first_air_date_year'] = year
        found = reviews_get(key, 'search/' + tmdb_type, **params).get('results') or []
        if found:
            return str(found[0]['id'])
    return ''


def reviews_clean(text):
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\*\*(.+?)\*\*', r'[B]\1[/B]', text, flags=re.S)
    text = re.sub(r'(?<![\w*])[*_](\S.*?\S|\S)[*_](?![\w*])', r'[I]\1[/I]', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def reviews_date(stamp):
    match = re.match(r'(\d{4})-(\d{2})-(\d{2})', stamp or '')
    return '%s.%s.%s' % (match.group(3), match.group(2), match.group(1)) if match else ''


def reviews_fetch(key, tmdb_type, tmdb_id):
    """Reviews in Kodi's language first, then English (newest first within each), at most REVIEWS_MAX."""
    lang = xbmc.getLanguage(xbmc.ISO_639_1) or 'en'
    reviews, seen = [], set()
    for language in (lang, 'en') if lang != 'en' else ('en',):
        results = reviews_get(key, '%s/%s/reviews' % (tmdb_type, tmdb_id), language=language).get('results') or []
        for review in sorted(results, key=lambda r: r.get('created_at') or '', reverse=True):
            if review.get('id') in seen or not (review.get('content') or '').strip():
                continue
            seen.add(review.get('id'))
            details = review.get('author_details') or {}
            rating = details.get('rating')
            reviews.append({
                'author': review.get('author') or details.get('username') or '',
                'text': reviews_clean(review['content']),
                'rating': '%.1f' % float(rating) if rating else '',
                'date': reviews_date(review.get('created_at')),
            })
    return reviews[:REVIEWS_MAX]


def reviews_load_cache(home):
    """{item: reviews} kept by earlier runs in this Kodi session."""
    try:
        return {tuple(item): reviews for item, reviews in json.loads(home.getProperty(REVIEWS_CACHE) or '[]')}
    except (ValueError, TypeError):
        return {}


def reviews_save_cache(home, cache):
    kept = [[list(item), reviews] for item, reviews in cache.items() if reviews][-REVIEWS_CACHE_ITEMS:]
    home.setProperty(REVIEWS_CACHE, json.dumps(kept, separators=(',', ':')))


def reviews_show(home, reviews, written):
    """Write the review properties; `written` remembers what is set, so unchanged ones are not written again."""
    values = {'district.reviews.count': str(len(reviews))}
    for n in range(1, REVIEWS_MAX + 1):
        review = reviews[n - 1] if n <= len(reviews) else {}
        for field in REVIEW_FIELDS:
            values['district.review.%d.%s' % (n, field)] = review.get(field, '')
    for name, value in values.items():
        if written.get(name) != value:
            written[name] = value
            home.setProperty(name, value)


def reviews_main(stop, changed):
    """Thread next to main(): fetches and shows the reviews of the dialog's item. Polls nothing: main()
    sets `changed` when the item (may have) changed and `stop` when the dialog is gone."""
    home = xbmcgui.Window(HOME)
    token = '%.6f' % time.time()
    home.setProperty(REVIEWS_TOKEN, token)
    monitor = xbmc.Monitor()
    key = reviews_api_key()  # '' without TMDb Helper: no reviews
    cache = reviews_load_cache(home)
    written = {}
    shown = None
    reviews_show(home, [], written)
    while not monitor.abortRequested() and not stop.is_set():
        changed.wait(IDLE_TICK)
        if stop.is_set() or monitor.abortRequested() or home.getProperty(REVIEWS_TOKEN) != token:
            break
        if not changed.is_set():
            continue
        # only the info dialog in front: not while a dialog on top of it (context menu, ...) changes ListItem
        if not xbmc.getCondVisibility('Window.IsTopMost(movieinformation)'):
            if monitor.waitForAbort(TICK):  # `changed` stays set: looked at again once the dialog is in front
                break
            continue
        changed.clear()
        item = reviews_current_item()
        if item == shown:
            continue
        shown = item
        wanted = item and key and not xbmc.getCondVisibility('Skin.HasSetting(district.info.hide.reviews)')
        if not (wanted and item in cache):  # cached: straight to the reviews, no empty step between
            reviews_show(home, [], written)
        if wanted:
            if item not in cache:
                home.setProperty('district.reviews.loading', '1')
                tmdb_id = reviews_resolve(key, item)
                cache[item] = reviews_fetch(key, item[0], tmdb_id) if tmdb_id else []
                home.clearProperty('district.reviews.loading')
                if cache[item]:
                    reviews_save_cache(home, cache)
            if stop.is_set() or home.getProperty(REVIEWS_TOKEN) != token:
                break
            if reviews_current_item() == item:
                reviews_show(home, cache[item], written)
            else:
                shown = None
                changed.set()
    if home.getProperty(REVIEWS_TOKEN) == token:
        home.clearProperty(REVIEWS_TOKEN)
        home.clearProperty('district.reviews.loading')
        reviews_show(home, [], written)


def main():
    home = xbmcgui.Window(HOME)
    token = '%.6f' % time.time()
    home.setProperty(TOKEN, token)
    # the reviews have a loop of their own (a TMDb request can take seconds): a thread, not a second script
    stop, changed = threading.Event(), threading.Event()
    reviews = threading.Thread(target=reviews_main, args=(stop, changed), name='district_reviews')
    reviews.start()
    monitor = xbmc.Monitor()
    watch = TmdbWatch(home)
    info = xbmc.getInfoLabel
    away = 0.0
    focus_state = {}
    lazy_state = {}
    tick_at = activity = time.time()
    token_at = full_at = 0.0
    focused_last = None
    item = None          # (tmdb type, TMDb id, studio, writer, director) of the last full read
    tmdb_type = uid = ''
    ratings_on = False
    rows, rows_until = row_starts(), tick_at + ROWS_SECS
    try:
        while not monitor.abortRequested():
            now = time.time()
            if now > rows_until:
                rows.labels = ()
            if now - token_at >= TOKEN_EVERY:
                token_at = now
                if home.getProperty(TOKEN) != token:
                    break
            dt, tick_at = now - tick_at, now
            topmost, focused, row_gone, helper_id, timeout_id, *places = info_labels(*INFO_TICK + rows.labels)
            topmost = topmost == '1'
            # Window.IsTopMost implies Window.IsActive: the second condition only when the first is false
            if topmost or xbmc.getCondVisibility('Window.IsActive(movieinformation)'):
                away = 0.0
            else:
                away += dt
                if away > 3:
                    break
            # ListItem.* resolves to the topmost window, so only read while the info dialog is on top
            if topmost:
                if places:
                    rows.tick(places, focused)
                focused = _int(focused)
                moving = focused_last is not None and focused != focused_last  # first tick: read at once
                focused_last = focused
                if moving:
                    activity = now
                elif item is None or now - full_at >= (FULL_EVERY if now - activity < IDLE_AFTER else FULL_IDLE):
                    # the item's labels: not while the focus moves (the page slides then)
                    full_at = now
                    tmdb_type, uid, *labels = info_labels(*ITEM_LABELS)
                    labels = tuple(labels)
                    ratings_on = xbmc.getCondVisibility(RATINGS_ON)
                    if (tmdb_type, uid) + labels != item:
                        item, activity = (tmdb_type, uid) + labels, now
                        changed.set()
                        for key, value in zip(('studio', 'writer', 'director'), labels):
                            if value:
                                home.setProperty('district.%s.first' % key, first_studio(value))
                                home.setProperty('district.%s.src' % key, value)
                            else:
                                home.clearProperty('district.%s.first' % key)
                                home.clearProperty('district.%s.src' % key)
                        for key, value in zip(('born', 'died'), labels[3:]):  # person pages (VidInfo_PersonBorn)
                            home.setProperty('district.person.%s' % key, region_date(value))
                            home.setProperty('district.person.%s.src' % key, value)
                        if (tmdb_type == 'person' and labels[4] and uid.isdigit()
                                and home.getProperty('district.person.place.id') != uid):
                            threading.Thread(target=show_death_place, args=(home, uid), daemon=True).start()
                if item is not None:
                    lazy_pages(home, lazy_state, tmdb_type, uid, focused)
                    if person_focus(focus_state, tmdb_type, uid, focused):
                        focused_last = focused = _int(info('System.CurrentControlId'))
                    if row_gone == '1':
                        rescue_focus(focused)
                    if ratings_on:
                        watch.tick(uid, helper_id, timeout_id)
            loading = rows.labels and focused_last in rows.rows  # the focused row can still move along
            if monitor.waitForAbort(TICK if loading or now - activity < IDLE_AFTER else IDLE_TICK):
                break
    finally:
        stop.set()
        changed.set()  # wakes the review thread
    if home.getProperty(TOKEN) == token:
        home.clearProperty(TOKEN)
    reviews.join(3 * REVIEWS_TIMEOUT)  # it ends with the dialog (at most one request later)


class LibRatings:
    """Ratings of the focused library item: from the cache at once, else from TMDb Helper's service
    (it looks the focused item up anyway) once it has finished that item; see the module doc. A collection shows
    its first film's: the service does not look that one up, so the hidden list SET_LIST does."""

    def __init__(self, home):
        self.home = home
        self.cache = mh.Cache()
        self.db = mh.awards_db()
        self.service = mh.ServiceRatings(home)
        self.fetch = mh.Fetch(home, 'district.rt.setpath', SET_LIST)
        self.is_set = False
        self.item = None          # (key, type, id)
        self.focused = False      # the focused item is a library item (self.item)
        self.ident = ''
        self.since = 0.0
        self.done = None          # key whose ratings are written
        self.last_save = time.time()

    def _write(self, ratings):
        key, tmdb_type, tmdb_id = self.item
        mh.write_ratings(self.home, ratings, tmdb_id, 'lib', self.ident)
        if tmdb_type in ('movie', 'tv') and tmdb_id:
            mh.write_awards(self.home, tmdb_id, mh.get_awards(self.db, tmdb_type, tmdb_id))
        else:
            mh.write_awards(self.home, None, {})
        self.done = key

    def _first_film(self, path):
        """The ratings of the focused collection's first film from SET_LIST, None while it loads."""
        key, _tmdb_type, tmdb_id = self.item
        if self.fetch.key != key:
            self.fetch.start(key, path)
            return None
        state = self.fetch.poll()
        if state is None:
            return None
        if state == 'done':
            if tmdb_id and info_labels('Container(%d).ListItem(0).UniqueID(tmdb)' % SET_LIST)[0] not in ('', tmdb_id):
                return None  # still the previous film
            ratings = mh.read_list(SET_LIST)
        else:
            ratings = {}
        self.fetch.stop()
        return ratings

    def tick(self, now, read=True):
        """True while the focused item's ratings are still awaited (short ticks). read=False: the focus
        has not moved since the last tick, so the item read then still holds (no ListItem reads)."""
        if read:
            current = mh.listitem_item() if xbmc.getCondVisibility(LIB_ITEM) else None
            self.focused = current is not None
            self.is_set = self.focused and xbmc.getInfoLabel('ListItem.DBType') == 'set'
            if self.fetch.busy and (current is None or current[0] != self.fetch.key):
                self.fetch.stop()
            if current is None:
                return False
        elif not self.focused:
            return False
        else:
            current = self.item
        path, ident = mh.CARD_ITEMS.get(current[0], (None, ''))
        if current != self.item or ident != self.ident:
            self.item, self.ident, self.since, self.done = current, ident, now, None
            if not path:
                self._write({})  # nothing TMDb could know: the Kodi rating
            else:
                cached = self.cache.ratings(current[0])
                if cached is not None:
                    self._write(cached)
        key = self.item[0]
        if self.done != key:
            got = self._first_film(path) if self.is_set else self.service.poll(key)
            if got is not None:
                if got:  # an empty answer may only mean the service was not done: not cached
                    self.cache.set_ratings(key, got)
                self._write(got)
            elif now - self.since >= mh.FETCH_TIMEOUT:
                self._write({})  # the service has not answered: the Kodi rating, not cached
                if self.fetch.busy:
                    self.fetch.stop()
        if self.cache.dirty and now - self.last_save > 10:
            self.cache.save()
            self.last_save = now
        return self.done != key

    def again(self, now):
        """Write the focused item's ratings once more (someone wrote over them): from the cache, else
        waited for as for a new item. True while they are still awaited."""
        if self.item is None:
            return False
        self.done, self.since = None, now
        path, _ident = mh.CARD_ITEMS.get(self.item[0], (None, ''))
        if not path:
            self._write({})
        else:
            cached = self.cache.ratings(self.item[0])
            if cached is not None:
                self._write(cached)
        return self.done != self.item[0]

    def close(self):
        self.fetch.stop()
        self.cache.save()


def next_episode(home):
    """The card "Weiter mit" of the focused show or season: district.next.path is what the hidden list 9660 loads (the
    episode itself, so its title, length and end time come from Kodi), district.next.none is set when there is
    none, district.next.for says which item both belong to (written last)."""
    item = info_labels(*district_next.LABELS)
    path = district_next.path_for(*item)
    if not path:
        return
    if district_next.episode_id(path) is None:
        home.setProperty('district.next.none', '1')
    else:
        home.clearProperty('district.next.none')
        home.setProperty('district.next.path', path)
    home.setProperty('district.next.for', item[2])


def season_bar(home, done):
    """Another season opened: the bar over the episodes (list 9661) scrolls to it, unless the user is in the bar.
    Returns the folder it has been moved for."""
    folder, count, current, pos, season = info_labels('Container.FolderPath', 'Container(9661).NumItems',
                                              'Container(9661).CurrentItem', '$VAR[VidView_SeasonPos]',
                                              'Container(503).ListItemAbsolute(1).Season')
    if folder == done:
        return done
    if not xbmc.getCondVisibility('Container.Content(episodes)'):
        home.clearProperty('district.seasons.open')
        return folder
    if _int(count) < 2:
        return done
    home.setProperty('district.seasons.open', season)  # the brighter chip
    home.setProperty('district.seasons.pos', str(_int(pos)))  # where up from the episodes goes
    if not xbmc.getCondVisibility('Control.HasFocus(9661)'):
        step = _int(pos) + 1 - _int(current, 1)
        if step:
            xbmc.executebuiltin('Control.Move(9661,%d)' % step)
    return folder


def videos():
    """Video library: the view per add-on, the focused item's ratings, and the TMDb timeout watcher
    for other items, while the window is open."""
    home = xbmcgui.Window(HOME)
    token = '%.6f' % time.time()
    home.setProperty(VIDEOS_TOKEN, token)
    monitor = xbmc.Monitor()
    watch = TmdbWatch(home)
    views = ViewMemory()
    lib = LibRatings(home)
    stills = district_spoiler.Stills(home, open_image, logger('district_spoiler'))
    facts = district_facts.Facts(home)
    info = xbmc.getInfoLabel
    away = 0.0
    tick_at = activity = time.time()
    token_at = 0.0
    seen = None          # identity of the focused item
    settled = False      # the focus has rested on `seen` for a tick and it has been looked at
    views_hot = lib_wait = ratings_on = False
    sets_folder = None   # the film folder set_ratings was last read for
    bar_folder = ''      # season_bar: the folder whose season the bar was moved to
    uid = ''
    # rest (as on Home): one label per tick, TMDb Helper paused on this window
    library = xbmcgui.Window(LIBRARY)
    resting = False
    # its condition: $VAR[DSPy_LibRest] (Includes_District.xml)
    timeout_id = ''
    try:
        while not monitor.abortRequested():
            now = time.time()
            if now - token_at >= TOKEN_EVERY:
                token_at = now
                if home.getProperty(VIDEOS_TOKEN) != token:
                    break
            dt, tick_at = now - tick_at, now
            if resting:
                if flag('DSPy_LibRest'):
                    if facts.wait(monitor, mh.IDLE_TICK):
                        break
                    continue
                resting = False
                library.clearProperty(mh.PAUSE)
                activity = now
            topmost, file_path, folder, label, rt_src, helper_id, timeout_id = info_labels(*LIB_TICK)
            topmost = topmost == '1'
            # in front implies Window.IsActive: the second condition only when the first is false
            if topmost or xbmc.getCondVisibility('Window.IsActive(videos)'):
                away = 0.0
            else:
                away += dt
                if away > 3:
                    break
            if topmost:
                ident = file_path or folder + label
                if ident != seen:
                    # the focus moves (scrolling, a new folder): nothing more until it rests for a tick
                    seen, settled, activity = ident, False, now
                elif not settled:
                    settled = True
                    next_episode(home)
                    bar_folder = season_bar(home, bar_folder)
                    at = xbmc.getInfoLabel('Container.FolderPath')
                    if at != sets_folder:
                        sets_folder = at
                        if at.startswith(('videodb://movies', 'library://video')):
                            threading.Thread(target=district_next.set_ratings, args=(home, at), daemon=True).start()
                    stills.check()
                    if views.check():  # a new folder: its saved view
                        activity = now
                    views_hot = views.loading or bool(views.plugin)
                    ratings_on = xbmc.getCondVisibility(RATINGS_ON)
                    uid = info('ListItem.UniqueID(tmdb)') if ratings_on else ''
                    lib_wait = ratings_on and lib.tick(now)
                else:
                    if views.loading:
                        views.check()
                        views_hot = views.loading or bool(views.plugin)
                    if ratings_on and lib.focused and not lib_wait and rt_src != 'lib':
                        # someone else (the Home loop) wrote over this item's ratings: write them again
                        lib_wait = lib.again(now)
                    if lib_wait:
                        lib_wait = lib.tick(now, read=False)
                if settled and ratings_on:
                    watch.tick(uid, helper_id, timeout_id)
                if settled and facts.tick():
                    activity = now
                if views_hot or lib_wait:
                    activity = now
            if (now - activity >= IDLE_AFTER and (watch.uid is None or timeout_id == watch.uid)
                    and flag('DSPy_LibRest')):
                resting = True
                if not xbmc.getCondVisibility(mh.FANART_CYCLE):
                    library.setProperty(mh.PAUSE, 'True')
                lib.cache.save()
            if facts.wait(monitor, mh.TICK if now - activity < IDLE_AFTER else mh.IDLE_TICK):
                break
    finally:
        lib.close()
        if resting:
            library.clearProperty(mh.PAUSE)
    if home.getProperty(VIDEOS_TOKEN) == token:
        home.clearProperty(VIDEOS_TOKEN)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'videos':
        videos()
    else:
        main()
