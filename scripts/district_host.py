"""District's background loop: the main thread of the one Python instance (district_service.py).

It holds the instance's token (Window(Home).Property(district.host.token), with the skin version and REV next to
it: $EXP[DS_PyHostDown] in Includes_District.xml starts a new instance only while none runs or the running one is
outdated), hands the windows' task requests to district_service.Tasks, and runs Cycle fanart for items with a
single fanart in Kodi (OnlineFanart: TMDb Helper's online fanart of the focused item, every CYCLE_SECS another
one, in Window(Home).Property(district.fanart.tmdb)) and the film colour (district_filmcolour.FilmColour: the accent
follows the focused film), the playing video's Dolby Vision layer (PlayerLayer),
the weather page's day bar (SunBar) and the names on show in the menu bar (district_nav.NavPages). A run that ends for any reason
clears the token; should two start anyway, the newer one takes over and the older loop ends.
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
import district_nav  # noqa: E402
import district_next  # noqa: E402

log = logger('district_host')

TOKEN = 'district.host.token'
VERSION = 'district.host.version'
# raise with every change to the instance's code (this file, district_service.py, district_filmcolour.py and all they
# import) and change the number in $EXP[DS_PyHostDown] with it
REV = '131'
REV_PROP = 'district.host.rev'
SKIN_VERSION = 'System.AddonVersion(skin.district)'
# the container whose focused item counts on Home (the spotlight or the focused row)
WIDGET = 'TMDbHelper.WidgetContainer'
# set while a video or music info dialog is open: then its own item counts (ListItem)
INFO_OPEN = 'district.art.info'
CYCLE_SECS = 10.0
KNOWN_MAX = 300   # items whose online fanart is remembered
FIRST_WAIT = 5.0  # how long a new item's online fanart is awaited for its random first picture
CYCLE_PICTURE = 'district.fanart.tmdb'
CYCLE_ID = 'district.fanart.tmdb.id'
CYCLE_SHOW = 'district.fanart.tmdb.show'
# poll fast while the focus moves, slower when it rests, slowest without Cycle fanart; on a page with a blurred background
# fast as long as keys are pressed (a new item is to get its own at once), never slowest
TICK = 0.1
IDLE_AFTER = 3.0
IDLE_TICK = 0.25
REST_TICK = 0.5
# Cycle fanart on: read every SLOW_EVERY seconds
CYCLE_LABEL = '$VAR[DSPy_FanartCycle]'
SLOW_EVERY = 5.0
# Home's ambient background (Ambient): the fanart Home shows now, while Home is up and the background is on
AMBIENT_LABEL = '$VAR[DSPy_AmbientArt]'
# the fanart the video info shows now (InfoBlur)
INFO_ART_LABEL = '$VAR[DSPy_InfoArt]'
# the fanart of the focused item in the library and the other list windows, and which window that is (LibBlur, LibTile)
LIB_ART_LABEL = '$VAR[DSPy_LibArt]'
LIB_WIN_LABEL = '$VAR[DSPy_LibWin]'
# the clearlogo shown now, as it is (LightLogo)
SHOWN_LOGO_LABEL = '$VAR[DSPy_ShownLogo]'
# a person page waits for its picture (PersonFanart)
PERSON_WAIT_LABEL = '$VAR[DSPy_PersonArtWait]'
# the focused item's place in its list (Ahead)
PLACE_LABEL = 'Container.CurrentItem'
HOME_LABELS = (window_labels(TOKEN, INFO_OPEN, WIDGET) + ('$VAR[DSPy_Idle15]', AMBIENT_LABEL, INFO_ART_LABEL,
                                                          LIB_ART_LABEL, LIB_WIN_LABEL, PLACE_LABEL, SHOWN_LOGO_LABEL,
                                                          PERSON_WAIT_LABEL, district_nav.REST_LABEL,
                                                          district_nav.LOADED_LABEL)
               + district_filmcolour.TICK_LABELS)
TICK_BASE = len(HOME_LABELS) + len(RUN_LABELS)
FANART_LABELS = window_labels('TMDbHelper.ListItem.tmdb_id', *('TMDbHelper.ListItem.%sfanart%s' % (kind, i or '')
                                                               for kind in ('', 'tvshow.') for i in range(11)))


class OnlineFanart:
    """Cycle fanart for items with a single fanart in Kodi: TMDb Helper's online fanart, shuffled, no repeats.
    Movies and shows are known by Kodi's own tmdb id at once, seasons and episodes by their show's (looked up
    once per show in the library), and the fanart TMDb Helper had for them is remembered (KNOWN_MAX items):
    back on one, a random picture of it is shown without waiting for TMDb Helper.
    On Home (hold) the picture stays as long as its item has the focus, and coming back to the item brings another one;
    elsewhere the item's own fanart is shown at once, without waiting for TMDb Helper, and an online one takes its place every
    CYCLE_SECS (first: the item has none of its own, so the online one comes as soon as it is known). Not called while
    Home's item cannot be read (run, gone)."""

    def __init__(self, home):
        self.home = home
        self.id = None
        self.since = 0.0
        self.decks = {}       # id: its pictures still to come
        self.last = {}        # id: the picture it showed last
        self.shown = None
        self.waiting = False  # a new item: its first picture is taken as soon as its fanart is known
        self.shown_key = None  # the item key the shown picture belongs to
        self.show = ''        # the focused season's or episode's show (its library id)
        self.known = {}       # id: its online fanart, oldest first
        self.shows = {}       # a show's library id: its tmdb id ('' when it has none)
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

    def update(self, values, item_id, dbtype, show_dbid, extras, now, hold=False, first=False):
        """values: what the loop read for FANART_LABELS this tick; item_id, dbtype, show_dbid: the focused
        item's UniqueID(tmdb), DBType and TvShowDBID in Kodi; extras: whether Kodi has extra fanart for it
        (Art(fanart1) or Art(tvshow.fanart1)), which TMDb Helper's own cycle goes through; hold: on Home;
        first: no fanart of its own."""
        helper_id = values[0]
        show = show_dbid if dbtype in ('season', 'episode') and show_dbid.isdigit() else ''
        self.show = show
        if show:  # TMDb Helper's id of a season or an episode is its show's
            own = self.show_id(show)
        else:
            own = item_id if item_id and dbtype in ('movie', 'tvshow') else ''
        # the rest: TMDb Helper's id; music and other items have no online fanart (an id left from the last video
        # would cycle its pictures there)
        key = own or (helper_id if dbtype in ('movie', 'tvshow', 'season', 'episode') else '')
        found = []
        if helper_id and (not own or helper_id == own):  # TMDb Helper's properties are this item's
            for value in values[1:]:
                if value and value not in found:
                    found.append(value)
            if len(found) > 1:
                self.known.pop(key, None)
                self.known[key] = found
                if len(self.known) > KNOWN_MAX:
                    del self.known[next(iter(self.known))]
        ident = (key, item_id, dbtype)  # each episode of a show is an item of its own, with the show's fanart
        if ident != self.id:
            # a new item (or back on an earlier one). As Arctic Fuse 3 with TMDb Helper's cycle: the picture
            # shown stays until the new item's random one is there. Without an id, with extra fanart in
            # Kodi (TMDb Helper's own cycle shows those), or where the item's own is shown first, it goes at once
            self.id, self.since, self.waiting = ident, now, bool(key) and not extras and (hold or first)
            if not self.waiting:
                self.drop()
        if not self.waiting and (not key or extras):
            return
        if self.waiting:
            if now - self.since >= FIRST_WAIT:  # nothing coming for it: its own fanart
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
        # all of them once before one comes again, never the same one twice in a row
        deck = [p for p in self.decks.get(key, ()) if p in found] or list(found)
        picture = random.choice([p for p in deck if p != self.last.get(key)] or deck)
        self.decks[key] = [p for p in deck if p != picture]
        self.last[key] = picture
        self.show_picture(picture, key, show if own else '')

    def show_picture(self, picture, key, show):
        """The picture with the item it belongs to (the fanart variables of Home's hero check it)."""
        self.shown, self.shown_key = picture, key
        self.home.setProperty(CYCLE_PICTURE, picture)
        self.home.setProperty(CYCLE_ID, key)
        if show:
            self.home.setProperty(CYCLE_SHOW, show)
        else:
            self.home.clearProperty(CYCLE_SHOW)

    @property
    def key(self):
        """The focused item's key (its tmdb id, a season's or an episode's that of its show), '' when unknown."""
        return self.id[0] if self.id else ''

    def current(self):
        """The online picture the fanart variables show for the focused item, or '' (none, or still the last item's)."""
        return self.shown if self.shown and self.shown_key == self.key else ''

    def drop(self):
        """No online picture for the focused item: the fanart variables fall back to TMDb Helper's / its own."""
        self.shown = None
        self.shown_key = None
        self.home.clearProperty(CYCLE_PICTURE)
        self.home.clearProperty(CYCLE_ID)
        self.home.clearProperty(CYCLE_SHOW)


