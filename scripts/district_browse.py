"""Choose what a widget, the spotlight or a menu item shows (imported by district_slots.py).

browse(heading, folders_only) goes through the sources one level at a time and returns {'path', 'label', 'target',
'icon'} or None. target is the window that opens the folder, empty for a command. With folders_only only folders and
playlists can be chosen; files are just listed, to show what is in them.
"""
import xbmc
import xbmcgui

from district_common import loc, rpc

# (string id, path, window, add-on content type or None)
GROUPS = [
    (31095, 'addons://video/', 'videos', 'xbmc.addon.video'),
    (31096, 'addons://audio/', 'music', 'xbmc.addon.audio'),
    (31097, 'addons://executable/', 'programs', 'xbmc.addon.executable'),
    (31098, 'addons://image/', 'pictures', 'xbmc.addon.image'),
    (31099, 'special://videoplaylists/', 'videos', None),
    (31100, 'special://musicplaylists/', 'music', None),
    (31101, 'videodb://', 'videos', None),
    (31102, 'library://video/', 'videos', None),
    (31103, 'musicdb://', 'music', None),
    (31104, 'library://music/', 'music', None),
    (31106, 'sources://video/', 'videos', None),
    (31107, 'sources://music/', 'music', None),
]
MEDIA = {'videos': 'video', 'music': 'music', 'pictures': 'pictures', 'programs': 'files'}
PLAYLISTS = ('.xsp', '.m3u', '.m3u8', '.pls', '.strm')
PROPERTIES = ['title', 'thumbnail', 'art', 'year', 'artist', 'showtitle', 'season', 'episode']
PREVIEW = 50  # a library has thousands: listing them all would take long
# Kodi's own ones (DefaultFolder.png) are not in the skin
PICTURE = 'district/icons/%s.png'
PICTURES = {'videos': 'film_l', 'music': 'music_l', 'pictures': 'picture_l', 'programs': 'app_l'}


def busy(on):
    xbmc.executebuiltin('ActivateWindow(busydialognocancel)' if on else 'Dialog.Close(busydialognocancel)')


def entry(label, path, icon='', kind='folder', target='', command='', picture='', text=''):
    """kind: folder (opens), pick (chosen as it is), use (the folder shown). icon: stored with the choice; picture: shown
    in the list."""
    return {'label': label, 'path': path, 'icon': icon, 'kind': kind, 'target': target, 'command': command,
            'picture': picture or icon or PICTURE % 'folder_l', 'text': text}


def item_picture(item):
    """Its poster, thumb or icon: add-ons often set the icon alone."""
    art = item.get('art') or {}
    for picture in (art.get('poster'), item.get('thumbnail'), art.get('thumb'), art.get('icon')):
        if picture and not picture.replace('image://', '').startswith('Default'):
            return picture
    return ''


def second_line(item):
    """What tells the items of a folder apart: show and number, artist, or year."""
    if item.get('type') == 'episode' and item.get('showtitle'):
        return '%s  ·  S%d · E%d' % (item['showtitle'], item.get('season', 0), item.get('episode', 0))
    artist = item.get('artist')
    return ', '.join(artist) if isinstance(artist, list) and artist else str(item.get('year') or '')


def addons(content, target, folders_only):
    result = rpc('Addons.GetAddons', {'type': content, 'enabled': True, 'properties': ['name', 'thumbnail']})
    out = []
    for addon in sorted(result.get('addons') or [], key=lambda a: a.get('name', '').lower()):
        aid, name, icon = addon.get('addonid', ''), addon.get('name', ''), addon.get('thumbnail', '')
        if content == 'xbmc.addon.executable' and not aid.startswith('plugin.'):
            # a script: nothing to browse, it runs
            if not folders_only:
                out.append(entry(name, 'RunAddon(%s)' % aid, icon, 'pick', '', 'RunAddon(%s)' % aid))
            continue
        out.append(entry(name, 'plugin://%s/' % aid, icon, 'folder', target))
    return out


def directory(path, target, folders_only, preview):
    """The entries of a folder and how many it has. preview: list its files too."""
    busy(True)
    try:
        result = rpc('Files.GetDirectory', {'directory': path, 'media': MEDIA.get(target, 'files'),
                                            'properties': PROPERTIES})
    finally:
        busy(False)
    out, shown = [], 0
    for item in result.get('files') or []:
        file_path, label = item.get('file', ''), item.get('label') or item.get('title') or ''
        icon, picture, text = item.get('thumbnail', ''), item_picture(item), second_line(item)
        if not file_path or file_path.rstrip('/').endswith('..'):
            continue
        if item.get('filetype') == 'directory':
            out.append(entry(label, file_path, icon, 'folder', target, '', picture or PICTURE % 'folder_l', text))
        elif file_path.lower().endswith(PLAYLISTS):
            out.append(entry(label, file_path, icon, 'pick', target, '', picture or PICTURE % 'playlist_l'))
        else:
            picture = picture or PICTURE % PICTURES.get(target, 'film_l')
            if not folders_only:
                out.append(entry(label, file_path, icon, 'pick', '', 'PlayMedia("%s")' % file_path, picture, text))
            elif preview:
                shown += 1
                if shown <= PREVIEW:
                    out.append(entry(label, file_path, icon, 'use', target, '', picture, text))
    if shown > PREVIEW:
        out.append(entry('+ %d %s' % (shown - PREVIEW, loc(31529)), path, '', 'use', target, '', PICTURE % 'stack_l'))
    return out, len(out) + max(0, shown - PREVIEW - 1)


def show(heading, entries):
    rows = []
    for e in entries:
        li = xbmcgui.ListItem(e['label'], e['text'])
        li.setArt({'icon': e['picture'], 'thumb': e['picture']})
        rows.append(li)
    return xbmcgui.Dialog().select(heading, rows, useDetails=True)


def result(e):
    if e['command']:
        return {'path': e['command'], 'label': e['label'], 'target': '', 'icon': e['icon']}
    return {'path': e['path'], 'label': e['label'], 'target': e['target'], 'icon': e['icon']}


def browse(heading, folders_only=True):
    groups = [entry(loc(num), path, '', 'folder', target, content or '', PICTURE % PICTURES[target])
              for num, path, target, content in GROUPS]
    stack = []
    while True:
        if not stack:
            choice = show(heading, groups)
            if choice < 0:
                return None
            stack.append(groups[choice])
            continue
        here = stack[-1]
        if len(stack) == 1 and here['command']:
            entries = addons(here['command'], here['target'], folders_only)
        else:
            entries, count = directory(here['path'], here['target'], folders_only, len(stack) > 1)
        if len(stack) > 1:  # a group itself cannot be chosen
            text = loc(31012) if not count else loc(31528) if count == 1 else '%d %s' % (count, loc(31529))
            entries.insert(0, entry(loc(31108) % here['label'], here['path'], here['icon'], 'use', here['target'], '',
                                    here['picture'], text))
        if not entries:
            xbmcgui.Dialog().notification(heading, loc(31012))
            stack.pop()
            continue
        choice = show(here['label'], entries)
        if choice < 0:
            stack.pop()
            continue
        chosen = entries[choice]
        if chosen['kind'] == 'use':
            return result(here)
        if chosen['kind'] == 'pick':
            return result(chosen)
        stack.append(chosen)
