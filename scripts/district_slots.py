"""Order of the main menu, the ratings row, the info line and the custom rows / menu items.

RunScript(special://skin/scripts/district_slots.py,<arg>)
  menu:<n>                    choose the entry for place n of the main menu
  menu:pack                   main menu: the chosen entries in the first places
  menu:migrate                complete a saved order from before a button was added (Home's onload)
  rating:<n>                  choose the rating for place n (1 to RATING_MAX) of the ratings row
  rating:migrate              chosen ratings in the first places (no more than RATING_MAX), awards last
  remove:CustomRow:<n>        clear custom row n, the rows after it move up one slot
  reset:<Hero|CardC>          the Home spotlight / the fixed row shows the skin's own choice again
  row:<n>                     place n of the own widgets: choose what a new one shows, or the options of the one there
  source:<Hero|CardC>         what the Home spotlight / the fixed row shows
  cmenu:<n>                   place n of the own menu items: choose what a new one opens, or the options of the one there
  pill:<n> / pill2:<n>        choose what place n of the info line's row 1 / row 2 shows (Home, library, info page, video OSD)
  pill:pack                   info line: the chosen entries of both rows in the first places
  pill:stars                  info line: the stars on or off; they take the last place of row 2
  info:<n> / pinfo:<n>        choose the widget in place n of the info page of a film or show / of a person
  info:pack                   info page: the chosen widgets of both in the first places
  osd:<n>                     choose the row in place n below the buttons of the Video OSD
  probe                       check which plugin custom rows have their add-on installed
"""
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
from district_common import builtin, loc, rpc, skin_string  # noqa: E402
from district_nav import NAV_NAMES  # noqa: E402

NAV_DEFAULT = list(NAV_NAMES)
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
NAV_FIXED = ('home',)  # always in the menu, only its place can change
NAV_TILES = 9770  # settings: the tile of place n is NAV_TILES + n
# the entries to choose from: key, name, what it opens, picture (as Dlg_NIcon<n>, Includes_Settings.xml)
NAV_CHOICES = [
    ('home', 31408, 31791, 'home_l'), ('films', 31331, 31792, 'film_l'), ('shows', 31332, 31793, 'tv_l'),
    ('livetv', 31201, 31794, 'antenna_l'), ('weather', 8, 31795, 'sun_l'), ('radio', 19021, 31796, 'radio_l'),
    ('music', 31305, 31797, 'music_l'), ('musicvideos', 20389, 31798, 'musicvideo_l'), ('pictures', 1, 31799, 'picture_l'),
    ('games', 15016, 31800, 'gamepad_l'), ('programs', 10001, 31801, 'app_l'), ('videoaddons', 1037, 31801, 'addon_l'),
    ('musicaddons', 1038, 31801, 'addon_l'), ('pictureaddons', 1039, 31801, 'addon_l'),
    ('gameaddons', 35049, 31801, 'addon_l'), ('favourites', 10134, 31802, 'star_l'), ('files', 744, 31803, 'folder_l'),
]
SLOT_FIELDS = ['Path', 'Label', 'Target', 'Icon', 'Addon', 'Art', 'Hidden', 'SortBy', 'SortOrder', 'Limit',
               'Text', 'Caption', 'More']