class Ambient:
    """Home's background beside the fanart (Includes_Home.xml, Home_Backdrop), as Arctic Fuse 3 does with TMDb Helper's
    blur, but of exactly the picture Home shows (also the online fanart of OnlineFanart, which TMDb Helper never
    blurs): blurred (480 px, radius 40) and laid out as a mirrored 2 x 2 tile (the blur top right, mirrored to the
    left and down), cached in addon_data. Window(Home).Property(district.ambient) = the tile, district.ambient.src = the
    picture it is of. Made in a thread of its own; needs PIL (script.module.pil), without it nothing is set.

    Whenever a tile cannot be made the property is cleared, so Home shows TMDb Helper's own tile of the same fanart
    (Home_AmbientTile) instead of a stale one. After a skin update or reload a new instance starts in a fresh Python
    interpreter, and there PIL can fail until Kodi restarts (a C extension loaded once per process); then this stays
    out of the way for the rest of the session (broken) and TMDb Helper's tile, made in its own long running
    service, is the background. The tile of an earlier instance is dropped at the start for the same reason."""
    PROP = 'district.ambient'
    SRC = 'district.ambient.src'
    SIZE = 480
    RADIUS = 40
    QUALITY = 95
    KEEP = 300  # tiles kept in the cache
    DARK = 360   # how dark: lower is darker; bright pictures lose far more than dark ones (darken)
    LIFT = 0.5   # how much of the picture's own average colour goes over it: no part of a dark film stays black
    LEVEL = 80   # the average level dark pictures are raised to, BOOST times theirs at most
    BOOST = 3.0
    FINE = True          # made in floating point (fine), else as it is (LibBlur)
    SMALL = (48, 27)     # enough for what the blur leaves
    PIECE = (480, 270)   # a quarter of the tile: the rest is its mirror image
    STEPS = 2    # parts of a colour step told apart
    GRAIN = 1.5  # fine noise, hides the last steps
    NOISE = 720  # the size of the noise, enough for the largest piece (sizes)
    noise = None  # (masks, grain), made once: it takes far longer than a picture
    FOLDER = 'ambient'
    EXT = '.jpg'
    WORKERS = 3  # tiles made at once: one whose picture Kodi has to load first does not keep the next item waiting

    def __init__(self, home):
        self.home = home
        self.wanted = ''
        self.shown = ''      # the picture the properties are about
        self.making = set()  # the pictures whose tile is being made
        self.lock = threading.RLock()
        # the fine ones under special://temp: from there Kodi shows them as they are. From elsewhere it puts a copy of its own
        # into its picture cache, compressed so much that the blocks are back (CTextureCache::IsCachedImage)
        root = 'special://temp/skin.district' if self.FINE else 'special://profile/addon_data/skin.district'
        self.dir = xbmcvfs.translatePath('%s/%s/' % (root, self.FOLDER))
        self.broken = False
        self.failed = 0
        self.clear()

    @classmethod
    def name(cls, source):  # with what changes the picture: Kodi caches it by its path
        lift = 'l%d_%d_%d_' % (cls.LIFT * 100, cls.LEVEL, cls.BOOST * 10) if cls.LIFT else ''
        return '%s%sd%d_%s.jpg' % ('q_' if cls.FINE else '', lift, cls.DARK, hashlib.md5(source.encode('utf-8', 'surrogatepass')).hexdigest())

    @property
    def busy(self):
        return bool(self.making)

    def clear(self):
        with self.lock:
            self.shown = ''
            self.home.clearProperty(self.PROP)
            self.home.clearProperty(self.SRC)

    def show(self, source, path):
        """The tile of the wanted picture; '': none could be made, TMDb Helper's is shown instead of the last picture's."""
        with self.lock:
            if source != self.wanted:
                return
            if path:
                self.home.setProperty(self.PROP, path)
                self.home.setProperty(self.SRC, source)
            else:
                self.clear()
            self.shown = source

    def update(self, source):
        if not source or source == self.wanted:
            return
        self.wanted = source
        path = os.path.join(self.dir, self.name(source))
        if os.path.exists(path):  # at once, whatever else is being made
            self.show(source, path)
        elif self.broken:  # no PIL here: only tiles made before, else TMDb Helper's
            self.show(source, '')
        else:
            self.start()

    def start(self):
        """Have the wanted tile made; with all WORKERS busy the first one that is done sees to it (finish)."""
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

    def prepare(self, source):
        """Make the tile of a picture that is not on show yet (Ahead); one that cannot be made says nothing about PIL."""
        path = os.path.join(self.dir, self.name(source))
        with self.lock:
            if os.path.exists(path) or source in self.making or len(self.making) >= self.WORKERS:
                return
            self.making.add(source)
        done = ''
        try:
            self.build(source, path)
            done = path
        except Exception as exc:
            log('ahead: %s (%s)' % (exc, source))
        finally:
            self.finish(source, done)  # shown if the focus has come to it meanwhile

    def tile(self, source):
        path = os.path.join(self.dir, self.name(source))
        if os.path.exists(path):
            return path
        try:
            from PIL import Image  # noqa: F401
        except Exception as exc:  # no PIL, or PIL not usable in this interpreter (after a skin reload)
            log('ambient off: no PIL (%s)' % exc, xbmc.LOGWARNING)
            self.broken = True
            return ''
        try:
            self.build(source, path)
            return path
        except Exception as exc:  # unreadable picture, or PIL broken in this interpreter
            if os.path.exists(path):  # made by the other one meanwhile
                return path
            log('ambient: %s (%s)' % (exc, source), xbmc.LOGWARNING)
            self.failed += 1
            if self.failed >= 5:  # five pictures in a row: PIL itself does not work here
                log('ambient off for this session: TMDb Helper\'s tile instead', xbmc.LOGWARNING)
                self.broken = True
            return ''

    def build(self, source, path):
        from PIL import Image, ImageFilter
        os.makedirs(self.dir, exist_ok=True)
        img = open_image(source)
        img.draft('RGB', (self.SIZE // 2, self.SIZE // 2))  # a JPEG is decoded at the smallest size that will do
        img = img.convert('RGB')
        img.thumbnail((self.SIZE // 4, self.SIZE // 4))  # blurred at a quarter of the size, then scaled up
        tile = self.make(Image, img.filter(ImageFilter.GaussianBlur(self.RADIUS / 4)))
        temp = '%s.%d.tmp' % (path, threading.get_ident())  # Home, the video info and Ahead may make the same one at once
        tile.save(temp, 'JPEG', quality=self.QUALITY, subsampling=0 if self.FINE else -1)
        os.replace(temp, path)
        self.prune()

    def make(self, Image, img):
        """The picture to save, of the blurred one at a quarter of the size."""
        if self.FINE:
            return self.fine(Image, img)
        img = img.resize((img.width * 4, img.height * 4), Image.BICUBIC)
        return self.layout(Image, self.darken(img))

    def sizes(self, img):
        """(what the blurred picture is shrunk to, the size of the piece to make of it)"""
        return self.SMALL, self.PIECE

    @classmethod
    def grains(cls, Image):
        """(masks, grain): the masks that pick the parts of a colour step at random, and the fine noise."""
        if Ambient.noise is None:
            size = (cls.NOISE, cls.NOISE)
            dice = Image.frombytes('L', size, os.urandom(size[0] * size[1]))
            masks = [dice.point([255 if value * cls.STEPS // 256 == step else 0 for value in range(256)])
                     for step in range(1, cls.STEPS)]
            Ambient.noise = masks, Image.effect_noise(size, cls.GRAIN)
        return Ambient.noise

    def fine(self, Image, img):
        """Shrunk, darkened and enlarged in floating point, only then rounded to whole colour values, at random up or down
        (dithering): rounded any earlier the soft gradients turn into visible bands and blocks. Only the piece the layout
        repeats is made, and laid out as the last step: TV boxes are slow."""
        from PIL import ImageChops
        small, piece = self.sizes(img)
        _img, average, gain = self.shade(img)
        masks, grain = self.grains(Image)
        area = (0, 0) + piece
        masks, grain = [mask.crop(area) for mask in masks], grain.crop(area)
        bands = []
        for band, colour in zip(img.split(), average):
            scale, offset = (1 - self.LIFT) * gain, colour * self.LIFT * gain
            band = band.convert('F').resize(small, Image.BOX).point(lambda value: value * scale + offset)
            around = self.layout(Image, band)  # the piece is its top right corner: it goes on smoothly at the seams
            band = around.resize(piece, Image.BICUBIC, box=(around.width - band.width, 0, around.width, band.height))
            half = 0.5 / self.STEPS
            out = band.point(lambda value: value * 1 + half).convert('L')
            for step, mask in enumerate(masks, 1):
                part = step / self.STEPS + half
                out.paste(band.point(lambda value: value * 1 + part).convert('L'), (0, 0), mask)
            bands.append(ImageChops.add(out, grain, 1, -128))
        return self.layout(Image, Image.merge('RGB', bands))

    @classmethod
    def gain(cls, level):
        """What a picture of this level is multiplied by: 20 becomes 19, 100 becomes 78, 200 becomes 129 (DARK 360)."""
        return 1 / (1 + level / cls.DARK)

    @classmethod
    def darken(cls, img):
        """The text stands on it, whatever the fanart: bright ones get darker, dark ones a little brighter (LIFT)."""
        img, _average, gain = cls.shade(img)
        return img.point(lambda value: min(255, int(value * gain + 0.5)))

    @classmethod
    def shade(cls, img):
        """(the picture with LIFT, its average colour, what it is to be multiplied by)"""
        average = img.resize((1, 1), resample=4).getpixel((0, 0))  # 4: BOX, the mean of all pixels
        if cls.LIFT:
            img = img.point([int(value * (1 - cls.LIFT) + colour * cls.LIFT + 0.5) for colour in average for value in range(256)])
        counts = img.convert('L').histogram()
        total = sum(counts)
        mean = sum(value * count for value, count in enumerate(counts)) / total
        seen = bright = 0
        while seen < total * 0.95:  # the level of the brightest parts
            seen += counts[bright]
            bright += 1
        gain = cls.gain(max(mean, bright * 0.7))
        if cls.LIFT and mean * gain < cls.LEVEL:
            gain = min(cls.LEVEL / max(mean, 1), gain * cls.BOOST)
        return img, average, gain

    @staticmethod
    def layout(Image, img):
        """The blurred picture as the mirrored 2 x 2 tile."""
        w, h = img.size
        tile = Image.new(img.mode, (w * 2, h * 2))
        flip = img.transpose(Image.FLIP_LEFT_RIGHT)
        tile.paste(img, (w, 0))
        tile.paste(flip, (0, 0))
        tile.paste(img.transpose(Image.FLIP_TOP_BOTTOM), (w, h))
        tile.paste(flip.transpose(Image.FLIP_TOP_BOTTOM), (0, h))
        return tile

    def prune(self):
        try:
            files = [os.path.join(self.dir, f) for f in os.listdir(self.dir) if f.endswith(self.EXT)]
            if len(files) > self.KEEP:
                files.sort(key=os.path.getmtime)
                for f in files[:len(files) - self.KEEP * 9 // 10]:  # some more, so that not every new one has to do this
                    os.remove(f)
        except OSError:
            pass


class InfoTile(Ambient):
    """The video info's background beside its fanart (Includes_VideoInfo.xml, VidInfo_Backdrop): Home's mirrored tile, of
    the fanart the dialog shows. The same files as Home's, so a picture Home has shown is there at once. Dropped when the
    dialog closes, so the next film does not open over the last one's."""
    PROP = 'district.infotile'
    SRC = 'district.infotile.src'

    def follow(self, source, info_open):
        if info_open:  # no source for a moment (another dialog on top): the picture stays
            self.update(source)
        elif self.wanted:
            self.wanted = ''
            self.clear()


class PersonTile(InfoTile):
    """The same for a person page (VidInfo_HasPersonTile), of the fanart it shows. Apart from InfoTile, which keeps the
    tile of the film the page was opened from."""
    PROP = 'district.persontile'
    SRC = 'district.persontile.src'


class InfoBlur(InfoTile):
    """The video info's blurred art (Includes_VideoInfo.xml, VidInfo_Blur): as InfoTile, less blurred and not mirrored."""
    PROP = 'district.infoblur'
    SRC = 'district.infoblur.src'
    RADIUS = 10  # a quarter of Home's tile: soft, but one still sees what the picture shows
    QUALITY = 95
    KEEP = 300
    FOLDER = 'infoblur'
    DARK = 450  # DialogVideoInfo.xml dims it as well

    @classmethod
    def name(cls, source):  # with the radius: another one makes new pictures (Kodi caches them by path too)
        return '%d_%s' % (cls.RADIUS, super().name(source))

    def sizes(self, img):  # in its own shape: DialogVideoInfo.xml crops it; little blurred, so not shrunk
        return img.size, (img.width * 6, img.height * 6)

    @staticmethod
    def layout(Image, img):
        return img


class Resting(InfoTile):
    """The background of a list window: made once the focus rests (SETTLE), not for every title passed while scrolling; one
    that is there already (Ahead) is shown at once. An item without a picture has none (after NONE_SETTLE), and a picture
    is only shown in the window it was made for (WIN, DSPy_LibWin)."""
    WIN = ''
    SETTLE = 0.07  # still there with the next tick
    NONE_SETTLE = 0.25

    def __init__(self, home):
        super().__init__(home)
        self.seen = ''
        self.since = 0.0
        self.win = ''

    def drop(self):
        self.wanted = ''
        self.clear()

    def rest(self, source, win, now):
        if not win:  # another window, a dialog, or the list still loads: nothing to tell
            return
        if win != self.win:  # the last window's picture goes before this one may show its own
            self.drop()
            self.win = win
            self.seen, self.since = source, now
            self.home.setProperty(self.WIN, win)
        elif source != self.seen:
            self.seen, self.since = source, now
        if source == self.wanted:
            return
        rested = now - self.since
        if source:
            if rested >= self.SETTLE or os.path.exists(os.path.join(self.dir, self.name(source))):
                self.update(source)
        elif rested >= self.NONE_SETTLE:
            self.drop()


class LibTile(Resting):
    """The background of the video and music library (with them their queues and the playlist editor), the
    search and the playing song's page (Includes_Views.xml, DS_LibBackground): Home's mirrored tile, of the focused item's fanart, in
    music of the cover, but more blurred, so in files of its own."""
    PROP = 'district.libtile'
    SRC = 'district.libtile.src'
    WIN = 'district.libtile.win'
    WINDOWS = ('videos', 'music', 'search', 'nowplaying')
    FOLDER = 'libtile'
    RADIUS = 64  # Home's is 40

    @classmethod
    def name(cls, source):  # with the radius: another one makes new pictures (Kodi caches them by path too)
        return '%d_%s' % (cls.RADIUS, super().name(source))


class LibBlur(Resting, InfoBlur):
    """The background of the list windows but the library and the search (Includes_Views.xml, DS_PageBackground): the info page's
    blur of the focused item's fanart, but bright ones darker (gain), so in files of its own."""
    PROP = 'district.libblur'
    SRC = 'district.libblur.src'
    WIN = 'district.libblur.win'
    FOLDER = 'libblur'
    FINE = False
    RADIUS = 80  # only the colours are left, no shapes behind the lists
    LIFT = 0     # stays as dark as it was
    CALM = 60    # up to this level (after the info page's darkening) a picture stays as it is
    EXCESS = 0.25  # of what is above it this much is left

    @classmethod
    def name(cls, source):
        return '%d_%d_%s' % (cls.CALM, cls.EXCESS * 100, super().name(source))

    @classmethod
    def gain(cls, level):
        """Dark pictures as on the info page, bright ones close to them: 60 becomes 53, 100 becomes 65, 200 becomes 81."""
        gain = super().gain(level)
        shown = level * gain
        if shown > cls.CALM:
            gain *= (cls.CALM + (shown - cls.CALM) * cls.EXCESS) / shown
        return gain


class Ahead:
    """The backgrounds of the items around the focused one, made while the focus rests on it (REST), so that the next step shows
    its own at once; loading them also brings their fanart into Kodi's picture cache. The items beside it, and the one
    the last step would lead to again (in a grid of posters the one below). In one thread that ends when the focus moves on."""
    REST = 0.3
    ART = ('fanart', 'tvshow.fanart', 'artist.fanart', 'albumartist.fanart')
    COVERS = ('thumb', 'fanart', 'artist.fanart', 'albumartist.fanart')  # as MusicView_BackArt
    FAR = 12  # a longer way is not a step (a jump, another list)

    def __init__(self):
        self.seen = None
        self.since = 0.0
        self.done = True
        self.place = 0
        self.step = 1
        self.thread = None

    def update(self, page, prefix, place, now, covers=False):
        """page: the Ambient of the page on show, None without one; prefix: 'Container(<id>).' of Home's focused list, else
        ''; place: the focused item's in its list; covers: the page shows the items' covers, not their fanart."""
        place = int(place) if place.isdigit() else 0
        if place != self.place:
            step = place - self.place if place and self.place else 1
            self.step, self.place = step if abs(step) <= self.FAR else 1, place
        seen = page, page.wanted if page else '', place
        if seen != self.seen:
            self.seen, self.since, self.done = seen, now, False
            return
        if (self.done or not seen[1] or page.busy or page.broken or now - self.since < self.REST
                or self.thread and self.thread.is_alive()):
            return
        self.done = True
        steps = list(dict.fromkeys((self.step, 1, -1, -self.step)))
        kinds = self.COVERS if covers else self.ART
        found = info_labels(*('%sListItem(%d).Art(%s)' % (prefix, step, art) for step in steps for art in kinds))
        size = len(kinds)
        sources = [next(filter(None, found[i:i + size]), '') for i in range(0, len(found), size)]
        sources = [source for source in dict.fromkeys(sources) if source and source != seen[1]]
        if sources:
            self.thread = threading.Thread(target=self.work, args=(page, seen, sources))
            self.thread.start()

    def work(self, page, seen, sources):
        for source in sources:
            if self.seen != seen:
                return
            page.prepare(source)


class LightLogo(Ambient):
    """A light copy of the clearlogo shown (Includes_Titles.xml, DS_LogoImg*) when that is black or nearly so and could not
    be read on the skin's dark ground: Window(Home).Property(district.logo), of the logo in district.logo.src. Other logos
    stay as they are, and nothing is set for them. Which are dark is remembered (LOGO_CACHE); a new one is looked at once
    the focus rests.

    Also tells Home and the library views when to stop waiting for TMDb Helper's crop of the logo (DS_LogoImg*):
    district.logo.raw is the logo whose crop has not come for RAW_AFTER seconds; that one is shown as it is."""
    PROP = 'district.logo'
    SRC = 'district.logo.src'
    FOLDER = 'logo'
    FINE = False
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
        """Before rest, which takes note of the new source."""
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
        else:  # no logo, or a dialog over the page: all stays, the page still shows the last one behind the dialog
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
        except Exception as exc:  # no PIL, unreadable picture, ...
            log('logo: %s (%s)' % (exc, source), xbmc.LOGWARNING)
            self.failed += 1
            self.broken = self.failed >= 5
            return ''
        self.failed = 0
        self.cache.put(source, dark)
        return path if dark == 'dark' else ''

    @staticmethod
    def lighten(img):
        """Every dark colour of an RGBA picture as light as it was dark, in its hue (HSL lightness l becomes 1 - l: black
        turns white, dark blue light blue); cut to its visible edges, as TMDb Helper does it with the others."""
        from PIL import Image, ImageChops
        r, g, b, alpha = img.split()
        high = ImageChops.lighter(ImageChops.lighter(r, g), b)
        low = ImageChops.darker(ImageChops.darker(r, g), b)
        more = ImageChops.subtract(ImageChops.invert(high), low)  # 255 - high - low, 0 for what is light already
        light = Image.merge('RGBA', [ImageChops.add(c, more) for c in (r, g, b)] + [alpha])
        return light.crop(alpha.point(lambda a: 255 if a > 8 else 0).getbbox())


class Events(xbmc.Monitor):
    """Hands the windows' task requests (NotifyAll(district.run,...)) to district_service.Tasks at once."""

    def __init__(self, tasks=None):
        super().__init__()
        self.tasks = tasks

    def onNotification(self, sender, method, data):
        if sender == RUN_SENDER and self.tasks:
            self.tasks.poll()


def main(tasks=None):
    """tasks: district_service.Tasks, whose requests this loop looks at with every tick."""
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
    """The picture the video info will open with: a random one of the focused item's online fanart (OnlineFanart.known),
    drawn before the dialog opens, all of them once before one comes again, and loaded into Kodi's cache once the focus
    rests. DialogVideoInfo.xml copies it to district.infofanart when it opens and shows that until it closes."""
    PROP = 'district.infofanart.next'
    ID = 'district.infofanart.next.id'        # whose it is: tmdb id (a season's or an episode's that of its show),
    SHOW = 'district.infofanart.next.show'    # the show's library id,
    LABEL = 'district.infofanart.next.label'  # and the item's label, for items without a tmdb id in Kodi
    LOAD_AFTER = 1.0

    def __init__(self, home):
        self.home = home
        self.decks = {}   # key: its pictures still to come
        self.last = {}    # key: the picture its info showed last
        self.busy = False
        self.clear()

    def clear(self):
        self.ident = None
        self.picture = self.loaded = ''
        for prop in (self.PROP, self.ID, self.SHOW, self.LABEL):
            self.home.clearProperty(prop)

    def update(self, online, label, info_open, rested):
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
                pass  # another episode of the show: the drawn picture is still unseen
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
            threading.Thread(target=self.load, args=(self.picture,)).start()

    def draw(self, key, pictures, on_home):
        if len(self.decks) > KNOWN_MAX:
            self.decks.clear()
            self.last.clear()
        deck = [p for p in self.decks.get(key, ()) if p in pictures] or list(pictures)
        random.shuffle(deck)
        # never the last one again, and rather not the one on Home right now
        fresh = [p for p in deck if p != self.last.get(key)] or deck
        picture = next((p for p in fresh if p != on_home), fresh[0])
        deck.remove(picture)
        self.decks[key] = deck
        return picture

    def load(self, picture):
        try:
            open_image(picture)
        except Exception as exc:  # the dialog loads it itself then
            log('info fanart not preloaded: %s' % exc)
        finally:
            self.busy = False


PERSON_BLUR = 'district.personblur'
PERSON_PICTURES = 12     # so many of a person's best known films and shows
PERSON_ENOUGH = 3        # with fewer leading parts than this, smaller ones count too
IMAGE_URL = 'https://image.tmdb.org/t/p/w1280'
NOT_FILMS = {99, 10763, 10764, 10767}  # TMDb genres: documentary, news, reality, talk


def known_for(credits, department=''):
    """The backdrops of what a person is best known for (the most votes on TMDb), best known first, as {picture: its title,
    'movie/<id>' or 'tv/<id>'}. credits: TMDb's
    person/<id>/combined_credits. Leading parts in films and shows (or, for a director, a writer ..., the work of that
    department); no documentaries, talk shows or appearances as oneself. Small parts only when there is little else."""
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
    """The picture behind a person page: a random one of the films and shows they are best known for (known_for, one TMDb
    request per person), drawn once per opening, in Window(Home).Property(district.personfanart) until the dialog closes
    (DialogVideoInfo.xml clears it). All of a person's pictures come once before one comes again. Without an answer
    from TMDb: the fanart of the page's film row, as soon as that has loaded."""
    PROP = 'district.personfanart'
    IDENT = window_labels('district.origin.tmdb_id') + ('ListItem.Property(department)',)
    ROW = tuple('Container(9480).ListItemAbsolute(%d).%s' % (i, part) for i in range(20)
                for part in ('Art(fanart)', 'DBType', 'UniqueID(tmdb)'))
    SETTLE = 0.3      # the page (without TMDb: the row) stands still this long
    STALE_MAX = 3.0   # how long the last person's pictures are taken for a row not refreshed yet
    API_WAIT = 5.0    # how long TMDb's answer is awaited

    def __init__(self, home):
        self.home = home
        self.since = None
        self.read = None   # (person, pictures) last drawn from the row
        self.known = {}    # person: their pictures {picture: title}; None while TMDb is asked, {} without an answer
        self.decks = {}
        self.last = {}

    def update(self, state, now):
        """state ($VAR[DSPy_PersonArtWait]): 'open' while a person page is open and has no picture yet, 'rows' when its film
        row has loaded as well, else ''."""
        if not state:
            if self.since is not None:
                self.since = None
                self.known = {person: pictures for person, pictures in self.known.items() if pictures != {}}  # ask again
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
    """The playing video's Dolby Vision enhancement layer, '7FEL' or '7MEL', for the Video OSD's badge
    (Window(Home).Property(district.player.dv), $EXP[DSOSD_DvFEL] / $EXP[DSOSD_DvMEL]): during playback Kodi reports the
    profile alone (VideoPlayer.HdrDetail: 7), its library knows the layer as well. Read once per video."""
    PROP = 'district.player.dv'
    TRIES = (0.0, 2.0, 5.0)  # seconds after the start: the playing item may not have its details at once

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
        """hdrdetail of the playing item's video stream ('' without one), None while it has no stream details."""
        try:
            playing = rpc('Player.GetItem', {'playerid': 1, 'properties': ['streamdetails']})
            return playing['item']['streamdetails']['video'][0].get('hdrdetail', '').upper()
        except (KeyError, IndexError, TypeError, AttributeError):
            return None


def day_minutes(text):
    """'8:38', '08:38' or '8:38 AM' as minutes since midnight, None for anything else."""
    found = re.match(r'\s*(\d{1,2})[:.](\d{2})(?:[:.]\d{2})?\s*([AaPp])?', text)
    if not found:
        return None
    hour, minute, half = int(found.group(1)), int(found.group(2)), (found.group(3) or '').lower()
    if half:
        hour = hour % 12 + (12 if half == 'p' else 0)
    return hour * 60 + minute


class SunBar:
    """The weather page's bar from sunrise to sunset: how much of the day is over, 1-100, in Window(Home).Property(
    district.weather.sun); empty at night. By this computer's clock."""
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
    next_info = NextInfoFanart(home)
    ambient = Ambient(home)
    info_blur = InfoBlur(home)
    info_tile = InfoTile(home)
    person_tile = PersonTile(home)
    lib_blur = LibBlur(home)
    lib_tile = LibTile(home)
    ahead = Ahead()
    light_logo = LightLogo(home)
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
    last_widget = last_info = ''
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
        film_labels = film.labels(last_widget, last_info)
        values = info_labels(*(HOME_LABELS + RUN_LABELS + extra + film_labels))
        run_token, info_open, widget, idle, ambient_art, info_art, lib_art, lib_win, place, logo, person_wait, nav_rest, \
            nav_loaded, recheck = values[:len(HOME_LABELS)]
        nav.rest(nav_rest)
        nav_fade.update(nav_loaded, now)
        ambient.update(ambient_art)
        layer.update(now)
        person_art = home.getProperty(PersonFanart.PROP)  # set: a person page is open, with a tile of its own
        info_tile.follow('' if person_art else info_art, info_open)
        person_tile.follow(info_art if person_art else '', person_art)
        info_blur.follow(info_art, info_open)
        in_library = lib_win in LibTile.WINDOWS
        lib_blur.rest('' if in_library else lib_art, lib_win, now)
        lib_tile.rest(lib_art if in_library else '', lib_win, now)
        if lib_win:
            page, page_art = values[TICK_BASE + len(extra) + 1:TICK_BASE + len(extra) + 3]  # film.labels(): TITLE_LABELS
            ahead.update(lib_tile if in_library else lib_blur, '', place, now, page == 'cover' and page_art == lib_art)
        else:  # Home, unless its pictures are the random ones of Cycle fanart
            on_show = ambient if ambient_art and widget.isdigit() and not cycle_on else None
            ahead.update(on_show, 'Container(%s).' % widget, '', now)
        light_logo.rest(logo, now)
        if (person_art and info_art and home.getProperty(InfoBlur.SRC) == info_art
                and home.getProperty(PERSON_BLUR) != person_art):
            home.setProperty(PERSON_BLUR, person_art)  # the blur is one of this page now, not the last title's
        person.update(person_wait, now)
        # Home behind the info dialog keeps its picture; nor is the tick used that read the wrong list (dialog just closed,
        # Home just opened)
        on_home = widget.isdigit()
        if on_home and not was_home:  # back from the settings: other names in the menu bar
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
        # the film colour, with the labels read this tick
        film_busy = film.update(values[TICK_BASE + len(extra):], now)
        if cycle_on and extra:
            fanart = values[TICK_BASE:TICK_BASE + len(extra)]
            key = fanart[-6:]
            # Home's item reads as nothing while a menu or dialog is open over it (Kodi looks for the list in the dialog), or
            # while its list loads again: it keeps its pictures
            gone = on_home and not info_open and not (fanart[-6] or fanart[-5] or fanart[-1])
            if not gone:
                if key != last_key:
                    last_key, moved = key, now
                if settled:
                    online.update(fanart[:-8], fanart[-6], fanart[-5], fanart[-4], bool(fanart[-3] or fanart[-2]), now, on_home,
                                  not (fanart[-8] or fanart[-7]))
                next_info.update(online, fanart[-1], info_open, now - moved)
            wait = TICK if now - moved < IDLE_AFTER else (REST_TICK if idle == '1' else IDLE_TICK)
        else:
            wait = REST_TICK
        if film_busy:
            wait = district_filmcolour.FRAME
        elif wait == REST_TICK and idle != '1':
            wait = IDLE_TICK  # a new focus is coloured quickly
        if ambient_art or info_art or lib_win:  # a page with a blurred background
            wait = min(wait, IDLE_TICK if idle == '1' else TICK)
        if light_logo.waiting:
            wait = min(wait, IDLE_TICK)  # the raw logo comes in time
        if nav_fade.waiting:
            wait = min(wait, TICK)  # the menu bar's fades follow each other evenly
        if monitor.waitForAbort(wait):
            break
    ahead.seen = None  # its thread ends
    quitting = home.getProperty(TOKEN) == token  # no newer run took over (Kodi quits)
    film.close(quitting)
    if quitting:
        online.clear()
        next_info.clear()


if __name__ == '__main__':  # started on its own, it is the one instance all the same
    import district_service
    district_service.main()
