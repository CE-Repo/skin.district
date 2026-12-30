"""Helpers shared by District's scripts (imported, never run).

info_labels
    Several info labels from one xbmc.getInfoLabel call. Every getInfoLabel / getProperty takes Kodi's
    GUI lock and so competes with drawing; one call with all labels as $INFO[...] parts takes it once
    instead of once per label. Window properties are read the same way: Window(Home).Property(name).

open_image
    An artwork path read through Kodi's texture cache as a PIL image (as TMDb Helper does).

RowStarts
    Keeps the rows of the info dialog and the Video OSD on their first item while they load.

read_items / write_items
    The JSON cache files ({'v': version, 'items': {...}}) of the colour and ratings caches.

rpc, loc, builtin, batch, skin_string
    Kodi's JSON-RPC, a string of the skin or of Kodi, a built-in function (waits until it is done), several of them at once, a skin setting.

HOME, TMDBH, logger
    What every script needs: Window(Home)'s id, the condition "TMDb Helper there and not switched off"
    ($EXP[DS_TMDbH]) and a log function with the script's name.

The scripts import this after putting the skin's scripts folder on sys.path themselves (Kodi does not
always add it).
"""
import contextlib
import io
import json
import os
import threading
from urllib.parse import quote

import xbmc
import xbmcgui
import xbmcvfs

HOME = 10000
# TMDb Helper there and not switched off in Skin settings > Search & online (as $EXP[DS_TMDbH] in Includes_District.xml)
TMDBH = 'System.AddonIsEnabled(plugin.video.themoviedb.helper) + !Skin.HasSetting(district.tmdbh.off)'

# between the values of one info_labels call: a control character no title, path or rating holds
SEP = '\x1f'


def logger(name):
    """A log(msg, level) function that puts the script's name in front."""
    def log(msg, level=xbmc.LOGDEBUG):
        xbmc.log('%s: %s' % (name, msg), level)
    return log


def rpc(method, params=None):
    """The result of a JSON-RPC call, {} when it failed or is empty."""
    query = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps(query))).get('result') or {}
    except (ValueError, AttributeError):
        return {}


def loc(num):
    return xbmc.getLocalizedString(num)


_batch = 0


def builtin(cmd):
    xbmc.executebuiltin(cmd, not _batch)


@contextlib.contextmanager
def batch():
    """Built-in functions queued instead of one per picture: Kodi runs them together, so nothing half set (the skin's grey) is seen.
    What they set can be read only after the block, which waits for them."""
    global _batch
    _batch += 1
    try:
        yield
    finally:
        _batch -= 1
        if not _batch:
            xbmc.executebuiltin('ClearProperty(district.batch,home)', True)


PICK_DEFAULT = 'default'  # pick_colour: the button for the defaults


def pick_colour(prefix, *args, **kwargs):
    """Kodi's colour picker. prefix: the skin settings of the colour (district.<...>); the dialog shows the slider for its transparency
    by it, if it has one, and a preview (DialogColorPicker.xml, Dlg_PickSliders, Dlg_PickPreview). Empty: cancelled; PICK_DEFAULT:
    colour and transparency back to their defaults."""
    home = xbmcgui.Window(10000)
    name = prefix[len('district.'):].rstrip('.')
    home.setProperty('district.pick', name)
    for part, value in zip(('set', 'kind'), name.partition('.')[::2]):  # own.btn: own and btn, a background: only its name
        home.setProperty('district.pick.' + part, value)
    home.clearProperty('district.pick.default')
    try:
        chosen = xbmcgui.Dialog().colorpicker(*args, **kwargs)
        return PICK_DEFAULT if home.getProperty('district.pick.default') else chosen
    finally:
        home.clearProperty('district.pick.default')
        for part in ('', '.set', '.kind'):
            home.clearProperty('district.pick' + part)


def skin_string(name):
    return xbmc.getInfoLabel('Skin.String(%s)' % name)


_home = None


def wait_for_skin():
    """Waits while Kodi loads the skin (ReloadSkin). To be called right before a label with $VAR[...] is read.

    getInfoLabel looks a variable up in the skin's includes without taking Kodi's GUI lock. LoadSkin fills those
    same tables under the lock, so a loop reading one meanwhile damaged Kodi's memory: "$VAR[...] is not defined"
    in the log, and a crash moments later. getProperty takes the lock and so returns only when the skin is there.
    A load that starts right after it unloads the old skin first, which takes longer than the label read."""
    global _home
    if _home is None:
        _home = xbmcgui.Window(HOME)
    _home.getProperty('district.host.token')


