"""Order of the main menu, the ratings row, the info line and the custom rows / menu items.

RunScript(special://skin/scripts/district_slots.py,<arg>)
  menu:<n>                    move / show / hide main menu item n
  menu:migrate                complete a saved order from before a button was added (Home's onload)
  rating:<n>                  choose the rating for place n (1 to RATING_MAX) of the ratings row
  rating:migrate              chosen ratings in the first places (no more than RATING_MAX), awards last
  move:<kind>:<n>:<up|down>   swap custom slot n with its neighbour (kind = CustomRow)
  remove:CustomRow:<n>        clear custom row n, the rows after it move up one slot
  reset:<Hero|CardC>          the Home spotlight / the fixed row shows the skin's own choice again
  row:<n>                     options of custom row n (what it shows, rename, hide, remove, move)
  row:add                     + Add row: choose what a new row shows
  source:<Hero|CardC>         what the Home spotlight / the fixed row shows
  cmenu:add                   add an item to the own main menu items (up to 10)
  cmenu:edit:<n>              options of own menu item n (1-based)
  pill:<n> / pill2:<n>        choose what place n of the info line's row 1 / row 2 shows (home hero, library, info page, video OSD)
  pill:pack                   info line: the chosen entries of both rows in the first places
  probe                       check which plugin custom rows have their add-on installed
"""
import json
import os
import re
import sys

import xbmc
import xbmcgui

# the skin's scripts folder, for the browser module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_browse import browse  # noqa: E402

NAV_DEFAULT = ['home', 'films', 'shows', 'livetv', 'weather', 'radio', 'music', 'musicvideos', 'pictures', 'games',
               'programs', 'videoaddons', 'musicaddons', 'pictureaddons', 'gameaddons', 'favourites', 'files']
NAV_BOOL = {
    'films': ('HideMenu.Movies', True), 'shows': ('HideMenu.TVShows', True),
    'music': ('ShowMenu.Music', False), 'weather': ('ShowMenu.Weather', False),
    'livetv': ('ShowMenu.LiveTV', False), 'pictures': ('ShowMenu.Pictures', False),
    'favourites': ('ShowMenu.Favourites', False), 'files': ('ShowMenu.Files', False),
    'radio': ('ShowMenu.Radio', False), 'musicvideos': ('ShowMenu.MusicVideos', False),
    'games': ('ShowMenu.Games', False), 'programs': ('ShowMenu.Programs', False),
    'videoaddons': ('ShowMenu.VideoAddons', False), 'musicaddons': ('ShowMenu.MusicAddons', False),
    'pictureaddons': ('ShowMenu.PictureAddons', False), 'gameaddons': ('ShowMenu.GameAddons', False),
}
SLOT_FIELDS = ['Path', 'Label', 'Target', 'Icon', 'Addon', 'Art', 'Hidden']
KIND_SLOTS = {'CustomRow': 10}  # scripts/district_rowsgen.py, MAX_ROWS
ROWS_LIST = 9580  # settings: spotlight and the two cards, then one item per used row, packed from slot 1
ROWS_LIST_FIRST = 2  # items above the rows in ROWS_LIST (spotlight, the fixed row)
SOURCES = ('Hero', 'CardC')  # own sources of the Home spotlight and the fixed row (Skin.String(CustomRow.<name>.*))
# format and caption of the fixed row (Includes_Home.xml: Home_LandC, Home_CaptionTitleC): posters and the title
# unless set otherwise
CARD_KEYS = {'CardC': 'C'}
MENU_LIST = 9560
RATING_DEFAULT = ['imdb', 'tmdb', 'rottentomatoes', 'popcorn', 'trakt', 'metacriticuser', 'rogerebert', 'myanimelist',
                  'metacritic', 'letterboxd', 'oscar', 'globe', 'bafta', 'emmy']
