"""The background loop: main thread of the one Python instance (district_service.py).

It holds the instance's token, hands the windows' requests to district_service.Tasks and runs what has to go on all
the time: film colour, Cycle fanart, blurred background, light logos, person pictures, menu bar, weather bar. The
newer of two instances takes over.
"""
import hashlib
import os
import random
import re
import sys
import threading
import time

import xbmc
import xbmcgui
import xbmcvfs

SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import HOME, info_labels, logger, open_image, rpc, window_labels  # noqa: E402
from district_service import RUN_LABELS, SENDER as RUN_SENDER  # noqa: E402  (the task requests)
import district_filmcolour  # noqa: E402
import district_helpercache  # noqa: E402
import district_nav  # noqa: E402
import district_next  # noqa: E402

log = logger('district_host')

TOKEN = 'district.host.token'
VERSION = 'district.host.version'
# raise with every change to the code of the instance (all that district_service.py imports), and the number in
# $EXP[DS_PyHostDown] with it
REV = '180'
REV_PROP = 'district.host.rev'
SKIN_VERSION = 'System.AddonVersion(skin.district)'
# the container whose item counts on Home
WIDGET = 'TMDbHelper.WidgetContainer'
# set while a video or music info dialog is open: then its item counts
INFO_OPEN = 'district.art.info'
CYCLE_SECS = 10.0
KNOWN_MAX = 300   # items whose online fanart is remembered
FIRST_WAIT = 5.0  # a new item's online fanart is awaited this long
CYCLE_PICTURE = 'district.fanart.tmdb'
CYCLE_ID = 'district.fanart.tmdb.id'
CYCLE_SHOW = 'district.fanart.tmdb.show'
# fast while the focus moves, slower when it rests, slowest without Cycle fanart; never slowest on a page with the
# film colour
TICK = 0.1
IDLE_AFTER = 3.0
IDLE_TICK = 0.25
REST_TICK = 0.5
# fullscreen video, no key for 15 s: whatever changes there wakes the loop
WATCH_TICK = 1.0
WAKE_LOOK = 0.1
CYCLE_LABEL = '$VAR[DSPy_FanartCycle]'
SLOW_EVERY = 5.0
FILM_PAGE_LABEL = '$VAR[DSPy_FilmPage]'
SHOWN_LOGO_LABEL = '$VAR[DSPy_ShownLogo]'
BLUR_LABEL = '$VAR[DSPy_BlurArt]'
BLUR_NONE = 'none'  # its value on a page without a picture
BLUR_SOURCE_LABEL = '$VAR[DSPy_BlurSource]'
BLUR_SOURCE = 'TMDbHelper.Blur.SourceImage'
BLUR_LEVEL_LABEL = 'Skin.String(district.blurbg.blur)'
PERSON_WAIT_LABEL = '$VAR[DSPy_PersonArtWait]'
HOME_LABELS = (window_labels(TOKEN, INFO_OPEN, WIDGET) + ('$VAR[DSPy_Idle15]', FILM_PAGE_LABEL, SHOWN_LOGO_LABEL,
                                                          BLUR_LEVEL_LABEL, BLUR_LABEL, BLUR_SOURCE_LABEL, PERSON_WAIT_LABEL, district_nav.REST_LABEL,
                                                          district_nav.LOADED_LABEL)
               + district_filmcolour.TICK_LABELS)
TICK_BASE = len(HOME_LABELS) + len(RUN_LABELS)
FANART_LABELS = window_labels('TMDbHelper.ListItem.tmdb_id', *('TMDbHelper.ListItem.%sfanart%s' % (kind, i or '')
                                                               for kind in ('', 'tvshow.') for i in range(11)))