# Kodi sorts the parts of a condition while it evaluates it, without a lock: two threads at the same $VAR[...] crashed it.
# So the threads of the host take turns; for the interface's own thread the conditions differ in their wording (see
# "Conditions of the Python loops" in Includes_District.xml)
_turn = threading.Lock()


def info_label(label):
    """One info label that is or may hold a skin variable ($VAR[...]). The only way to read one."""
    wait_for_skin()
    with _turn:
        return xbmc.getInfoLabel(label)


def info_labels(*labels):
    """The values of the given info labels, in their order, from one getInfoLabel call.

    The labels are plain info labels (e.g. ListItem.Art(poster), Window(Home).Property(name)), with no
    commas or square brackets, which $INFO[...] would read as its own syntax; or a skin variable as
    $VAR[name], taken as it is. A condition is read this way through a variable that holds 1 while it is
    true (the DSPy_* variables in Includes_District.xml), so it costs no getCondVisibility call of its own."""
    if not labels:
        return []
    read = info_label if any(label.startswith('$') for label in labels) else xbmc.getInfoLabel
    values = read(SEP.join(label if label.startswith('$') else '$INFO[%s]' % label for label in labels)).split(SEP)
    if len(values) != len(labels):  # a value held the separator itself: read them one by one
        values = [info_label(label) for label in labels]
    return values


def flag(name):
    """A condition of the scripts (a DSPy_* variable, see info_labels) on its own: True while it holds."""
    return info_label('$VAR[%s]' % name) == '1'


def window_labels(*names):
    """Info labels of Window(Home) properties, for info_labels()."""
    return tuple('Window(Home).Property(%s)' % name for name in names)


def first_label(*labels):
    """The first of the given info labels that is set ('' when none is), from one getInfoLabel call."""
    for value in info_labels(*labels):
        if value:
            return value
    return ''


class RowStarts:
    """Keeps the rows of a window on their first item until the user moves in them.

    A list keeps its position when its content changes: a row would start where the user left it at the last
    title, and one filled from several sources (Regie & Crew: a TMDb Helper call per department) moves along
    with its item when a source further up answers later (from the first writer to place 20). labels: what the
    caller reads with its tick (info_labels), three per row still looked after; tick() takes their values, while
    the window is on top. Built-in functions only: xbmcgui's getControl().selectItem() crashed Kodi 22."""

    def __init__(self, rows=()):
        self.rows = dict.fromkeys(rows)  # list id: (number of items, label of the item) when last looked at
        self._name()

    def _name(self):
        self.labels = tuple('Container(%d).%s' % (row, name) for row in self.rows
                            for name in ('CurrentItem', 'NumItems', 'ListItem.Label'))

    def tick(self, values, focused):
        """values: of the labels, focused: the id of the focused control, as a text."""
        for i, row in enumerate(list(self.rows)):
            position, count, label = values[3 * i:3 * i + 3]
            before = self.rows[row]
            if position.isdigit() and int(position) > 1:
                # the user: only in the focused row, not while it was still empty, and not when the content has
                # changed around the same item
                if (str(row) == focused and before and before[0] not in ('', '0')
                        and (label != before[1] or count == before[0])):
                    del self.rows[row]
                    self._name()
                    continue
                if str(row) == focused:
                    xbmc.executebuiltin('SetFocus(%d,0,absolute)' % row)
                else:  # without taking the focus
                    xbmc.executebuiltin('Control.Move(%d,%d)' % (row, 1 - int(position)))
            self.rows[row] = (count, label)


def open_image(path):
    """Read an artwork path through Kodi's texture cache (as TMDb Helper does) as a PIL image."""
    from PIL import Image
    if not path.startswith('image://'):
        path = 'image://%s/' % quote(path, safe='')
    with xbmcvfs.File(path, 'rb') as handle:
        data = handle.readBytes()
    return Image.open(io.BytesIO(bytes(data)))


def read_items(path, version):
    """The items of a JSON cache file, {} when it is missing, unreadable or of another version."""
    try:
        with open(path, encoding='utf-8') as handle:
            raw = json.load(handle)
        items = raw.get('items') if raw.get('v') == version else None
        return items if isinstance(items, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def write_items(path, version, items):
    """Write a JSON cache file in one step (a temporary file replaces it). Raises OSError."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump({'v': version, 'items': items}, handle, separators=(',', ':'))
    os.replace(tmp, path)