RATING_OFF = ('letterboxd', 'metacriticuser', 'rogerebert', 'globe', 'bafta', 'emmy')
RATING_AWARDS = ('oscar', 'globe', 'bafta', 'emmy')  # always the last of the row, in this order
RATING_MAX = 6  # places of the row; awards come on top here, the row then drops the last others
RATING_SLOTS = 15  # slots a saved order may use (15 while the own Kodi rating was a source of its own)
RATING_TILES = 9600  # settings: the tile of place n is RATING_TILES + n
# the ratings to choose from, best known first: key, name, picture, who rates (string)
RATING_CHOICES = [
    ('imdb', 'IMDb', 'color/imdb', 31891), ('tmdb', 'TMDb / Kodi', 'color/tmdb', 31891),
    ('rottentomatoes', 'Rotten Tomatoes', 'color/rtfresh', 31892), ('popcorn', 'Popcornmeter', 'color/popcorn', 31891),
    ('metacritic', 'Metacritic', 'color/metacritic', 31892), ('metacriticuser', 31885, 'metacriticuser_m', 31891),
    ('trakt', 'Trakt', 'color/trakt', 31891), ('letterboxd', 'Letterboxd', 'color/letterboxd', 31891),
    ('rogerebert', 'Roger Ebert', 'rogerebert_m', 31892), ('myanimelist', 'MyAnimeList', 'color/mal', 31893),
]
# the two rows of the info line: order prefix, tile of place n = tiles + n, default order: key, name, what it shows, picture
PILL_HIDE = 'district.hero.hide.%s'
PILL_ROWS = {
    'pill': ('district.pill', 9630, [
        ('res', 31131, 31924, 'resolution_l'), ('hdr', 31132, 31925, 'sun_l'), ('audio', 31133, 31926, 'audio_l'),
        ('atmos', 'Dolby Atmos', 31927, 'surround_l'),
    ]),
    'pill2': ('district.pill2', 9640, [
        ('runtime', 31134, 31928, 'clock_l'), ('age', 31135, 31929, 'age_l'), ('year', 31136, 31930, 'calendar_l'),
        ('genre', 31140, 31931, 'tag_l'), ('end', 31659, 31932, 'flag_l'),
    ]),
}


def builtin(cmd):
    xbmc.executebuiltin(cmd, True)


def skin_string(name):
    return xbmc.getInfoLabel('Skin.String(%s)' % name)


def set_string(name, value):
    if value:
        # quoted so commas, brackets and quotes inside a stored command survive Kodi's parameter split
        builtin('Skin.SetString(%s,"%s")' % (name, value.replace('\\', '\\\\').replace('"', '\\"')))
    else:
        builtin('Skin.Reset(%s)' % name)


def loc(num):
    return xbmc.getLocalizedString(num)


def nav_stored():
    return [skin_string('district.nav.%d' % i) for i in range(1, len(NAV_DEFAULT) + 1)]


def nav_order():
    """The saved main menu order. One saved before a button was added keeps its order: search's old slot
    goes, every missing button goes in right after the one it follows in NAV_DEFAULT."""
    order = [k for k in nav_stored() if k]
    if 'search' in order:
        order.remove('search')  # search sits fixed at the far left of the bar
    if not order or len(set(order)) != len(order) or not set(order) <= set(NAV_DEFAULT):
        return list(NAV_DEFAULT)
    for i, key in enumerate(NAV_DEFAULT):
        if key not in order:
            before = [k for k in NAV_DEFAULT[:i] if k in order]
            order.insert(order.index(before[-1]) + 1 if before else 0, key)
    return order


def nav_migrate():
    """Home's onload, while the saved order lacks a button (or still holds search): store it complete"""
    stored = nav_stored()
    if stored[0] and stored != nav_order():
        save_nav(nav_order())


def save_nav(order):
    for i, key in enumerate(order, 1):
        builtin('Skin.SetString(district.nav.%d,%s)' % (i, key))


def nav_shown(key):
    if key not in NAV_BOOL:
        return True
    name, hides = NAV_BOOL[key]
    on = xbmc.getCondVisibility('Skin.HasSetting(%s)' % name)
    return not on if hides else on