class OnlineFanart:
    """Cycle fanart for items with a single fanart in Kodi: TMDb Helper's online fanart, shuffled, without repeats.

    Seasons and episodes use their show's. What TMDb Helper had for an item is remembered (district_helpercache.py),
    so it is there at once the next time. On Home (hold) the picture stays while its item has the focus; elsewhere the
    item's own comes first and an online one takes its place every CYCLE_SECS."""

    def __init__(self, home):
        self.home = home
        self.id = None
        self.since = 0.0
        self.decks = {}       # id: its pictures still to come
        self.last = {}        # id: the picture it showed last
        self.shown = None
        self.waiting = False  # a new item: its first picture is taken as soon as it is known
        self.shown_key = None  # the item the shown picture belongs to
        self.show = ''        # the library id of the focused season's or episode's show
        self.known = {}       # id: its online fanart, oldest first
        self.shows = {}       # a show's library id: its tmdb id, '' for none
        self.read = ('', [])  # TMDb Helper's id and pictures as last read,
        self.owned = ('', [])  # and as last taken for an item's
        self.clear()

    def clear(self):
        self.id = None
        self.drop()

    def show_id(self, dbid):
        """The tmdb id of the library show dbid, read once per show."""
        if dbid not in self.shows:
            tmdb_id = ''
            try:
                show = rpc('VideoLibrary.GetTVShowDetails', {'tvshowid': int(dbid), 'properties': ['uniqueid']})
                tmdb_id = str(show['tvshowdetails'].get('uniqueid', {}).get('tmdb') or '')
            except (KeyError, TypeError, ValueError) as exc:
                log('no tmdb id for show %s (%s)' % (dbid, exc))
            if len(self.shows) > KNOWN_MAX:
                self.shows.clear()
            self.shows[dbid] = tmdb_id
        return self.shows[dbid]

    def settled(self, helper_id, found):
        """Whether the pictures are helper_id's: TMDb Helper writes the id before the fanart, so for a moment the last
        item's pictures stand under it."""
        read, self.read = self.read, (helper_id, found)
        if read != self.read or (helper_id != self.owned[0] and found and found == self.owned[1]):
            return False
        self.owned = self.read
        return True

    def update(self, values, item_id, dbtype, show_dbid, extras, now, hold=False, first=False):
        """values: what the loop read for FANART_LABELS. item_id, dbtype, show_dbid: the focused item. extras: Kodi has
        extra fanart for it. hold: on Home. first: no fanart of its own."""
        helper_id = values[0]
        show = show_dbid if dbtype in ('season', 'episode') and show_dbid.isdigit() else ''
        self.show = show
        if show:  # TMDb Helper's id of a season or an episode is its show's
            own = self.show_id(show)
        else:
            own = item_id if item_id and dbtype in ('movie', 'tvshow') else ''
        # not for music and other items: an id left from the last video would cycle its pictures there
        key = own or (helper_id if dbtype in ('movie', 'tvshow', 'season', 'episode') else '')
        # a film and a show can have the same id
        saved = district_helpercache.FANART + ('movie:' if dbtype == 'movie' else 'tv:') + key
        if key and key not in self.known:
            pictures = district_helpercache.cache.get(saved)
            if pictures:
                self.remember(key, pictures)
        found = []
        if helper_id and (not own or helper_id == own):  # TMDb Helper's properties are this item's
            for value in values[1:]:
                if value and value not in found:
                    found.append(value)
            if not self.settled(helper_id, found):
                found = []
            if key and len(found) > 1:  # without a key: an item that is no title
                if found != self.known.get(key):
                    district_helpercache.cache.put(saved, found)
                self.remember(key, found)
        ident = (key, item_id, dbtype)  # each episode is an item of its own, with the show's fanart
        if ident != self.id:
            # a new item: the picture shown stays until its own is there; it goes at once without an id, with extra
            # fanart in Kodi or where the item's own is shown first
            self.id, self.since, self.waiting = ident, now, bool(key) and not extras and (hold or first)
            if not self.waiting:
                self.drop()
        if not self.waiting and (not key or extras):
            return
        if self.waiting:
            if now - self.since >= FIRST_WAIT:  # nothing coming for it
                self.waiting = False
                self.drop()
        elif hold or now - self.since < CYCLE_SECS:
            return
        if len(found) < 2:
            found = self.known.get(key) or []
            if len(found) < 2:
                return
        self.waiting = False
        self.since = now
        if len(self.decks) > KNOWN_MAX:
            self.decks.clear()
            self.last.clear()
        # all of them once before one comes again, never the same twice in a row
        deck = [p for p in self.decks.get(key, ()) if p in found] or list(found)
        picture = random.choice([p for p in deck if p != self.last.get(key)] or deck)
        self.decks[key] = [p for p in deck if p != picture]
        self.last[key] = picture
        self.show_picture(picture, key, show if own else '')

    def remember(self, key, pictures):
        self.known.pop(key, None)
        self.known[key] = pictures
        if len(self.known) > KNOWN_MAX:
            del self.known[next(iter(self.known))]

    def show_picture(self, picture, key, show):
        """The picture with the item it belongs to, as the skin checks that."""
        self.shown, self.shown_key = picture, key
        self.home.setProperty(CYCLE_PICTURE, picture)
        self.home.setProperty(CYCLE_ID, key)
        if show:
            self.home.setProperty(CYCLE_SHOW, show)
        else:
            self.home.clearProperty(CYCLE_SHOW)

    @property
    def key(self):
        """The focused item's tmdb id (a season's or episode's: its show's), '' when unknown."""
        return self.id[0] if self.id else ''

    def current(self):
        """The online picture shown for the focused item, else ''."""
        return self.shown if self.shown and self.shown_key == self.key else ''

    def drop(self):
        """No online picture for the focused item."""
        self.shown = None
        self.shown_key = None
        self.home.clearProperty(CYCLE_PICTURE)
        self.home.clearProperty(CYCLE_ID)
        self.home.clearProperty(CYCLE_SHOW)


