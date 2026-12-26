"""The next episode of a show or season: the first unwatched one (a started one counts as unwatched).

path_for   the library path that lists just this episode, for the card "Weiter mit" in the video library
           (district_studio.videos sets it as Window(Home).Property(district.next.path), the hidden list 9660
           of VidView_Window loads it)
keymap     sees to the keymap that sends the Play keys here (userdata/keymaps/district_playnext.xml), each time the
           skin's loop starts (district_host.main)

On its own, RunScript(special://skin/scripts/district_next.py,<command>):
    play        Play key in the video library: on a show or season plays its next episode (from the resume point,
                if there is one); on anything else, and while something plays, the key does what it always does
    playpause   the same for keys that Kodi maps to PlayPause
"""
import json
import os
import re
import sys
from urllib.parse import quote

import xbmc
import xbmcvfs

# the skin's scripts folder, for the helper module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import rpc  # noqa: E402

KEYMAP = 'special://profile/keymaps/district_playnext.xml'
# special://home, not special://skin: the keys work on with another skin too
SCRIPT = 'RunScript(special://home/addons/skin.district/scripts/district_next.py,%s)'
# the keymap from when the skin was called Eclipse. Kodi reads the keymaps by name and the last one wins, so it takes the
# keys from ours, and without that skin its script is gone: Play did nothing
OLD_KEYMAP = 'special://profile/keymaps/eclipse_playnext.xml'
OLD_SCRIPT = 'special://home/addons/skin.eclipse/scripts/eclipse_next.py'
LABELS = ('ListItem.DBType', 'ListItem.DBID', 'ListItem.FolderPath', 'ListItem.Season')
VIEWS = (50, 500, 501, 502, 503, 505, 509)

SET_SLOTS = 12  # set_ratings: collections per last digit of their id (as in $VAR[DS_SetRating0-9])


def set_ratings(home, folder=''):
    """Kodi's rating of each collection's first film (as district_home.first_film: the oldest) for the lists' rows
    ($VAR[DS_RowValue], Includes_Views.xml): district.setrating.<last digit of the collection's id>.<slot>, .id = its id.
    Read when the skin's loop starts and in every film folder. Kodi draws a row that has not got the focus only once,
    so a list that is open (folder) loads again when a value has changed."""
    films = rpc('VideoLibrary.GetMovies', {
        'properties': ['setid', 'rating'], 'sort': {'method': 'year', 'order': 'ascending'}}).get('movies') or []
    first = {}
    for film in films:
        if film.get('setid'):
            first.setdefault(film['setid'], film.get('rating') or 0)
    values = {}
    used = [0] * 10
    for setid in sorted(first):
        digit = setid % 10
        slot = 'district.setrating.%d.%d' % (digit, used[digit])
        used[digit] += 1
        if used[digit] <= SET_SLOTS:
            values[slot] = '%.1f' % first[setid] if first[setid] else ''
            values[slot + '.id'] = str(setid)
    changed = False
    for digit in range(10):
        for number in range(SET_SLOTS):
            slot = 'district.setrating.%d.%d' % (digit, number)
            for prop in (slot, slot + '.id'):
                value = values.get(prop, '')
                if home.getProperty(prop) != value:
                    home.setProperty(prop, value)
                    changed = True
    if changed and folder and xbmc.getInfoLabel('Container.FolderPath') == folder:
        xbmc.executebuiltin('Container.Refresh')


def path_for(dbtype, dbid, folder, season):
    """'' for anything but a show or season of Kodi's own library. The specials only count when they are
    the focused season themselves."""
    if not folder.startswith('videodb://'):
        return ''
    rules = [{'field': 'playcount', 'operator': 'is', 'value': ['0']}]
    show = ''
    if dbtype == 'tvshow':
        show = dbid
    elif dbtype == 'season':
        found = re.search(r'[?&]tvshowid=(\d+)', folder)
        show = found.group(1) if found else ''
    if not show.isdigit():
        return ''
    if dbtype == 'season' and season.isdigit():
        rules.append({'field': 'season', 'operator': 'is', 'value': [season]})
    else:
        rules.append({'field': 'season', 'operator': 'greaterthan', 'value': ['0']})
    xsp = {'type': 'episodes', 'limit': 1, 'rules': {'and': rules},
           'order': {'method': 'episode', 'direction': 'ascending'}}
    return 'videodb://tvshows/titles/%s/-1/?xsp=%s' % (show, quote(json.dumps(xsp, separators=(',', ':')), safe=''))


def episode_id(path):
    """The library id of the episode at path_for's path, None without one."""
    if not path:
        return None
    files = rpc('Files.GetDirectory', {'directory': path, 'media': 'video'}).get('files') or []
    return files[0].get('id') if files else None


def play(action):
    focus = ' | '.join('Control.HasFocus(%d)' % view for view in VIEWS)
    if xbmc.getCondVisibility('Window.IsActive(videos) + !System.HasActiveModalDialog + !Player.HasMedia + [%s]' % focus):
        episode = episode_id(path_for(*[xbmc.getInfoLabel(label) for label in LABELS]))
        if episode:
            rpc('Player.Open', {'item': {'episodeid': episode}, 'options': {'resume': True}})
            return
    xbmc.executebuiltin('Action(%s)' % action)


def keymap():
    """Writes the keymap when it is missing or not as it should be, and removes the one Eclipse left behind (not while
    that skin is still there: its keymap works then)."""
    play_key, pause_key = SCRIPT % 'play', SCRIPT % 'playpause'
    text = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!-- written by the District skin (the Play key starts the next episode) -->\n'
            '<keymap>\n\t<Videos>\n'
            '\t\t<keyboard>\n\t\t\t<p>%s</p>\n\t\t\t<play_pause>%s</play_pause>\n\t\t</keyboard>\n'
            '\t\t<remote>\n\t\t\t<play>%s</play>\n\t\t</remote>\n'
            '\t\t<appcommand>\n\t\t\t<play>%s</play>\n\t\t\t<play_pause>%s</play_pause>\n\t\t</appcommand>\n'
            '\t</Videos>\n</keymap>\n') % (play_key, pause_key, pause_key, play_key, pause_key)
    changed = False
    if xbmcvfs.exists(OLD_KEYMAP) and not xbmcvfs.exists(OLD_SCRIPT):
        changed = xbmcvfs.delete(OLD_KEYMAP)
    there = ''
    if xbmcvfs.exists(KEYMAP):
        with xbmcvfs.File(KEYMAP) as kept:
            there = kept.read()
    if there != text:
        xbmcvfs.mkdirs('special://profile/keymaps/')
        with xbmcvfs.File(KEYMAP, 'w') as out:
            changed = out.write(text) or changed
    if changed:
        xbmc.executebuiltin('Action(reloadkeymaps)')


if __name__ == '__main__':
    if len(sys.argv) > 1:
        play('PlayPause' if sys.argv[1] == 'playpause' else 'Play')