def nav_toggle(key):
    name = NAV_BOOL[key][0]
    on = xbmc.getCondVisibility('Skin.HasSetting(%s)' % name)
    builtin(('Skin.Reset(%s)' if on else 'Skin.SetBool(%s)') % name)


def menu(pos):
    """Move or switch the item at slot pos."""
    order = nav_order()
    if not 1 <= pos <= len(order):
        return
    key = order[pos - 1]
    listed = list(range(1, len(order) + 1))
    at = listed.index(pos)
    options, actions = [], []
    if at > 0:
        options.append(loc(31001))
        actions.append('up')
    if at < len(listed) - 1:
        options.append(loc(31002))
        actions.append('down')
    if key in NAV_BOOL:
        options.append(loc(31341) if nav_shown(key) else loc(31340))
        actions.append('toggle')
    heading = xbmc.getInfoLabel('Container(%d).ListItem.Label' % MENU_LIST) or loc(31330)
    choice = xbmcgui.Dialog().select(heading, options)
    if choice < 0:
        return
    action = actions[choice]
    if action == 'toggle':
        nav_toggle(key)
        return
    to = at - 1 if action == 'up' else at + 1
    other = listed[to]
    order[pos - 1], order[other - 1] = order[other - 1], order[pos - 1]
    save_nav(order)
    builtin('SetFocus(%d,%d,absolute)' % (MENU_LIST, to))


def read_slot(kind, num):
    return {f: skin_string('%s.%d.%s' % (kind, num, f)) for f in SLOT_FIELDS}


def write_slot(kind, num, values):
    for f in SLOT_FIELDS:
        set_string('%s.%d.%s' % (kind, num, f), values.get(f, ''))


def move(kind, num, direction):
    other = num - 1 if direction == 'up' else num + 1
    slots = KIND_SLOTS.get(kind, 0)
    if not (1 <= num <= slots and 1 <= other <= slots):
        return
    a, b = read_slot(kind, num), read_slot(kind, other)
    if not a['Path'] or not b['Path']:
        return  # rows stay packed: never move into an empty slot
    write_slot(kind, num, b)
    write_slot(kind, other, a)
    if kind == 'CustomRow':
        builtin('SetFocus(%d,%d,absolute)' % (ROWS_LIST, other - 1 + ROWS_LIST_FIRST))


def remove(kind, num):
    """clear slot num; the used slots after it move up, so the rows stay packed"""
    slots = KIND_SLOTS.get(kind, 0)
    if not 1 <= num <= slots:
        return
    for n in range(num, slots):
        nxt = read_slot(kind, n + 1)
        write_slot(kind, n, nxt)
        if not nxt['Path']:
            break
    else:
        write_slot(kind, slots, {})
    if kind == 'CustomRow':
        used = sum(1 for n in range(1, slots + 1) if skin_string('CustomRow.%d.Path' % n))
        builtin('SetFocus(%d,%d,absolute)' % (ROWS_LIST, min(num, max(used, 1)) - 1 + ROWS_LIST_FIRST))


def reset_source(name):
    """the Home spotlight / a card goes back to the skin's own contextual choice"""
    if name not in SOURCES:
        return
    for f in SLOT_FIELDS:
        set_string('CustomRow.%s.%s' % (name, f), '')


def probe():
    home = xbmcgui.Window(10000)
    for n in range(1, KIND_SLOTS['CustomRow'] + 1):
        addon = skin_string('CustomRow.%d.Addon' % n)
        ok = bool(addon) and xbmc.getCondVisibility('System.HasAddon(%s) + System.AddonIsEnabled(%s)' % (addon, addon))
        home.setProperty('district.customrow.%d.addon' % n, addon if ok else '')
        home.setProperty('district.customrow.%d.probed' % n, addon)


# what a custom row (CustomRow.<n>.*) or the Home spotlight / the fixed row (CustomRow.<Hero|CardC>.*) shows
SOURCE_HEADINGS = {'Hero': 31163, 'CardC': 31164}


def row_heading(name):
    return loc(SOURCE_HEADINGS[name]) if name in SOURCE_HEADINGS else '%s %s' % (loc(31000), name)