KIND_SLOTS = {'CustomRow': 10}  # scripts/district_rowsgen.py, MAX_ROWS
ROW_TILES = 9730  # settings: the tile of row n is ROW_TILES + n (scripts/district_rowsgen.py)
SOURCES = ('Hero', 'CardC')  # own sources of the Home spotlight and the fixed row (Skin.String(CustomRow.<name>.*))
# format and caption of the fixed row (Includes_Home.xml: Home_LandC, Home_CaptionTitleC): landscape images and the title
# unless set otherwise
CARD_KEYS = {'CardC': 'C'}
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
# rows of places in the settings: order prefix, hide setting, tile of place n = tiles + n, default order: key, name, what it
# shows, picture. The two rows of the info line, the widgets on the info page of a film or show and of a person
# (Includes_VideoInfo.xml, VidInfo_TitlePlace / VidInfo_PersonPlace), the rows of the Video OSD (Includes_OSD_District.xml,
# DSOSD_CastRow)
PLACE_ROWS = {
    'pill': ('district.pill', 'district.hero.hide.%s', 9630, [
        ('res', 31131, 31924, 'resolution_l'), ('hdr', 31132, 31925, 'sun_l'), ('audio', 31133, 31926, 'audio_l'),
        ('atmos', 'Dolby Atmos', 31927, 'surround_l'),
    ]),
    'pill2': ('district.pill2', 'district.hero.hide.%s', 9640, [
        ('runtime', 31134, 31928, 'clock_l'), ('age', 31135, 31929, 'age_l'), ('year', 31136, 31930, 'calendar_l'),
        ('genre', 31140, 31931, 'tag_l'), ('end', 31659, 31932, 'flag_l'),
    ]),
    'info': ('district.info.order', 'district.info.hide.%s', 9749, [
        ('cast', 31372, 31912, 'person_l'), ('crew', 31820, 31902, 'clapper_l'),
        ('set', 31821, 31903, 'stack_l'), ('recs', 31822, 31904, 'thumb_l'),
        ('similar', 31823, 31905, 'similar_l'), ('videos', 31824, 31906, 'play_l'),
        ('images', 31825, 31907, 'picture_l'), ('reviews', 31826, 31908, 'chat_l'),
    ]),
    'pinfo': ('district.info.porder', 'district.info.hide.%s', 9757, [
        ('pmovies', 31331, 31909, 'film_l'), ('ptv', 31332, 31910, 'tv_l'),
        ('pcrew', 31851, 31911, 'camera_l'),
    ]),
    'osd': ('district.osd.order', 'district.osd.hide.%s', 9760, [
        ('cast', 31372, 31912, 'person_l'), ('crew', 31820, 31902, 'clapper_l'),
        ('chapters', 31614, 31158, 'film_l'),
    ]),
}
PLACE_FIXED = {'info': ('cast',)}  # always on its page, only its place can change
PLACE_LAND = 'district.info.land.%s'  # the row shows landscape images instead of posters
PLACE_FORMATS = ('set', 'recs', 'similar', 'pmovies', 'ptv', 'pcrew')  # the rows that have both


def set_string(name, value):
    if value:
        # quoted so commas, brackets and quotes inside a stored command survive Kodi's parameter split
        builtin('Skin.SetString(%s,"%s")' % (name, value.replace('\\', '\\\\').replace('"', '\\"')))
    else:
        builtin('Skin.Reset(%s)' % name)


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
    # place 1 last: while it is empty the default order counts (DS_NavIs<n>_<key>). Set first, all other places would be
    # empty for a moment, the settings' tile in focus would go and the focus with it to another category
    for i, key in reversed(list(enumerate(order, 1))):
        if skin_string('district.nav.%d' % i) != key:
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


def nav_choose(chosen):
    """Put these entries in the first places of the menu and switch the others off"""
    save_nav(chosen + [key for key in nav_order() if key not in chosen])
    for key in NAV_BOOL:
        if nav_shown(key) != (key in chosen):
            nav_toggle(key)


def nav_chosen():
    """The entries switched on, in their order: place 1, 2, ..."""
    return [key for key in nav_order() if nav_shown(key)]


def menu(place):
    if not 1 <= place <= len(NAV_CHOICES):
        return
    chosen = nav_chosen()
    place = place_choose(place, chosen, [(key, name, text, 'district/icons/%s.png' % picture)
                                         for key, name, text, picture in NAV_CHOICES], NAV_FIXED)
    if place:
        nav_choose(chosen)
        builtin('SetFocus(%d)' % (NAV_TILES + place))


def read_slot(kind, num):
    return {f: skin_string('%s.%d.%s' % (kind, num, f)) for f in SLOT_FIELDS}


def write_slot(kind, num, values):
    for f in SLOT_FIELDS:
        set_string('%s.%d.%s' % (kind, num, f), values.get(f, ''))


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


def reset_source(name):
    """the Home spotlight / a card goes back to the skin's own contextual choice; whether and how it shows stays"""
    if name not in SOURCES:
        return
    for f in SLOT_FIELDS:
        if f in ('Hidden', 'Text', 'More'):
            continue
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


