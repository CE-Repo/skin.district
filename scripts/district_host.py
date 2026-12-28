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
REV = '157'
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
# poll fast while the focus moves, slower when it rests, slowest without Cycle fanart; on a page with the film colour
# fast as long as keys are pressed (a new item is to get its own at once), never slowest
TICK = 0.1
IDLE_AFTER = 3.0
IDLE_TICK = 0.25
REST_TICK = 0.5
# Cycle fanart on: read every SLOW_EVERY seconds
CYCLE_LABEL = '$VAR[DSPy_FanartCycle]'
SLOW_EVERY = 5.0
# a page with the film colour is up
FILM_PAGE_LABEL = '$VAR[DSPy_FilmPage]'
# the clearlogo shown now, as it is (LightLogo)
SHOWN_LOGO_LABEL = '$VAR[DSPy_ShownLogo]'
# the picture whose colours are the background (BackgroundBlur)
BLUR_LABEL = '$VAR[DSPy_BlurArt]'
# Skin settings > Spotlight > Blur
BLUR_LEVEL_LABEL = 'Skin.String(district.blurbg.blur)'
# a person page waits for its picture (PersonFanart)
PERSON_WAIT_LABEL = '$VAR[DSPy_PersonArtWait]'
HOME_LABELS = (window_labels(TOKEN, INFO_OPEN, WIDGET) + ('$VAR[DSPy_Idle15]', FILM_PAGE_LABEL, SHOWN_LOGO_LABEL,
                                                          BLUR_LEVEL_LABEL, BLUR_LABEL, PERSON_WAIT_LABEL, district_nav.REST_LABEL,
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
            # a new item (or back on an earlier one). As with TMDb Helper's cycle: the picture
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


class MadePicture:
    """A picture made of another one (tile, in the subclass), kept as a file (dir) and shown as Window(Home).Property(PROP); SRC = the
    picture it is of. Made in a thread of its own; needs PIL (script.module.pil), without it nothing is set. After a skin update or
    reload a new instance starts in a fresh Python interpreter, and there PIL can fail until Kodi restarts (a C extension loaded
    once per process); then this stays out of the way for the rest of the session (broken)."""
    KEEP = 300  # pictures kept in the cache
    WORKERS = 3  # tiles made at once: one whose picture Kodi has to load first does not keep the next item waiting

    def __init__(self, home):
        self.home = home
        self.wanted = ''
        self.shown = ''      # the picture the properties are about
        self.making = set()  # the pictures whose tile is being made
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
            self.home.clearProperty(self.SRC)

    def show(self, source, path):
        """The tile of the wanted picture; '': none could be made, the last one goes."""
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
        elif self.broken:  # no PIL here: only those made before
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
    """A light copy of the clearlogo shown (Includes_Titles.xml, DS_LogoImg*) when that is black or nearly so and could not
    be read on the skin's dark ground: Window(Home).Property(district.logo), of the logo in district.logo.src. Other logos
    stay as they are, and nothing is set for them. Which are dark is remembered (LOGO_CACHE); a new one is looked at once
    the focus rests.

    Also tells Home and the library views when to stop waiting for TMDb Helper's crop of the logo (DS_LogoImg*):
    district.logo.raw is the logo whose crop has not come for RAW_AFTER seconds; that one is shown as it is."""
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


class BackgroundBlur(MadePicture):
    """The picture of the blurred background (Includes_BlurBackground.xml, Image_Background): as TMDb Helper's blur
    (480 px, a 2 x 2 tile with the picture top right, mirrored to the left and down), but of
    exactly the picture District shows ($VAR[DSPy_BlurArt]), the online fanart of OnlineFanart and an episode's still
    included. Window(Home).Property(district.blurbg) = the file without TILED, which the skin adds.
    The last one stays until the next is there; without PIL the skin takes TMDb Helper's.

    district.blurbg.tone = the cards of the video library over it (DS_SurfaceCard), AARRGGBB: glass in the hue of the picture
    (card_tone), eased from one picture's to the next."""
    PROP = 'district.blurbg'
    SRC = 'district.blurbg.src'
    FOLDER = 'blur'
    EXT = '.jpg'
    TILED = '-tiled.jpg'
    SIZE = 480
    RADIUS = {'': 60, 'medium': 90, 'high': 130}  # Skin.String(district.blurbg.blur), '' = low
    SCALE = 4       # blurred at a quarter of the size, then scaled up
    SETTLE = 0.15   # not for every item the focus only passes
    TONE_FADE = 0.4      # as the picture (background_fadetime)
    TINT = 0x68 / 255    # how bright the library shows the picture (BlurBg_Library)
    CARD = 0x66 / 255    # the opacity of the cards
    # lighter than the picture up to a mean brightness of DARK, or of MIXED if it has places darker than DEEP, else a little darker, by so much:
    DARK, MIXED, DEEP = 46, 55, 26
    LIFT, DROP, DROP_MORE = 16, 5, 0.1
    CLEAR = 16           # lighter cards: their colour at least so far from the lightest places

    def __init__(self, home):
        self.tones = {}      # {picture: the tone of its cards}
        self.toned = ''
        self.fader = district_filmcolour.Fader(home, self.PROP + '.', self.TONE_FADE)
        super().__init__(home)
        # Kodi shows pictures under special://temp as they are; of others it makes a smaller copy, with visible blocks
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
            source, self.wanted, self.shown, self.toned = self.wanted, '', '', ''
            self.tones.clear()
        self.update(source)

    def show(self, source, path):
        with self.lock:
            if path and path != os.path.join(self.dir, self.name(source)):
                return  # made at the level before; finish has it made again
            super().show(source, path[:-len(self.TILED)])

    def rest(self, source, now):
        """source: '' while there is no picture or a dialog lies over the page: the last one stays."""
        if source and source != self.seen:
            self.seen, self.since = source, now
        if source and (now - self.since >= self.SETTLE or os.path.exists(os.path.join(self.dir, self.name(source)))):
            self.update(source)

    def fade(self):
        """The tone of the picture on show; in the loop, as the pictures come from threads. True while it changes."""
        source = self.shown
        if source and source != self.toned:
            self.toned = source
            tone = self.tones.get(source) or self.read_tone(source)
            if tone:
                self.fader.go({'tone': tone})
            else:
                self.fader.clear()
        self.fader.step()
        return self.fader.busy

    def read_tone(self, source):
        """Of a picture blurred in an earlier session."""
        try:
            from PIL import Image
            with Image.open(os.path.join(self.dir, self.name(source))) as img:
                img.draft('RGB', (self.SIZE // self.SCALE, self.SIZE // self.SCALE))
                return self.keep_tone(source, img.crop((img.width // 2, 0, img.width, img.height // 2)))  # mirror
        except Exception as exc:  # no PIL, or the file is gone
            log('card tone: %s' % exc)
            return ''

    def keep_tone(self, source, img):
        from PIL import Image, ImageChops
        if len(self.tones) > 1000:
            self.tones.clear()
        img = img.convert('RGB')
        red, green, blue = img.split()
        bright = ImageChops.add(img.convert('L'), ImageChops.lighter(ImageChops.lighter(red, green), blue), 2).histogram()
        low, high = (self.share(bright, part) for part in (0.05, 0.95))
        self.tones[source] = tone = self.card_tone(img.resize((1, 1), Image.BOX).getpixel((0, 0)), low, high)
        return tone

    @staticmethod
    def share(histogram, part):
        """The brightness that this part of the picture stays below."""
        left = sum(histogram) * part
        for value, count in enumerate(histogram):
            left -= count
            if left <= 0:
                break
        return value

    @classmethod
    def card_tone(cls, mean, low, high):
        """The colour of cards that are see-through over a picture with this mean colour and these darkest and lightest places:
        in its hue, so that they look like glass and not like a grey sheet. Where the picture is as bright as this colour, only the
        edge of the card is to be seen (DS_Card): lighter cards are lighter than all of the picture."""
        page = [c * cls.TINT for c in mean]
        low, high = low * cls.TINT, high * cls.TINT
        bright = (sum(c * w for c, w in zip(page, (0.299, 0.587, 0.114))) + max(page)) / 2
        if bright <= cls.DARK or bright <= cls.MIXED and low < cls.DEEP:
            card = max(bright + cls.LIFT / cls.CARD, high + cls.CLEAR)
        else:
            card = bright - (cls.DROP + cls.DROP_MORE * (bright - cls.DARK)) / cls.CARD
        hue = min(1.0, bright / 10)  # nearly black: its hue is chance
        rgb = [card * (1 - hue) + hue * c * card / max(bright, 1) for c in page]
        return '%02x%02x%02x%02x' % tuple(max(0, min(255, round(c))) for c in [cls.CARD * 255] + rgb)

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
            self.keep_tone(source, img)
            img = img.resize((img.width * self.SCALE, img.height * self.SCALE), Image.BILINEAR)
            os.makedirs(self.dir, exist_ok=True)
            temp = '%s.%d.tmp' % (path, threading.get_ident())
            self.mirror(img).save(temp, 'JPEG', quality=90)
            os.replace(temp, path)
            self.prune()
            return path
        except Exception as exc:  # no PIL, unreadable picture, ...
            log('blur: %s (%s)' % (exc, source), xbmc.LOGWARNING)
            self.failed += 1
            self.broken = self.failed >= 5
            return ''

    @staticmethod
    def mirror(img):
        """The picture top right; below it upside down; left of both their mirror images, twice as wide and cut off at half."""
        from PIL import Image
        w, h = img.size
        tile = Image.new('RGB', (w * 2, h * 2))
        left = img.transpose(Image.FLIP_LEFT_RIGHT).resize((w * 2, h), Image.BILINEAR).crop((w, 0, w * 2, h))
        for part, x in ((img, w), (left, 0)):
            tile.paste(part, (x, 0))
            tile.paste(part.transpose(Image.FLIP_TOP_BOTTOM), (x, h))
        return tile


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
    drawn before the dialog opens, all of them once before one comes again, and loaded into Kodi's cache and blurred
    (blur, BackgroundBlur) once the focus rests. DialogVideoInfo.xml copies it to district.infofanart when it opens and shows that until it closes."""
    PROP = 'district.infofanart.next'
    ID = 'district.infofanart.next.id'        # whose it is: tmdb id (a season's or an episode's that of its show),
    SHOW = 'district.infofanart.next.show'    # the show's library id,
    LABEL = 'district.infofanart.next.label'  # and the item's label, for items without a tmdb id in Kodi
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
            self.blur.prepare(picture)
        except Exception as exc:  # the dialog loads it itself then
            log('info fanart not preloaded: %s' % exc)
        finally:
            self.busy = False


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
        run_token, info_open, widget, idle, film_page, logo, blur_level, blur_art, person_wait, nav_rest, \
            nav_loaded, recheck = values[:len(HOME_LABELS)]
        nav.rest(nav_rest)
        nav_fade.update(nav_loaded, now)
        layer.update(now)
        light_logo.rest(logo, now)
        blur.level(blur_level)
        blur.rest(blur_art, now)
        blur_fades = blur.fade()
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
        if film_busy or blur_fades:
            wait = district_filmcolour.FRAME
        elif wait == REST_TICK and idle != '1':
            wait = IDLE_TICK  # a new focus is coloured quickly
        if film_page:
            wait = min(wait, IDLE_TICK if idle == '1' else TICK)
        if blur.busy or blur.seen != blur.wanted:
            wait = min(wait, TICK)  # the colours come soon after the picture
        if light_logo.waiting:
            wait = min(wait, IDLE_TICK)  # the raw logo comes in time
        if nav_fade.waiting:
            wait = min(wait, TICK)  # the menu bar's fades follow each other evenly
        if monitor.waitForAbort(wait):
            break
    quitting = home.getProperty(TOKEN) == token  # no newer run took over (Kodi quits)
    film.close(quitting)
    if quitting:
        online.clear()
        next_info.clear()


if __name__ == '__main__':  # started on its own, it is the one instance all the same
    import district_service
    district_service.main()