def row_store(name, values):
    for f in ('Path', 'Label', 'Target', 'Icon', 'Addon'):
        set_string('CustomRow.%s.%s' % (name, f), values.get(f.lower(), ''))


def row_pick(name):
    """choose a folder for row / source name with the browser"""
    chosen = browse(row_heading(name), folders_only=True)
    if chosen:
        row_store(name, dict(chosen, addon=addon_of(chosen['path'])))
    return bool(chosen)


def row_favourite(name):
    """use a favourite that opens a folder for row / source name"""
    favs = favourites()
    if not favs:
        return False
    rows = []
    for fav in favs:
        li = xbmcgui.ListItem(fav.get('title', ''))
        li.setArt({'icon': fav.get('thumbnail', ''), 'thumb': fav.get('thumbnail', '')})
        rows.append(li)
    choice = xbmcgui.Dialog().select(loc(1036), rows, useDetails=True)
    if choice < 0:
        return False
    item = favourite_item(favs[choice])
    if not item or not item['target'] or not re.match(r'[a-z]+://', item['path']):
        xbmcgui.Dialog().notification(row_heading(name), loc(31949))
        return False
    if item['addon'] and not xbmc.getCondVisibility('System.HasAddon(%s)' % item['addon']):
        xbmcgui.Dialog().notification(row_heading(name), loc(31956))
    row_store(name, dict(item, icon=''))
    return True


def row_choose(name, options, actions):
    """the options every row and source starts with: browse, a favourite"""
    options.append(loc(31945))
    actions.append('pick')
    if favourites():
        options.append(loc(31946))
        actions.append('fav')


def row_run(name, action):
    """True when a pick or favourite stored a new source"""
    if action == 'pick':
        return row_pick(name)
    elif action == 'fav':
        return row_favourite(name)
    elif action == 'rename':
        label = xbmcgui.Dialog().input(loc(31947), skin_string('CustomRow.%s.Label' % name))
        if label:
            set_string('CustomRow.%s.Label' % name, label)
    elif action == 'hide':
        hidden = skin_string('CustomRow.%s.Hidden' % name)
        set_string('CustomRow.%s.Hidden' % name, '' if hidden else '1')
    elif action == 'reset':
        reset_source(name)
    elif action.startswith('format:'):
        key = action[7:]
        set_string(key, 'poster' if skin_string(key) == 'landscape' else 'landscape')
    elif action.startswith('caption:'):
        key = action[8:]
        set_string(key, '' if skin_string(key) == 'info' else 'info')


def format_option(key, options, actions):
    """posters / landscape images of a card or widget (stored 'landscape', else posters; new widgets start landscape)"""
    options.append(loc(31139) if skin_string(key) == 'landscape' else loc(31138))
    actions.append('format:' + key)


def row_options(num):
    """options of used custom row num (Skin settings > Custom rows)"""
    if not 1 <= num <= KIND_SLOTS['CustomRow'] or not skin_string('CustomRow.%d.Path' % num):
        return
    options, actions = [], []
    row_choose(num, options, actions)
    options += [loc(31947), loc(31785) if skin_string('CustomRow.%d.Hidden' % num) else loc(31784)]
    actions += ['rename', 'hide']
    format_option('CustomRow.%d.Art' % num, options, actions)
    options.append(loc(31032))
    actions.append('remove')
    if num > 1:
        options.append(loc(31001))
        actions.append('up')
    if num < KIND_SLOTS['CustomRow'] and skin_string('CustomRow.%d.Path' % (num + 1)):
        options.append(loc(31002))
        actions.append('down')
    choice = xbmcgui.Dialog().select(row_heading(num), options)
    if choice < 0:
        return
    action = actions[choice]
    if action == 'remove':
        remove('CustomRow', num)
    elif action in ('up', 'down'):
        move('CustomRow', num, action)
    else:
        row_run(str(num), action)