# how a widget is sorted: Kodi's name for it (<content sortby>), its name, the usual order, what descending / ascending mean.
# Not set: the default of the widget (sort_default)
SORTS = [
    ('dateadded', 570, 'descending', 31037, 31045), ('title', 556, 'ascending', 'Z \u2013 A', 'A \u2013 Z'),
    ('year', 562, 'descending', 31037, 31045), ('rating', 563, 'descending', 31069, 31070),
    ('lastplayed', 568, 'descending', 31037, 31045), ('time', 180, 'descending', 31071, 31073),
    ('random', 590, '', '', ''),
]
LIMITS = (5, 10, 15, 20, 25, 30, 40, 50, 100)
LIMIT_POSTER = 10  # at least so many posters: they fill a row (landscape images: 5). A stored 5 counts as 10 there (Home_CardLimitC, CustomRow_Limit<n>)
LIMIT_DEFAULT = {'Hero': 10, 'CardC': 20}  # Includes_Home.xml, Home_HeroLimit, Home_CardLimitC
LIMIT_ROW = 40  # an own widget (scripts/district_rowsgen.py, CustomRow_Limit<n>)


def text_of(value):
    return loc(value) if isinstance(value, int) else value


def sort_default(name):
    """what the widget does while nothing is chosen: an own source keeps its order (Home_HeroSort, Home_CardSortC)"""
    if name not in SOURCES or skin_string('CustomRow.%s.Path' % name):
        return loc(31074)
    return loc(590 if name == 'Hero' else 570)


def sort_current(name):
    """the chosen entry of SORTS, None = the default"""
    key = skin_string('CustomRow.%s.SortBy' % name)
    return next((sort for sort in SORTS if sort[0] == key), None)


def sort_order(name, sort):
    order = skin_string('CustomRow.%s.SortOrder' % name) or sort[2]
    return order, text_of(sort[3] if order == 'descending' else sort[4])


def limit_default(name):
    return LIMIT_DEFAULT.get(name, LIMIT_ROW)


def format_key(name):
    return 'district.rowart.' + CARD_KEYS[name] if name in CARD_KEYS else 'CustomRow.%s.Art' % name


def caption_key(name):
    return 'district.caption.' + CARD_KEYS[name] if name in CARD_KEYS else 'CustomRow.%s.Caption' % name


def on_off(value):
    return loc(31548 if value else 31072)


def look_options(name):
    """format and text of a row (Includes_Home.xml, Home_TextC; district_rowsgen.py, Home_TextCustom<n>)"""
    text = skin_string('CustomRow.%s.Text' % name) != 'off'
    options = [format_option(format_key(name)), ('text', 31088, loc(31035) % on_off(text), 'caption_l')]
    if text:
        key = caption_key(name)
        options.append(('caption:' + key, 31161 if skin_string(key) == 'info' else 31171, 31815, 'edit_l'))
    return options


def hide_option(name):
    if skin_string('CustomRow.%s.Hidden' % name):
        return ('hide', 31785, 31811, 'eye_l')
    return ('hide', 31784, 31810, 'eyeoff_l')


def limit_choices(name):
    """the numbers to choose from: a row of posters starts with LIMIT_POSTER, the spotlight has no row"""
    if name == 'Hero' or format_land(format_key(name)):
        return LIMITS
    return tuple(count for count in LIMITS if count >= LIMIT_POSTER)


def limit_current(name):
    value = skin_string('CustomRow.%s.Limit' % name)
    return max(int(value), limit_choices(name)[0]) if value.isdigit() else 0


def content_options(name):
    """the options for what a widget shows of its source: sorting, its order, how many titles"""
    sort = sort_current(name)
    options = [('sort', 31018, loc(31035) % (loc(sort[1]) if sort else sort_default(name)), 'sort_l')]
    if sort and sort[2]:
        options.append(('order', 31023, loc(31035) % sort_order(name, sort)[1], 'order_l'))
    options.append(('limit', 31033, loc(31035) % (limit_current(name) or limit_default(name)), 'stack_l'))
    if name != 'Hero':
        more = skin_string('CustomRow.%s.More' % name) != 'off'
        options.append(('more', 31094, '%s  \u00b7  %s' % (loc(31035) % on_off(more), loc(31119)), 'cards_l'))
    return options


