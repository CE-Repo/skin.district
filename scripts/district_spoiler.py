"""Spoiler protection for unwatched episodes, two skin settings in one row: district.spoiler hides the plot,
district.spoiler.img the picture.

The plot: Kodi's own setting (videolibrary.showunwatchedplots) hides it everywhere, in lists, on Home and on the info
page. RunScript(special://skin/scripts/district_spoiler.py) sets its options for the episodes' plot and picture to go with
the two skin settings; its other option stays as it is.

The picture: Kodi has no blur, so Stills makes a blurred copy of the still of each episode of the folder opened in the
video library (a thread of its own; needs PIL), addon_data/skin.district/spoiler/<library id>.jpg, which the skin shows by its
name (VidView_SpoilerArt) once Window(Home).Property(district.spoiler.ready) is set. Until then, and without PIL, the show's
fanart stands there: the still itself is never shown.
"""
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import xbmc
import xbmcvfs

# the skin's scripts folder, for the helper module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import rpc  # noqa: E402

SETTING = 'videolibrary.showunwatchedplots'
PLOT, STILL = 1, 2  # its options "episode plot" and "episode thumb" (0: film plot)
FOLDER = 'special://profile/addon_data/skin.district/spoiler/'
READY = 'district.spoiler.ready'
FIRST = 8       # shown as soon as this many are there; the others follow
SIZE = (300, 169)


def wanted():
    return tuple(xbmc.getCondVisibility('Skin.HasSetting(%s)' % name) for name in ('district.spoiler', 'district.spoiler.img'))


def protect(plot, still):
    shown = rpc('Settings.GetSettingValue', {'setting': SETTING}).get('value')
    if isinstance(shown, list):
        value = [option for option in shown if option not in (PLOT, STILL)]
        value += [option for option, hidden in ((PLOT, plot), (STILL, still)) if not hidden]
        rpc('Settings.SetSettingValue', {'setting': SETTING, 'value': value})


def follow():
    """Kodi's setting as the skin's say, also when they change meanwhile (the row moved on)"""
    done = None
    while done != wanted():
        done = wanted()
        protect(*done)


class Stills:
    """check() from the video library's loop whenever the focus rests."""

    def __init__(self, home, open_image, log):
        self.home = home
        self.open_image = open_image
        self.log = log
        self.dir = xbmcvfs.translatePath(FOLDER)
        self.done = None    # the folder looked at last

    def check(self):
        if not xbmc.getCondVisibility('Skin.HasSetting(district.spoiler.img) + Container.Content(episodes)'):
            self.done = None
            return
        folder = xbmc.getInfoLabel('Container.FolderPath')
        if folder == self.done:
            return
        self.done = folder
        if folder.startswith('videodb://'):
            threading.Thread(target=self.work, args=(folder,)).start()

    def work(self, folder):
        files = rpc('Files.GetDirectory', {'directory': folder, 'media': 'video', 'properties': ['art']}).get('files') or []
        todo = []
        for item in files:
            still = (item.get('art') or {}).get('thumb')
            path = os.path.join(self.dir, '%s.jpg' % item.get('id'))
            if item.get('type') == 'episode' and item.get('id') and still and not os.path.exists(path):
                todo.append((still, path))
        if not todo:
            self.home.setProperty(READY, '1')
            return
        self.home.clearProperty(READY)  # Kodi does not try a missing picture again until its path changes
        os.makedirs(self.dir, exist_ok=True)
        with ThreadPoolExecutor(4) as pool:
            for start in range(0, len(todo), FIRST):
                if folder != self.done:  # another folder was opened: it looks after the property now
                    return
                made = list(pool.map(self.blur, todo[start:start + FIRST]))
                if folder != self.done:
                    return
                if not any(made):  # no PIL, or no connection: the fanart stays
                    self.done = None if start else folder
                    return
                self.home.clearProperty(READY)
                xbmc.sleep(60)
                self.home.setProperty(READY, '1')

    def blur(self, job):
        still, path = job
        try:
            from PIL import Image, ImageFilter
            # TMDb's small copy is enough
            still = re.sub(r'(image\.tmdb\.org(?:/|%2f)t(?:/|%2f)p(?:/|%2f))original', r'\1w300', still, flags=re.I)
            img = self.open_image(still)
            img.draft('RGB', SIZE)
            img = img.convert('RGB').resize((SIZE[0] // 5, SIZE[1] // 5), Image.BILINEAR)
            img = img.filter(ImageFilter.GaussianBlur(3)).resize(SIZE, Image.BICUBIC).point(lambda value: int(value * 0.8))
            temp = '%s.%d.tmp' % (path, threading.get_ident())
            img.save(temp, 'JPEG', quality=85)
            os.replace(temp, path)
            return True
        except Exception as exc:  # no PIL, unreadable picture, ...
            self.log('spoiler: %s (%s)' % (exc, still), xbmc.LOGWARNING)
            return False


if __name__ == '__main__':
    follow()