def source_options(name):
    """what the Home spotlight / the fixed row shows: an own source, its name, format and caption (fixed row), or
    the skin's choice"""
    if name not in SOURCES:
        return
    options, actions = [], []
    row_choose(name, options, actions)
    has = bool(skin_string('CustomRow.%s.Path' % name))
    if has and name != 'Hero':
        options.append(loc(31947))
        actions.append('rename')
    if name in CARD_KEYS:
        format_option('district.rowart.' + CARD_KEYS[name], options, actions)
        caption = 'district.caption.' + CARD_KEYS[name]
        options.append(loc(31161) if skin_string(caption) == 'info' else loc(31171))
        actions.append('caption:' + caption)
    if has:
        options.append(loc(31167))
        actions.append('reset')
    choice = xbmcgui.Dialog().select(row_heading(name), options)
    if choice >= 0:
        row_run(name, actions[choice])


def row_add():
    """+ Add row: what the new row shows; it goes into the first free slot"""
    free = [n for n in range(1, KIND_SLOTS['CustomRow'] + 1) if not skin_string('CustomRow.%d.Path' % n)]
    if not free:
        return
    num = free[0]
    options, actions = [], []
    row_choose(num, options, actions)
    choice = xbmcgui.Dialog().select(row_heading(num), options)
    # District: a new widget shows landscape images by default (Poster in its options)
    if choice >= 0 and row_run(str(num), actions[choice]):
        set_string('CustomRow.%d.Art' % num, 'landscape')


# own main menu items: up to CMENU_SLOTS, packed from 1, in Skin.String(CustomMenu.<n>.Path / Label / ...).
# Home holds a pill for every slot (Includes_CustomRowsGenerated.xml), so nothing here needs a skin reload.
CMENU_SLOTS = 10  # scripts/district_rowsgen.py, MAX_PILLS
CMENU_LIST = 9591  # settings list of the items
CMENU_FIELDS = ['Path', 'Label', 'Target', 'Icon', 'Addon']


def cmenu_load():
    items = []
    for n in range(1, CMENU_SLOTS + 1):
        item = {f.lower(): skin_string('CustomMenu.%d.%s' % (n, f)) for f in CMENU_FIELDS}
        if not item['path']:
            break
        items.append(item)
    return items


def cmenu_save(items, focus=None):
    items = items[:CMENU_SLOTS]
    for n in range(1, CMENU_SLOTS + 1):
        item = items[n - 1] if n <= len(items) else {}
        for f in CMENU_FIELDS:
            name = 'CustomMenu.%d.%s' % (n, f)
            value = item.get(f.lower(), '')
            if value != skin_string(name):
                set_string(name, value)
    if focus is not None and items:
        builtin('SetFocus(%d,%d,absolute)' % (CMENU_LIST, max(0, min(focus, len(items) - 1))))


def cmenu_full():
    if len(cmenu_load()) < CMENU_SLOTS:
        return False
    xbmcgui.Dialog().notification(loc(31021), loc(31094) % CMENU_SLOTS)
    return True


def addon_of(path):
    m = re.search(r'plugin://([^/?"\s,)]+)', path or '')
    if m:
        return m.group(1)
    m = re.match(r'(?is)\s*run(?:addon|script)\(\s*"?([^",)/\s]+)/?"?\s*[,)]', path or '')
    if m and not re.search(r'[/:]', m.group(1)):
        return m.group(1)
    return ''


def cmenu_item(path, label, target='', icon='', addon=''):
    addon = addon or addon_of(path)
    if not label and addon:
        label = xbmc.getInfoLabel('System.AddonTitle(%s)' % addon)
    return {'label': label or loc(31987), 'icon': icon or '', 'path': path, 'target': target or '', 'addon': addon}


def cmenu_pick(num):
    """choose what own menu item num (1-based, 'new' for a new one) opens"""
    chosen = browse(loc(31987), folders_only=False)
    if not chosen:
        return
    item = cmenu_item(chosen['path'], chosen['label'], chosen['target'], chosen['icon'])
    items = cmenu_load()
    if num == 'new' or not 1 <= num <= len(items):
        items.append(item)
        cmenu_save(items, len(items) - 1)
        return
    items[num - 1] = item
    cmenu_save(items, num - 1)