def content_run(name, action):
    """True when action was one of content_options or the text of look_options: the options open again, the next one may follow"""
    prefix = 'CustomRow.%s.' % name
    if action == 'sort':
        sort = sort_current(name)
        rows = [xbmcgui.ListItem(loc(31075), sort_default(name))]
        rows += [xbmcgui.ListItem(loc(entry[1]), text_of(entry[3] if entry[2] == 'descending' else entry[4])) for entry in SORTS]
        choice = xbmcgui.Dialog().select(loc(31018), rows, useDetails=True, preselect=SORTS.index(sort) + 1 if sort else 0)
        if choice >= 0:
            key, order = (SORTS[choice - 1][0], SORTS[choice - 1][2]) if choice else ('', '')
            if key != (sort[0] if sort else ''):  # the same one again keeps its order
                set_string(prefix + 'SortOrder', order)
                set_string(prefix + 'SortBy', key)
    elif action == 'order':
        sort = sort_current(name)
        if sort and sort[2]:
            order = sort_order(name, sort)[0]
            set_string(prefix + 'SortOrder', 'ascending' if order == 'descending' else 'descending')
    elif action == 'limit':
        now, limits = limit_current(name), limit_choices(name)
        rows = ['%s (%d)' % (loc(31075), limit_default(name))] + [str(count) for count in limits]
        choice = xbmcgui.Dialog().select(loc(31033), rows, preselect=limits.index(now) + 1 if now in limits else 0)
        if choice >= 0:
            set_string(prefix + 'Limit', str(limits[choice - 1]) if choice else '')
    elif action in ('more', 'text'):  # on unless stored 'off'
        key = prefix + action.capitalize()
        set_string(key, '' if skin_string(key) == 'off' else 'off')
    else:
        return False
    return True


def option_choose(heading, options, last=''):
    """Settings: the options of one place (action, name, second line, picture; names and lines are strings or their
    numbers; last: the action the focus starts on). Returns the chosen action, '' = none."""
    rows = []
    for _action, name, text, picture in options:
        li = xbmcgui.ListItem(name if isinstance(name, str) else loc(name), text if isinstance(text, str) else loc(text))
        picture = 'district/icons/%s.png' % picture
        li.setArt({'icon': picture, 'thumb': picture})
        rows.append(li)
    actions = [option[0] for option in options]
    choice = xbmcgui.Dialog().select(heading, rows, useDetails=True, preselect=actions.index(last) if last in actions else -1)
    return actions[choice] if choice >= 0 else ''


def source_choices():
    """the options every place starts with: browse, a favourite"""
    options = [('pick', 31806, 31945, 'folder_l')]
    if favourites():
        options.append(('fav', 31946, 31807, 'star_l'))
    return options


def swap_choose(place, items, text=31894):
    """Settings: the place that swaps with this one or that it moves to (items: name and picture of the taken places; text:
    their second line), 0 = none"""
    others = [n for n in range(1, len(items) + 1) if n != place]
    rows = []
    for n in others:
        name, picture = items[n - 1]
        li = xbmcgui.ListItem(name, loc(text) % n)
        li.setArt({'icon': picture, 'thumb': picture})
        rows.append(li)
    choice = xbmcgui.Dialog().select(items[place - 1][0], rows, useDetails=True)
    return others[choice] if choice >= 0 else 0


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
        set_string(key, 'poster' if format_land(key) else 'landscape')
    elif action.startswith('caption:'):
        key = action[8:]
        set_string(key, '' if skin_string(key) == 'info' else 'info')


def format_land(key):
    """landscape images or posters: the fixed row is landscape unless stored 'poster' (Home_LandC), an own widget only
    when stored 'landscape' (Home_LandCustom<n>; new ones start with it)"""
    value = skin_string(key)
    return value != 'poster' if key.startswith('district.rowart.') else value == 'landscape'


def format_text(land):
    """what switches between posters and landscape images: name, second line, picture"""
    return (31139, 31808, 'poster_l') if land else (31138, 31809, 'landscape_l')


def format_option(key):
    return ('format:' + key, *format_text(format_land(key)))


