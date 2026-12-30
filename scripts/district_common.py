"""Helpers shared by the scripts (imported, never run)."""
import contextlib
import io
import json
import os
import re
import threading
from urllib.parse import quote

import xbmc
import xbmcgui
import xbmcvfs

HOME = 10000
# as $EXP[DS_TMDbH] in Includes_District.xml
TMDBH = 'System.AddonIsEnabled(plugin.video.themoviedb.helper) + !Skin.HasSetting(district.tmdbh.off)'

# a character no title, path or rating contains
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
    """Built-in functions run together, so nothing half set is seen. What they set can be read only after the block."""
    global _batch
    _batch += 1
    try:
        yield
    finally:
        _batch -= 1
        if not _batch:
            xbmc.executebuiltin('ClearProperty(district.batch,home)', True)


PICK_DEFAULT = 'default'  # the button for the defaults


def pick_colour(prefix, *args, **kwargs):
    """Kodi's colour picker. prefix: the skin settings of the colour, for its transparency and preview
    (DialogColorPicker.xml). Returns '' when cancelled, PICK_DEFAULT for the defaults."""
    home = xbmcgui.Window(HOME)
    name = prefix[len('district.'):].rstrip('.')
    home.setProperty('district.pick', name)
    for part, value in zip(('set', 'kind'), name.partition('.')[::2]):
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
    """Waits while Kodi loads the skin; to be called right before a $VAR[...] is read.

    Kodi looks a variable up without its GUI lock, but fills the same tables under it: reading one meanwhile crashed
    Kodi. getProperty takes the lock, so it returns only when the skin is there."""
    global _home
    if _home is None:
        _home = xbmcgui.Window(HOME)
    _home.getProperty('district.host.token')


# two threads evaluating the same condition at once crash Kodi, so the threads take turns (see "Conditions for the
# Python loops" in Includes_District.xml)
_turn = threading.Lock()


def info_label(label):
    """One info label with a skin variable ($VAR[...]): the only safe way to read it."""
    wait_for_skin()
    with _turn:
        return xbmc.getInfoLabel(label)


def info_labels(*labels):
    """The values of several info labels from one getInfoLabel call, as each call takes Kodi's GUI lock. No commas or
    square brackets in a label, except $VAR[name]. Conditions are read through the DSPy_* variables of
    Includes_District.xml, which hold 1 while true."""
    if not labels:
        return []
    read = info_label if any(label.startswith('$') for label in labels) else xbmc.getInfoLabel
    values = read(SEP.join(label if label.startswith('$') else '$INFO[%s]' % label for label in labels)).split(SEP)
    if len(values) != len(labels):  # a value contained the separator: read them one by one
        values = [info_label(label) for label in labels]
    return values


class Labels:
    """The info labels a loop reads with every tick, as one skin variable (Includes_PythonLabels.xml, made by
    district_labelsgen.py): Kodi takes its text apart only once, that of info_labels() with every call.

    The variable starts with the key of its labels. With another one (not made again after a change, or another skin
    is loaded) they are read by info_labels()."""
    SEP = '\ue01f'  # SEP is not allowed in XML; no text contains this one either
    made = []

    def __init__(self, name, labels):
        self.name = name
        self.labels = tuple(labels)
        self.key = ''  # made with the first use
        self.stale = False
        self.made.append(self)

    def make_key(self):
        import zlib  # here, as most scripts only import a module with Labels
        self.key = '%08x' % zlib.crc32(SEP.join(self.labels).encode('utf-8'))
        return self.key

    def text(self):
        """The value of the variable."""
        return self.SEP.join((self.make_key(),) + tuple(label if label.startswith('$') else '$INFO[%s]' % label
                                                 for label in self.labels))

    def read(self):
        """The values of the labels, in their order."""
        key, *values = info_label('$VAR[%s]' % self.name).split(self.SEP)
        if key == (self.key or self.make_key()) and len(values) == len(self.labels):
            return values
        if key and key != self.key and not self.stale:
            self.stale = True
            xbmc.log('%s is out of date: run district_labelsgen.py' % self.name, xbmc.LOGWARNING)
        return info_labels(*self.labels)


def flag(name):
    """True while a DSPy_* condition holds."""
    return info_label('$VAR[%s]' % name) == '1'


def put(home, name, value):
    """Sets a property of the window, or clears it when there is no value."""
    if value:
        home.setProperty(name, value)
    else:
        home.clearProperty(name)


def window_labels(*names):
    """Info labels of Window(Home) properties, for info_labels()."""
    return tuple('Window(Home).Property(%s)' % name for name in names)


def first_label(*labels):
    """The first of the given info labels that is set, else ''."""
    for value in info_labels(*labels):
        if value:
            return value
    return ''


class RowStarts:
    """Keeps the rows of a window on their first item until the user moves in them: a list keeps its position when its
    content changes.

    labels is what the caller reads with its tick, tick() takes the values. Built-in functions only:
    getControl().selectItem() crashed Kodi 22."""

    def __init__(self, rows=()):
        self.rows = dict.fromkeys(rows)  # list id: (number of items, label of the item) at the last look
        self._name()

    def _name(self):
        self.labels = tuple('Container(%d).%s' % (row, name) for row in self.rows
                            for name in ('CurrentItem', 'NumItems', 'ListItem.Label'))

    def tick(self, values, focused):
        """focused: the id of the focused control, as text."""
        for i, row in enumerate(list(self.rows)):
            position, count, label = values[3 * i:3 * i + 3]
            before = self.rows[row]
            if position.isdigit() and int(position) > 1:
                # moved by the user: only in the focused row, not while it was empty, and not when only the content
                # changed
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


def folder_show(folder):
    """The library id of the show whose seasons or episodes the folder lists, '' for another folder."""
    found = re.search(r'[?&]tvshowid=(\d+)', folder) or re.match(r'videodb://tvshows/titles/(\d+)/', folder)
    return found.group(1) if found else ''


def open_image(path):
    """An artwork path read through Kodi's texture cache as a PIL image."""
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
    """Writes a JSON cache file in one step. Raises OSError."""
    folder = os.path.dirname(path)
    if not os.path.isdir(folder):
        os.makedirs(folder)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as handle:
        json.dump({'v': version, 'items': items}, handle, separators=(',', ':'))
    os.replace(tmp, path)