def favourites():
    query = {'jsonrpc': '2.0', 'id': 1, 'method': 'Favourites.GetFavourites',
             'params': {'properties': ['window', 'windowparameter', 'path', 'thumbnail']}}
    try:
        result = json.loads(xbmc.executeJSONRPC(json.dumps(query)))
        return result.get('result', {}).get('favourites') or []
    except Exception:
        return []


def favourite_item(fav):
    kind, title, icon = fav.get('type'), fav.get('title', ''), fav.get('thumbnail', '')
    if kind == 'window':
        window, param = fav.get('window', ''), fav.get('windowparameter', '')
        if param:
            return cmenu_item(param, title, window, icon)
        return cmenu_item('ActivateWindow(%s)' % window, title, '', icon)
    path = fav.get('path', '')
    if not path:
        return None
    if kind == 'media':
        return cmenu_item('PlayMedia("%s")' % path, title, '', icon)
    if kind == 'script':
        return cmenu_item('RunScript("%s")' % path, title, '', icon)
    if kind == 'androidapp':
        return cmenu_item('StartAndroidActivity("%s")' % path, title, '', icon)
    return cmenu_item(path, title, '', icon)


def cmenu_favourite(index):
    """index: 0-based position of the item to replace, None for a new one"""
    favs = favourites()
    if not favs:
        return
    rows = []
    for fav in favs:
        li = xbmcgui.ListItem(fav.get('title', ''))
        li.setArt({'icon': fav.get('thumbnail', ''), 'thumb': fav.get('thumbnail', '')})
        rows.append(li)
    choice = xbmcgui.Dialog().select(loc(1036), rows, useDetails=True)
    if choice < 0:
        return
    item = favourite_item(favs[choice])
    if not item:
        return
    if item['addon'] and not xbmc.getCondVisibility('System.HasAddon(%s)' % item['addon']):
        xbmcgui.Dialog().notification(item['label'], loc(31956))
    items = cmenu_load()
    if index is None or index >= len(items):
        items.append(item)
        cmenu_save(items, len(items) - 1)
        return
    items[index] = item
    cmenu_save(items, index)


def cmenu_add():
    if cmenu_full():
        return
    options, actions = [loc(31945)], ['pick']
    if favourites():
        options.append(loc(31946))
        actions.append('fav')
    choice = xbmcgui.Dialog().select(loc(31021), options)
    if choice < 0:
        return
    if actions[choice] == 'pick':
        cmenu_pick('new')
    else:
        cmenu_favourite(None)


def cmenu_edit(num):
    """options of own menu item num (1-based)"""
    index = num - 1
    items = cmenu_load()
    if not 0 <= index < len(items):
        return
    item = items[index]
    options, actions = [loc(31945)], ['pick']
    if favourites():
        options.append(loc(31946))
        actions.append('fav')
    options += [loc(31947), loc(31032)]
    actions += ['rename', 'remove']
    if index > 0:
        options.append(loc(31001))
        actions.append('up')
    if index < len(items) - 1:
        options.append(loc(31002))
        actions.append('down')
    choice = xbmcgui.Dialog().select(item.get('label') or loc(31987), options)
    if choice < 0:
        return
    action = actions[choice]
    if action == 'pick':
        cmenu_pick(num)
    elif action == 'fav':
        cmenu_favourite(index)
    elif action == 'rename':
        label = xbmcgui.Dialog().input(loc(31947), item.get('label', ''))
        if label:
            item['label'] = label
            cmenu_save(items, index)
    elif action == 'remove':
        items.pop(index)
        cmenu_save(items, index)
    else:
        other = index - 1 if action == 'up' else index + 1
        items[index], items[other] = items[other], items[index]
        cmenu_save(items, other)