def row_used():
    """the number of used custom rows: they are packed from slot 1"""
    for n in range(1, KIND_SLOTS['CustomRow'] + 1):
        if not skin_string('CustomRow.%d.Path' % n):
            return n - 1
    return KIND_SLOTS['CustomRow']


def row_place(num):
    """place num of the own widgets (Skin settings > Widgets)"""
    used = row_used()
    if 1 <= num <= used:
        row_options(num, used)
    elif num <= KIND_SLOTS['CustomRow']:
        row_add(used + 1)


def row_options(num, used, last=''):
    """options of used custom row num"""
    label = skin_string('CustomRow.%d.Label' % num) or loc(31951)
    options = source_choices() + [('rename', 31947, label, 'edit_l')]
    options.append(hide_option(num))
    options += look_options(str(num)) + content_options(str(num))
    if used > 1:
        options.append(('move', 31076, 31078, 'order_l'))
        options.append(('swap', 31812, 31813, 'swap_l'))
    if used < KIND_SLOTS['CustomRow']:
        options.append(('copy', 31083, 31084, 'stack_l'))
    options.append(('remove', 31032, 31814, 'trash_l'))
    action = option_choose('%s %d  \u00b7  %s' % (loc(31872), num, label), options, last)
    if content_run(str(num), action):
        row_options(num, used, action)
    elif action == 'remove':
        remove('CustomRow', num)
    elif action in ('swap', 'move', 'copy'):
        rows = [read_slot('CustomRow', n) for n in range(1, used + 1)]
        order = list(rows)
        if action == 'copy':
            other = num + 1
            order.insert(num, rows[num - 1])
        else:
            other = swap_choose(num, [(row['Label'] or loc(31951), row['Icon'] or 'district/icons/cards_l.png') for row in rows],
                                31894 if action == 'swap' else 31079)
            if not other:
                return
            if action == 'swap':
                order[num - 1], order[other - 1] = order[other - 1], order[num - 1]
            else:
                order.insert(other - 1, order.pop(num - 1))
        for n, row in enumerate(order, 1):
            if n > used or row != rows[n - 1]:
                write_slot('CustomRow', n, row)
        builtin('SetFocus(%d)' % (ROW_TILES + other))
    elif action:
        row_run(str(num), action)


def source_options(name, last=''):
    """what the Home spotlight / the fixed row shows: an own source, its name, format and caption (fixed row), or
    the skin's choice"""
    if name not in SOURCES:
        return
    options = source_choices()
    has = bool(skin_string('CustomRow.%s.Path' % name))
    if has and name != 'Hero':
        options.append(('rename', 31947, skin_string('CustomRow.%s.Label' % name), 'edit_l'))
    if name in CARD_KEYS:
        options.append(hide_option(name))
        options += look_options(name)
    options += content_options(name)
    if has:
        options.append(('reset', 31167, 31817, 'back_l'))
    action = option_choose(row_heading(name), options, last)
    if content_run(name, action):
        source_options(name, action)
    elif action:
        row_run(name, action)


def row_add(num):
    """a free place: what the new row shows"""
    action = option_choose('%s %d' % (loc(31872), num), source_choices())
    # District: a new widget shows landscape images by default (Poster in its options)
    if action and row_run(str(num), action):
        set_string('CustomRow.%d.Art' % num, 'landscape')
        builtin('SetFocus(%d)' % (ROW_TILES + num))


# own main menu items: up to CMENU_SLOTS, packed from 1, in Skin.String(CustomMenu.<n>.Path / Label / ...).
# Home holds a pill for every slot (Includes_CustomRowsGenerated.xml), so nothing here needs a skin reload.
CMENU_SLOTS = 10  # scripts/district_rowsgen.py, MAX_PILLS
CMENU_TILES = 9680  # settings: the tile of item n is CMENU_TILES + n (scripts/district_rowsgen.py)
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
    if focus is not None:
        builtin('SetFocus(%d)' % (CMENU_TILES + focus + 1))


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
    return rpc('Favourites.GetFavourites',
               {'properties': ['window', 'windowparameter', 'path', 'thumbnail']}).get('favourites') or []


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