class MadePicture:
    """A picture made of another one (tile, in the subclass), kept as a file and shown as Window(Home).Property(PROP);
    SRC = the picture it is of. Made in a thread. Without PIL nothing is set: after a skin update it can fail until
    Kodi restarts (broken)."""
    KEEP = 300  # pictures kept in the cache
    SRC = ''
    WORKERS = 3  # made at once: a slow one does not keep the next waiting

    def __init__(self, home):
        self.home = home
        self.wanted = ''
        self.shown = ''      # the picture the properties are about
        self.making = set()  # the pictures being made
        self.lock = threading.RLock()
        self.dir = xbmcvfs.translatePath('special://profile/addon_data/skin.district/%s/' % self.FOLDER)
        self.broken = False
        self.failed = 0
        self.clear()

    @property
    def busy(self):
        return bool(self.making)

    def clear(self):
        with self.lock:
            self.shown = ''
            self.home.clearProperty(self.PROP)
            if self.SRC:
                self.home.clearProperty(self.SRC)

    def show(self, source, path):
        """The tile of the wanted picture; '': none could be made."""
        with self.lock:
            if source != self.wanted:
                return
            if path:
                self.home.setProperty(self.PROP, path)
                if self.SRC:
                    self.home.setProperty(self.SRC, source)
            else:
                self.clear()
            self.shown = source

    def update(self, source):
        if not source or source == self.wanted:
            return
        self.wanted = source
        path = os.path.join(self.dir, self.name(source))
        if os.path.exists(path):
            self.show(source, path)
        elif self.broken:  # no PIL: only those made before
            self.show(source, '')
        else:
            self.start()

    def start(self):
        """Has the wanted tile made; with all WORKERS busy finish() does it."""
        with self.lock:
            source = self.wanted
            if not source or source == self.shown or source in self.making or len(self.making) >= self.WORKERS:
                return
            self.making.add(source)
        threading.Thread(target=self.work, args=(source,)).start()

    def work(self, source):
        path = ''
        try:
            path = self.tile(source)
            if path:
                self.failed = 0
        finally:
            self.finish(source, path)

    def finish(self, source, path):
        with self.lock:
            self.making.discard(source)
            self.show(source, path)
        self.start()

    def prune(self):
        try:
            files = [os.path.join(self.dir, f) for f in os.listdir(self.dir) if f.endswith(self.EXT)]
            if len(files) > self.KEEP:
                files.sort(key=os.path.getmtime)
                for f in files[:len(files) - self.KEEP * 9 // 10]:  # some more, so that not every new one has to do this
                    os.remove(f)
        except OSError:
            pass

    def prepare(self, source):
        """The tile of a picture that will be shown soon, made in the caller's thread."""
        if not self.broken and not os.path.exists(os.path.join(self.dir, self.name(source))):
            self.tile(source)


class LightLogo(MadePicture):
    """A light copy of a clearlogo too dark for the skin's ground (DS_LogoImg*): Window(Home).Property(district.logo), of
    the logo in district.logo.src. Which are dark is remembered (LOGO_CACHE).

    district.logo.raw is the logo whose crop by TMDb Helper has not come for RAW_AFTER seconds: it is then shown as it
    is."""
    PROP = 'district.logo'
    SRC = 'district.logo.src'
    FOLDER = 'logo'
    EXT = '.png'
    SETTLE = 0.25
    RAW = 'district.logo.raw'
    CROP_OF = 'TMDbHelper.ListItem.CropImage.Original'
    RAW_AFTER = 1.0
    LOGO_CACHE = 'special://profile/addon_data/skin.district/logos.json'

    def __init__(self, home):
        super().__init__(home)
        self.cache = district_filmcolour.ColourCache(self.LOGO_CACHE)  # {logo: 'dark' or 'ok'}
        self.seen = ''
        self.since = 0.0
        self.raw = ''
        self.raw_since = 0.0
        self.waiting = False
        home.clearProperty(self.RAW)

    @classmethod
    def name(cls, source):
        return '1_%s%s' % (hashlib.md5(source.encode('utf-8', 'surrogatepass')).hexdigest(), cls.EXT)

    def await_crop(self, source, now):
        """To be called before rest, which takes note of the new source."""
        cropped = self.home.getProperty(self.CROP_OF) == source
        if cropped or source != self.seen:
            self.raw_since = now
            if self.raw:
                self.raw = ''
                self.home.clearProperty(self.RAW)
        elif not self.raw and now - self.raw_since >= self.RAW_AFTER:
            self.raw = source
            self.home.setProperty(self.RAW, source)
        self.waiting = not cropped and not self.raw

    def rest(self, source, now):
        if source:
            self.await_crop(source, now)
            if source != self.seen:
                self.seen, self.since = source, now
            if source in self.cache.data or now - self.since >= self.SETTLE:
                self.update(source)
        else:  # no logo, or a dialog over the page: all stays
            self.raw_since = now
            self.waiting = False
        if self.cache.dirty and not self.busy and now - self.cache.touched > district_filmcolour.CACHE_SAVE_AFTER:
            self.cache.save()

    def tile(self, source):
        """The light copy's path, '' for a logo that can be read."""
        dark = self.cache.get(source)
        if dark == 'ok':
            return ''
        path = os.path.join(self.dir, self.name(source))
        if dark and os.path.exists(path):
            return path
        try:
            img = open_image(source).convert('RGBA')
            dark = 'dark' if district_filmcolour.logo_dark(img) else 'ok'
            if dark == 'dark':
                os.makedirs(self.dir, exist_ok=True)
                temp = '%s.%d.tmp' % (path, id(self))
                self.lighten(img).save(temp, 'PNG')
                os.replace(temp, path)
                self.prune()
        except Exception as exc:
            log('logo: %s (%s)' % (exc, source), xbmc.LOGWARNING)
            self.failed += 1
            self.broken = self.failed >= 5
            return ''
        self.failed = 0
        self.cache.put(source, dark)
        return path if dark == 'dark' else ''

    @staticmethod
    def lighten(img):
        """Every dark colour of an RGBA picture as light as it was dark, in its hue; cut to its visible edges."""
        from PIL import Image, ImageChops
        r, g, b, alpha = img.split()
        high = ImageChops.lighter(ImageChops.lighter(r, g), b)
        low = ImageChops.darker(ImageChops.darker(r, g), b)
        more = ImageChops.subtract(ImageChops.invert(high), low)  # 255 - high - low, 0 for what is light already
        light = Image.merge('RGBA', [ImageChops.add(c, more) for c in (r, g, b)] + [alpha])
        return light.crop(alpha.point(lambda a: 255 if a > 8 else 0).getbbox())


class BackgroundBlur(MadePicture):
    """The blurred background (Includes_BlurBackground.xml): a 2 x 2 tile with the picture at the top right, mirrored to
    the left and down. As TMDb Helper's blur, but of exactly the picture the skin shows ($VAR[DSPy_BlurArt]).
    Window(Home).Property(district.blurbg) = the file without TILED, which the skin adds."""
    PROP = 'district.blurbg'
    FOLDER = 'blur'
    KEEP = 1500     # about 35 MB
    EXT = '.jpg'
    TILED = '-tiled.jpg'
    SIZE = 480
    RADIUS = {'': 60, 'medium': 90, 'high': 130}  # Skin.String(district.blurbg.blur), '' = low
    SCALE = 4       # blurred at a quarter of the size, then scaled up
    SETTLE = 0.15   # not for every item the focus passes

    def __init__(self, home):
        super().__init__(home)
        # Kodi shows pictures under special://temp as they are; others get visible blocks
        self.dir = xbmcvfs.translatePath('special://temp/skin.district/%s/' % self.FOLDER)
        self.seen = ''
        self.since = 0.0
        self.radius = self.RADIUS['']

    def name(self, source):
        return '%s-%d-%d.jpg%s' % (hashlib.md5(source.encode('utf-8', 'surrogatepass')).hexdigest(), self.radius, self.SIZE, self.TILED)

    def level(self, value):
        """Another level was chosen: the picture on show is made again."""
        radius = self.RADIUS.get(value, self.RADIUS[''])
        if radius == self.radius:
            return
        with self.lock:
            self.radius = radius
            source, self.wanted, self.shown = self.wanted, '', ''
        self.update(source)

    def show(self, source, path):
        with self.lock:
            if path and path != os.path.join(self.dir, self.name(source)):
                return  # finish() has it made again
            super().show(source, path[:-len(self.TILED)])

    def rest(self, source, now):
        """source '': the last picture stays; BLUR_NONE: it goes."""
        if source == BLUR_NONE:
            if self.wanted or self.shown:
                with self.lock:
                    self.wanted = self.seen = ''
                    self.clear()
            return
        if source and not self.wanted:
            self.update(source)
        if source and source != self.seen:
            self.seen, self.since = source, now
        if source and (now - self.since >= self.SETTLE or os.path.exists(os.path.join(self.dir, self.name(source)))):
            self.update(source)

    def tile(self, source):
        with self.lock:
            path, radius = os.path.join(self.dir, self.name(source)), self.radius
        try:
            from PIL import Image, ImageFilter
            img = open_image(source)
            work = self.SIZE // self.SCALE
            img.draft('RGB', (work, work))  # a JPEG is decoded at the smallest size that will do
            img = img.convert('RGB')
            img.thumbnail((work, work))
            img = img.filter(ImageFilter.GaussianBlur(radius / self.SCALE))
            img = img.resize((img.width * self.SCALE, img.height * self.SCALE), Image.BILINEAR)
            os.makedirs(self.dir, exist_ok=True)
            temp = '%s.%d.tmp' % (path, threading.get_ident())
            self.mirror(img).save(temp, 'JPEG', quality=90)
            os.replace(temp, path)
            self.prune()
            return path
        except Exception as exc:
            log('blur: %s (%s)' % (exc, source), xbmc.LOGWARNING)
            self.failed += 1
            self.broken = self.failed >= 5
            return ''

    @staticmethod
    def mirror(img):
        """The picture at the top right, mirrored below and to the left."""
        from PIL import Image
        w, h = img.size
        tile = Image.new('RGB', (w * 2, h * 2))
        left = img.transpose(Image.FLIP_LEFT_RIGHT).resize((w * 2, h), Image.BILINEAR).crop((w, 0, w * 2, h))
        for part, x in ((img, w), (left, 0)):
            tile.paste(part, (x, 0))
            tile.paste(part.transpose(Image.FLIP_TOP_BOTTOM), (x, h))
        return tile


class Events(xbmc.Monitor):
    """Hands the windows' requests (NotifyAll(district.run,...)) to district_service.Tasks at once."""

    def __init__(self, tasks=None):
        super().__init__()
        self.tasks = tasks
        self.woken = False

    def rest(self, seconds):
        """waitForAbort(seconds) that a message ends early."""
        end = time.time() + seconds
        while not self.woken:
            left = end - time.time()
            if left <= 0:
                break
            if self.waitForAbort(min(WAKE_LOOK, left)):
                return True
        self.woken = False
        return self.abortRequested()

    def onNotification(self, sender, method, data):
        if sender == RUN_SENDER or method.startswith('Player.'):
            self.woken = True
        if sender == RUN_SENDER and self.tasks:
            self.tasks.poll()


def main(tasks=None):
    """tasks: district_service.Tasks."""
    home = xbmcgui.Window(HOME)
    token = '%.6f' % time.time()
    home.setProperty(TOKEN, token)
    home.setProperty(VERSION, xbmc.getInfoLabel(SKIN_VERSION))
    home.setProperty(REV_PROP, REV)
    threading.Thread(target=district_next.set_ratings, args=(home,), daemon=True).start()
    threading.Thread(target=district_next.keymap, daemon=True).start()
    try:
        run(home, token, tasks)
    finally:
        if home.getProperty(TOKEN) == token:
            for key in (TOKEN, VERSION, REV_PROP):
                home.clearProperty(key)


class NextInfoFanart:
    """The picture the video info will open with: a random online fanart of the focused item, loaded and blurred before
    the dialog opens. DialogVideoInfo.xml copies it to district.infofanart."""
    PROP = 'district.infofanart.next'
    ID = 'district.infofanart.next.id'        # whose it is: tmdb id (a season's or an episode's: its show's),
    SHOW = 'district.infofanart.next.show'    # the show's library id,
    LABEL = 'district.infofanart.next.label'  # and the item's label, for items without a tmdb id
    LOAD_AFTER = 1.0

    def __init__(self, home, blur):
        self.home = home
        self.blur = blur
        self.decks = {}   # key: its pictures still to come
        self.last = {}    # key: the picture its info showed last
        self.busy = False
        self.clear()

    def clear(self):
        self.ident = None
        self.picture = self.loaded = ''
        for prop in (self.PROP, self.ID, self.SHOW, self.LABEL):
            self.home.clearProperty(prop)

    def update(self, online, label, info_open, rested, blurred):
        """blurred: also blur the picture ahead (not in the library)."""
        if info_open:  # it has its picture: the next opening gets another one
            if self.ident:
                self.last[self.ident[0]] = self.picture
                self.clear()
            return
        key, show = online.key, online.show
        pictures = online.known.get(key) or []
        if not key or len(pictures) < 2:
            if self.ident:
                self.clear()
            return
        if (key, show, label) != self.ident:
            if self.ident and self.ident[0] == key and self.picture in pictures:
                pass  # another episode of the show: the picture is still unseen
            else:
                if self.ident:  # not opened: back into its deck
                    self.decks.setdefault(self.ident[0], []).append(self.picture)
                self.picture = self.draw(key, pictures, online.shown)
                self.loaded = ''
            self.ident = (key, show, label)
            for prop, value in ((self.PROP, self.picture), (self.ID, key), (self.SHOW, show), (self.LABEL, label)):
                self.home.setProperty(prop, value) if value else self.home.clearProperty(prop)
        if rested >= self.LOAD_AFTER and self.loaded != self.picture and not self.busy:
            self.loaded = self.picture
            self.busy = True
            threading.Thread(target=self.load, args=(self.picture, blurred)).start()

    def draw(self, key, pictures, on_home):
        if len(self.decks) > KNOWN_MAX:
            self.decks.clear()
            self.last.clear()
        deck = [p for p in self.decks.get(key, ()) if p in pictures] or list(pictures)
        random.shuffle(deck)
        # never the last one again, and rather not the one on Home
        fresh = [p for p in deck if p != self.last.get(key)] or deck
        picture = next((p for p in fresh if p != on_home), fresh[0])
        deck.remove(picture)
        self.decks[key] = deck
        return picture

    def load(self, picture, blurred):
        try:
            open_image(picture)
            if blurred:
                self.blur.prepare(picture)
        except Exception as exc:  # the dialog loads it itself then
            log('info fanart not preloaded: %s' % exc)
        finally:
            self.busy = False


PERSON_PICTURES = 12     # a person's best known films and shows
PERSON_ENOUGH = 3        # with fewer leading parts, smaller ones count too
IMAGE_URL = 'https://image.tmdb.org/t/p/w1280'
NOT_FILMS = {99, 10763, 10764, 10767}  # TMDb genres: documentary, news, reality, talk


def known_for(credits, department=''):
    """The backdrops of what a person is best known for, the most votes first: {picture: 'movie/<id>' or 'tv/<id>'}.
    credits: TMDb's combined_credits. Leading parts, or the work of their department; smaller parts only when there is
    little else."""
    leading, small = [], []
    acting = department in ('', 'Acting')
    for kind in ('cast', 'crew'):
        for entry in credits.get(kind) or ():
            if not entry.get('backdrop_path') or entry.get('adult') or NOT_FILMS & set(entry.get('genre_ids') or ()):
                continue
            show = entry.get('media_type') == 'tv'
            if kind == 'cast':
                part = (entry.get('character') or '').lower()
                if any(word in part for word in ('self', 'archive', 'uncredited')):
                    continue
                order = entry.get('order')
                lead = acting and ((entry.get('episode_count') or 0) >= 5 if show else order is not None and order < 8)
            else:
                lead = not acting and entry.get('department') == department
            (leading if lead else small).append(entry)
    found = {}
    for entries in (leading, small):
        if len(found) >= PERSON_ENOUGH:
            break
        for entry in sorted(entries, key=lambda e: e.get('vote_count') or 0, reverse=True):
            picture = IMAGE_URL + entry['backdrop_path']
            if picture not in found and len(found) < PERSON_PICTURES:
                found[picture] = '%s/%s' % ('tv' if entry.get('media_type') == 'tv' else 'movie', entry.get('id'))
    return found


class PersonFanart:
    """The picture behind a person page: a random one of what they are best known for (known_for), drawn once per
    opening, in Window(Home).Property(district.personfanart). Without an answer from TMDb: the fanart of the page's
    film row."""
    PROP = 'district.personfanart'
    IDENT = window_labels('district.origin.tmdb_id') + ('ListItem.Property(department)',)
    ROW = tuple('Container(9480).ListItemAbsolute(%d).%s' % (i, part) for i in range(20)
                for part in ('Art(fanart)', 'DBType', 'UniqueID(tmdb)'))
    SETTLE = 0.3      # the page must stand still this long
    STALE_MAX = 3.0   # the last person's pictures may stand in the row this long
    API_WAIT = 5.0    # TMDb's answer is awaited this long

    def __init__(self, home):
        self.home = home
        self.since = None
        self.read = None   # (person, pictures) last drawn from the row
        self.known = {}    # person: {picture: title}; None while TMDb is asked, {} without an answer
        self.decks = {}
        self.last = {}

    def update(self, state, now):
        """state ($VAR[DSPy_PersonArtWait]): 'open' = no picture yet, 'rows' = the film row has loaded as well, else ''."""
        if not state:
            if self.since is not None:
                self.since = None
                self.known = {person: pictures for person, pictures in self.known.items() if pictures != {}}
            return
        if self.since is None:
            self.since = now
        if now - self.since < self.SETTLE:
            return
        person, department = info_labels(*self.IDENT)
        if not person:
            return
        if person not in self.known:
            if len(self.known) > KNOWN_MAX:
                self.known.clear()
                self.decks.clear()
                self.last.clear()
            self.known[person] = None
            threading.Thread(target=self.ask, args=(person, department)).start()
            return
        pictures = self.known[person]
        if pictures is None and now - self.since < self.API_WAIT:
            return
        if not pictures:
            pictures = self.row(person, now) if state == 'rows' else {}
        if pictures:
            self.draw(person, pictures)

    def ask(self, person, department):
        pictures = {}
        try:
            from district_studio import reviews_api_key, reviews_get
            key = reviews_api_key()
            if key and person.isdigit():
                pictures = known_for(reviews_get(key, 'person/%s/combined_credits' % person), department)
        except Exception as exc:
            log('person fanart: %s' % exc, xbmc.LOGWARNING)
        finally:
            self.known[person] = pictures

    def row(self, person, now):
        values = info_labels(*self.ROW)
        pictures = {fanart: '%s/%s' % (kind, tmdb_id)
                    for fanart, kind, tmdb_id in zip(values[::3], values[1::3], values[2::3]) if fanart}
        if self.read and self.read[0] != person and self.read[1] == pictures and now - self.since < self.STALE_MAX:
            return {}
        if pictures:
            self.read = (person, pictures)
        return pictures

    def draw(self, person, pictures):
        deck = [p for p in self.decks.get(person, ()) if p in pictures] or list(pictures)
        picture = random.choice([p for p in deck if p != self.last.get(person)] or deck)
        self.decks[person] = [p for p in deck if p != picture]
        self.last[person] = picture
        self.home.setProperty(self.PROP, picture)


class PlayerLayer:
    """The playing video's Dolby Vision layer, '7FEL' or '7MEL' (Window(Home).Property(district.player.dv)): during
    playback Kodi only reports the profile, its library knows the layer."""
    PROP = 'district.player.dv'
    TRIES = (0.0, 2.0, 5.0)  # seconds after the start: the details may come late

    def __init__(self, home):
        self.home = home
        self.player = xbmc.Player()
        self.file, self.since, self.tries = '', 0.0, 0
        home.clearProperty(self.PROP)

    def update(self, now):
        current = district_filmcolour.playing_file(self.player)
        if current != self.file:
            self.file, self.since, self.tries = current, now, 0
            self.home.clearProperty(self.PROP)
        if not current or self.tries >= len(self.TRIES) or now - self.since < self.TRIES[self.tries]:
            return
        self.tries += 1
        detail = self.detail()
        if detail is not None:
            self.tries = len(self.TRIES)
            if detail in ('7FEL', '7MEL'):
                self.home.setProperty(self.PROP, detail)

    @staticmethod
    def detail():
        """hdrdetail of the playing video's stream ('' without one), None while there are no details."""
        try:
            playing = rpc('Player.GetItem', {'playerid': 1, 'properties': ['streamdetails']})
            return playing['item']['streamdetails']['video'][0].get('hdrdetail', '').upper()
        except (KeyError, IndexError, TypeError, AttributeError):
            return None


def day_minutes(text):
    """'8:38', '08:38' or '8:38 AM' as minutes since midnight, else None."""
    found = re.match(r'\s*(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?\s*([AaPp])?', text)
    if not found:
        return None
    hour, minute, half = int(found.group(1)), int(found.group(2)), (found.group(3) or '').lower()
    if half:
        hour = hour % 12 + (12 if half == 'p' else 0)
    return hour * 60 + minute


class SunBar:
    """How much of the day from sunrise to sunset is over, 1-100, in Window(Home).Property(district.weather.sun); empty
    at night."""
    PROP = 'district.weather.sun'
    LABELS = ('Window(Weather).Property(Today.Sunrise)', 'Window(Weather).Property(Today.Sunset)')

    def __init__(self, home):
        self.home = home
        self.shown = None

    def update(self):
        rise, down = [day_minutes(text) for text in info_labels(*self.LABELS)]
        clock = time.localtime()
        now = clock.tm_hour * 60 + clock.tm_min
        value = ''
        if rise is not None and down is not None and rise <= now <= down and rise < down:
            value = str(max(1, (now - rise) * 100 // (down - rise)))
        if value != self.shown:
            self.shown = value
            self.home.setProperty(self.PROP, value) if value else self.home.clearProperty(self.PROP)


def run(home, token, tasks=None):
    monitor = Events(tasks)
    online = OnlineFanart(home)
    light_logo = LightLogo(home)
    blur = BackgroundBlur(home)
    next_info = NextInfoFanart(home, blur)
    film = district_filmcolour.FilmColour(home)
    person = PersonFanart(home)
    layer = PlayerLayer(home)
    sun = SunBar(home)
    sun.update()
    nav = district_nav.NavPages(home)
    nav.update()
    nav_fade = district_nav.NavFade(home)
    was_home = False
    cycle_on = info_labels(CYCLE_LABEL)[0] == '1'
    slow_due = time.time() + SLOW_EVERY
    last_widget = last_info = last_source = ''
    last_key, moved = None, time.time()
    while not monitor.abortRequested():
        now = time.time()
        item = 'Container(%s).ListItem.' % last_widget if last_widget.isdigit() and not last_info else 'ListItem.'
        if cycle_on:
            extra = FANART_LABELS + (item + 'Art(fanart)', item + 'Art(tvshow.fanart)',
                                     item + 'UniqueID(tmdb)', item + 'DBType', item + 'TvShowDBID',
                                     item + 'Art(fanart1)', item + 'Art(tvshow.fanart1)', item + 'Label')
        else:
            extra = ()
        values = info_labels(*(HOME_LABELS + RUN_LABELS + extra + district_filmcolour.LABELS))
        run_token, info_open, widget, idle, film_page, logo, blur_level, blur_art, blur_source, person_wait, nav_rest, \
            nav_loaded, recheck = values[:len(HOME_LABELS)]
        nav.rest(nav_rest)
        nav_fade.update(nav_loaded, now)
        layer.update(now)
        light_logo.rest(logo, now)
        district_helpercache.cache.tick(now)
        blur.level(blur_level)
        blur.rest(blur_art, now)
        if blur_source and blur_source != last_source:
            last_source = blur_source
            home.setProperty(BLUR_SOURCE, blur_source)
        person.update(person_wait, now)
        # Home behind the info dialog keeps its picture; the first tick after a change of window may have read the
        # wrong list
        on_home = widget.isdigit()
        if on_home and not was_home:  # back from the settings: maybe other names in the menu bar
            nav.update()
        was_home = on_home
        settled = not on_home or not (info_open or last_info or not last_widget)
        last_widget, last_info = widget, info_open
        if tasks:
            tasks.poll(values[len(HOME_LABELS):TICK_BASE])
        if run_token != token:
            break
        if now >= slow_due or recheck:
            slow_due = now + SLOW_EVERY
            film.settings(bool(recheck))
            sun.update()
            nav.update()
            cycle = info_labels(CYCLE_LABEL)[0] == '1'
            if cycle != cycle_on:
                cycle_on = cycle
                if not cycle_on:
                    online.clear()
                    next_info.clear()
        film_values = values[TICK_BASE + len(extra):]
        film_busy = film.update(film_values, now)
        watching = idle == '1' and film_values[1] == 'player' and not film_busy
        if cycle_on and extra:
            fanart = values[TICK_BASE:TICK_BASE + len(extra)]
            key = fanart[-6:]
            # Home's item reads as nothing under a dialog or while its list loads again: it keeps its pictures
            gone = on_home and not info_open and not (fanart[-6] or fanart[-5] or fanart[-1])
            if not gone:
                if key != last_key:
                    last_key, moved = key, now
                if settled:
                    online.update(fanart[:-8], fanart[-6], fanart[-5], fanart[-4], bool(fanart[-3] or fanart[-2]), now, on_home,
                                  not (fanart[-8] or fanart[-7]))
                next_info.update(online, fanart[-1], info_open, now - moved, bool(film_page))
            wait = TICK if now - moved < IDLE_AFTER else (REST_TICK if idle == '1' else IDLE_TICK)
        else:
            wait = REST_TICK
        if film_busy:
            wait = district_filmcolour.FRAME
        elif wait == REST_TICK and idle != '1':
            wait = IDLE_TICK  # a new focus is coloured quickly
        if watching:
            wait = WATCH_TICK
        elif film_page:
            wait = min(wait, IDLE_TICK if idle == '1' else TICK)
        if blur.busy or blur.seen != blur.wanted:
            wait = min(wait, TICK)  # the colours come soon after the picture
        if light_logo.waiting:
            wait = min(wait, IDLE_TICK)  # the raw logo comes in time
        if nav_fade.waiting:
            wait = min(wait, TICK)  # the menu bar's fade comes in time
        if monitor.rest(wait) if watching else monitor.waitForAbort(wait):
            break
    quitting = home.getProperty(TOKEN) == token  # no newer run took over
    film.close(quitting)
    district_helpercache.cache.save()
    if quitting:
        online.clear()
        next_info.clear()