def rating_order():
    # the own Kodi rating is no source of its own any more (TMDb / Kodi covers it): drop it from saved orders
    order = [skin_string('district.rating.%d' % i) for i in range(1, RATING_SLOTS + 1)]
    order = [key for key in order if key and key != 'kodi']
    if sorted(order) != sorted(RATING_DEFAULT):
        order = list(RATING_DEFAULT)
    return [key for key in order if key not in RATING_AWARDS] + list(RATING_AWARDS)


def rating_save(order):
    for i in range(1, RATING_SLOTS + 1):
        name, key = 'district.rating.%d' % i, order[i - 1] if i <= len(order) else ''
        if skin_string(name) != key:
            set_string(name, key)


def rating_bool(key):
    """(skin bool, True = the bool hides the source)"""
    if key in RATING_OFF:
        return 'district.rating.show.%s' % key, False
    return 'district.rating.hide.%s' % key, True


def rating_shown(key):
    name, hides = rating_bool(key)
    return xbmc.getCondVisibility('Skin.HasSetting(%s)' % name) != hides


def rating_chosen():
    """The ratings switched on, in their order, without the awards: place 1, 2, ..."""
    return [key for key in rating_order() if key not in RATING_AWARDS and rating_shown(key)]


def rating_choose(chosen):
    """Put these ratings in the first places and switch the others off. One that was just dropped goes to the end: a title
    without one of the chosen ratings shows the next one it has (Includes_VideoInfo.xml, VidInfo_RatingFlags)."""
    before = rating_chosen()
    rest = [key for key in rating_order() if key not in RATING_AWARDS and key not in chosen]
    rest = [key for key in rest if key not in before] + [key for key in rest if key in before]
    rating_save(chosen + rest + list(RATING_AWARDS))
    for key in chosen + rest:
        name, hides = rating_bool(key)
        if rating_shown(key) != (key in chosen):
            builtin(('Skin.SetBool(%s)' if (key in chosen) != hides else 'Skin.Reset(%s)') % name)
    # fewer chosen than there are places: nothing fills in
    full = len(chosen) >= RATING_MAX
    builtin('Skin.Reset(district.rating.nofill)' if full else 'Skin.SetBool(district.rating.nofill)')


def rating_migrate():
    chosen = rating_chosen()
    if len(chosen) > RATING_MAX and 'myanimelist' in chosen:  # only anime have it
        chosen.remove('myanimelist')
    rating_choose(chosen[:RATING_MAX])
    builtin('Skin.Reset(district.rating.max6)')
    builtin('Skin.SetBool(district.rating.places)')


def place_choose(place, chosen, choices):
    """Settings: the list for one place of a row (choices: key, name, second line, picture; names and lines are strings or
    their numbers). Changes chosen and returns the place that has the choice now, 0 = nothing changed."""
    current = chosen[place - 1] if place <= len(chosen) else ''
    keys, rows = [], []
    for key, name, text, picture in choices:
        if key in chosen and not current:
            continue  # a free place: only what is not in the row yet
        text = loc(text)
        if key in chosen and key != current:
            text = loc(31894) % (chosen.index(key) + 1)
        li = xbmcgui.ListItem(name if isinstance(name, str) else loc(name), text)
        li.setArt({'icon': picture, 'thumb': picture})
        keys.append(key)
        rows.append(li)
    if current:
        keys.append('')
        rows.append(xbmcgui.ListItem(loc(31895)))
    choice = xbmcgui.Dialog().select('%s %d' % (loc(31872), place), rows, useDetails=True,
                                     preselect=keys.index(current) if current else 0)
    if choice < 0 or keys[choice] == current:
        return 0
    key = keys[choice]
    if not key:
        chosen.remove(current)
    elif key in chosen:  # swap the two places
        other = chosen.index(key)
        chosen[place - 1], chosen[other] = key, current
    elif current:
        chosen[place - 1] = key
    else:  # a free place: the first one
        chosen.append(key)
        return len(chosen)
    return place


def rating(place):
    if not 1 <= place <= RATING_MAX:
        return
    chosen = rating_chosen()[:RATING_MAX]
    place = place_choose(place, chosen, [(key, name, who, 'district/ratings/%s.png' % picture)
                                         for key, name, picture, who in RATING_CHOICES])
    if place:
        rating_choose(chosen)
        builtin('SetFocus(%d)' % (RATING_TILES + place))