def cmenu_place(num):
    """place num of the own menu items (Skin settings > Menu bar)"""
    items = cmenu_load()
    if 1 <= num <= len(items):
        cmenu_edit(num, items)
    elif len(items) < CMENU_SLOTS:
        action = option_choose('%s %d' % (loc(31872), len(items) + 1), source_choices())
        if action == 'pick':
            cmenu_pick('new')
        elif action == 'fav':
            cmenu_favourite(None)


def cmenu_edit(num, items):
    """options of own menu item num (1-based)"""
    index = num - 1
    item = items[index]
    label = item['label'] or loc(31987)
    options = source_choices() + [('rename', 31947, label, 'edit_l')]
    if len(items) > 1:
        options.append(('swap', 31812, 31813, 'swap_l'))
    options.append(('remove', 31032, 31814, 'trash_l'))
    action = option_choose('%s %d  \u00b7  %s' % (loc(31872), num, label), options)
    if action == 'pick':
        cmenu_pick(num)
    elif action == 'fav':
        cmenu_favourite(index)
    elif action == 'rename':
        name = xbmcgui.Dialog().input(loc(31947), item['label'])
        if name:
            item['label'] = name
            cmenu_save(items, index)
    elif action == 'remove':
        items.pop(index)
        cmenu_save(items, index)
    elif action == 'swap':
        other = swap_choose(num, [(i['label'] or loc(31987), i['icon'] or 'district/icons/app_l.png') for i in items])
        if other:
            items[index], items[other - 1] = items[other - 1], items[index]
            cmenu_save(items, other - 1)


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


def place_choose(place, chosen, choices, fixed=(), option=None):
    """Settings: the list for one place of a row (choices: key, name, second line, picture; names and lines are strings or
    their numbers; fixed: the keys that never leave the row; option: name, second line and picture of a setting of the
    entry that has the place). Changes chosen and returns the place that has the choice now, 0 = nothing changed,
    -1 = the option."""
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
    if option:
        li = xbmcgui.ListItem(loc(option[0]), loc(option[1]))
        li.setArt({'icon': option[2], 'thumb': option[2]})
        keys.append(None)
        rows.append(li)
    if current and current not in fixed:
        keys.append('')
        rows.append(xbmcgui.ListItem(loc(31895)))
    choice = xbmcgui.Dialog().select('%s %d' % (loc(31872), place), rows, useDetails=True,
                                     preselect=keys.index(current) if current else 0)
    if choice < 0 or keys[choice] == current:
        return 0
    key = keys[choice]
    if key is None:
        return -1
    if not key:
        chosen.remove(current)
    elif key in chosen:  # swap the two places
        other = chosen.index(key)
        chosen[place - 1], chosen[other] = key, current
    elif current in fixed:  # it stays, one place further on
        chosen.insert(place - 1, key)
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


def places_order(kind):
    prefix, _hide, _tiles, choices = PLACE_ROWS[kind]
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


def places_shown(kind, key):
    return not xbmc.getCondVisibility('Skin.HasSetting(%s)' % (PLACE_ROWS[kind][1] % key))


def places_chosen(kind):
    """The entries of the row that show, in their order: place 1, 2, ..."""
    return [key for key in places_order(kind) if places_shown(kind, key)]


def places_save(kind, chosen):
    """Put these entries in the first places of the row and hide the others"""
    prefix, hide = PLACE_ROWS[kind][:2]
    order = chosen + [key for key in places_order(kind) if key not in chosen]
    for i in range(1, SLOT_SCAN + 1):
        name, key = '%s.%d' % (prefix, i), order[i - 1] if i <= len(order) else ''
        if skin_string(name) != key:
            set_string(name, key)
    for key in order:
        if places_shown(kind, key) != (key in chosen):
            builtin(('Skin.Reset(%s)' if key in chosen else 'Skin.SetBool(%s)') % (hide % key))


# row 2 of the info line has a place less than entries: the last one is for the genre or the end time. With the stars in front
# of the row it is off; what it showed is kept in STARS_KEPT until the stars go
PLACE_MAX = {'pill2': 4}
PLACE_ONLY = {('pill2', 4): ('genre', 'end')}
STARS = 'district.hero.show.stars'
STARS_KEPT = 'district.pill2.kept'


def places_max(kind):
    most = PLACE_MAX.get(kind, len(PLACE_ROWS[kind][3]))
    return most - 1 if kind == 'pill2' and xbmc.getCondVisibility('Skin.HasSetting(%s)' % STARS) else most


def places_pack(*kinds):
    for kind in kinds:
        chosen, most = places_chosen(kind), places_max(kind)
        if kind == 'pill2' and len(chosen) > most:
            set_string(STARS_KEPT, chosen[most])
        places_save(kind, chosen[:most])


def stars():
    chosen = places_chosen('pill2')
    last = PLACE_MAX['pill2'] - 1
    if xbmc.getCondVisibility('Skin.HasSetting(%s)' % STARS):
        kept = skin_string(STARS_KEPT)
        builtin('Skin.Reset(%s)' % STARS)
        # its place is free again: what was there, or the other one when that has another place by now
        back = [key for key in (kept, *PLACE_ONLY['pill2', 4]) if key not in chosen] if kept else []
        places_save('pill2', chosen[:last] + back[:1])
        set_string(STARS_KEPT, '')
    else:
        set_string(STARS_KEPT, chosen[last] if len(chosen) > last else '')
        builtin('Skin.SetBool(%s)' % STARS)
        places_save('pill2', chosen[:last])


def places(kind, place):
    _prefix, _hide, tiles, choices = PLACE_ROWS[kind]
    most = places_max(kind)
    if not 1 <= place <= most:
        return
    chosen = places_chosen(kind)[:most]
    only = PLACE_ONLY.get((kind, place), ())
    if place > len(chosen) and all(key in chosen for key in only):
        only = ()  # both have another place
    elif only:  # what has the place now stays in the list
        only += tuple(chosen[place - 1:place])
    option, setting = None, ''
    if place <= len(chosen) and chosen[place - 1] in PLACE_FORMATS:
        setting = PLACE_LAND % chosen[place - 1]
        name, text, picture = format_text(xbmc.getCondVisibility('Skin.HasSetting(%s)' % setting))
        option = name, text, 'district/icons/%s.png' % picture
    place = place_choose(place, chosen, [(key, name, text, 'district/icons/%s.png' % picture)
                                         for key, name, text, picture in choices if not only or key in only], PLACE_FIXED.get(kind, ()), option)
    if place < 0:
        builtin('Skin.ToggleSetting(%s)' % setting)
    elif place:
        places_save(kind, chosen)
        builtin('SetFocus(%d)' % (tiles + place))


def main(args):
    if not args:
        return
    parts = args[0].split(':')
    if parts[0] == 'menu' and len(parts) == 2 and parts[1] == 'migrate':
        nav_migrate()
    elif parts[0] == 'menu' and len(parts) == 2 and parts[1] == 'pack':
        nav_choose(nav_chosen())
    elif parts[0] == 'menu' and len(parts) == 2:
        menu(int(parts[1]))
    elif parts[0] == 'rating' and len(parts) == 2 and parts[1] == 'migrate':
        rating_migrate()
    elif parts[0] == 'rating' and len(parts) == 2:
        rating(int(parts[1]))
    elif parts[0] == 'pill' and len(parts) == 2 and parts[1] == 'pack':
        places_pack('pill', 'pill2')
    elif parts[0] == 'pill' and len(parts) == 2 and parts[1] == 'stars':
        stars()
    elif parts[0] == 'info' and len(parts) == 2 and parts[1] == 'pack':
        places_pack('info', 'pinfo')
    elif parts[0] in PLACE_ROWS and len(parts) == 2:
        places(parts[0], int(parts[1]))
    elif parts[0] == 'probe':
        probe()
    elif parts[0] == 'remove' and len(parts) == 3:
        remove(parts[1], int(parts[2]))
    elif parts[0] == 'reset' and len(parts) == 2:
        reset_source(parts[1])
    elif parts[0] == 'row' and len(parts) == 2:
        row_place(int(parts[1]))
    elif parts[0] == 'source' and len(parts) == 2:
        source_options(parts[1])
    elif parts[0] == 'cmenu' and len(parts) == 2:
        cmenu_place(int(parts[1]))


if __name__ == '__main__':
    main(sys.argv[1:])