SLOT_SCAN = 13  # saved orders may hold keys that were dropped later


def pill_order(kind):
    prefix, _tiles, choices = PILL_ROWS[kind]
    default = [choice[0] for choice in choices]
    stored = [skin_string('%s.%d' % (prefix, i)) for i in range(1, SLOT_SCAN + 1)]
    order = []
    for k in stored:
        if k in default and k not in order:
            order.append(k)
    if not order:
        return default
    # keys added after the order was saved go right after their neighbour in the default order
    for i, k in enumerate(default):
        if k not in order:
            prev = [d for d in default[:i] if d in order]
            order.insert(order.index(prev[-1]) + 1 if prev else 0, k)
    return order


def pill_shown(key):
    return not xbmc.getCondVisibility('Skin.HasSetting(%s)' % (PILL_HIDE % key))


def pill_chosen(kind):
    """The entries of the row that show, in their order: place 1, 2, ..."""
    return [key for key in pill_order(kind) if pill_shown(key)]


def pill_save(kind, chosen):
    """Put these entries in the first places of the row and hide the others"""
    prefix = PILL_ROWS[kind][0]
    order = chosen + [key for key in pill_order(kind) if key not in chosen]
    for i in range(1, SLOT_SCAN + 1):
        name, key = '%s.%d' % (prefix, i), order[i - 1] if i <= len(order) else ''
        if skin_string(name) != key:
            set_string(name, key)
    for key in order:
        if pill_shown(key) != (key in chosen):
            builtin(('Skin.Reset(%s)' if key in chosen else 'Skin.SetBool(%s)') % (PILL_HIDE % key))


def pill_pack():
    for kind in PILL_ROWS:
        pill_save(kind, pill_chosen(kind))


def pill(kind, place):
    _prefix, tiles, choices = PILL_ROWS[kind]
    if not 1 <= place <= len(choices):
        return
    chosen = pill_chosen(kind)
    place = place_choose(place, chosen, [(key, name, text, 'district/icons/%s.png' % picture)
                                         for key, name, text, picture in choices])
    if place:
        pill_save(kind, chosen)
        builtin('SetFocus(%d)' % (tiles + place))


def main(args):
    if not args:
        return
    parts = args[0].split(':')
    if parts[0] == 'menu' and len(parts) == 2 and parts[1] == 'migrate':
        nav_migrate()
    elif parts[0] == 'menu' and len(parts) == 2:
        menu(int(parts[1]))
    elif parts[0] == 'rating' and len(parts) == 2 and parts[1] == 'migrate':
        rating_migrate()
    elif parts[0] == 'rating' and len(parts) == 2:
        rating(int(parts[1]))
    elif parts[0] == 'pill' and len(parts) == 2 and parts[1] == 'pack':
        pill_pack()
    elif parts[0] in PILL_ROWS and len(parts) == 2:
        pill(parts[0], int(parts[1]))
    elif parts[0] == 'probe':
        probe()
    elif parts[0] == 'move' and len(parts) == 4:
        move(parts[1], int(parts[2]), parts[3])
    elif parts[0] == 'remove' and len(parts) == 3:
        remove(parts[1], int(parts[2]))
    elif parts[0] == 'reset' and len(parts) == 2:
        reset_source(parts[1])
    elif parts[0] == 'row' and len(parts) == 2 and parts[1].isdigit():
        row_options(int(parts[1]))
    elif parts[0] == 'row' and len(parts) == 2 and parts[1] == 'add':
        row_add()
    elif parts[0] == 'source' and len(parts) == 2:
        source_options(parts[1])
    elif parts[0] == 'cmenu' and len(parts) >= 2:
        if parts[1] == 'add':
            cmenu_add()
        elif parts[1] == 'edit' and len(parts) == 3 and parts[2].isdigit():
            cmenu_edit(int(parts[2]))


if __name__ == '__main__':
    main(sys.argv[1:])
