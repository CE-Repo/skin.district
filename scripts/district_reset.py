"""Skin settings: OK on a category puts its settings back to their defaults, after a question.

RunScript(special://skin/scripts/district_reset.py,<category>)

category: its key in SkinSettings.xml (Dlg_SkinCategory). The defaults are those of a new installation (Home.xml sets the
ones that are not simply empty, once). What a switch has changed outside the skin's own settings goes back with it.
"""
import os
import sys

import xbmc
import xbmcgui

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import district_accent  # noqa: E402
import district_ground  # noqa: E402
from district_slots import (CARD_KEYS, CMENU_FIELDS, CMENU_SLOTS, KIND_SLOTS, NAV_BOOL, NAV_DEFAULT,  # noqa: E402
                            PLACE_FIXED, PLACE_FORMATS, PLACE_LAND, PLACE_ROWS, RATING_DEFAULT, RATING_SLOTS, SLOT_FIELDS,
                            SLOT_SCAN, SOURCES, builtin, cmenu_load, loc, rating_bool, rating_migrate, row_used, skin_string)

EVERYTHING = 'motion'  # the category with the row that resets all of them
NAMES = {
    'colours': 31115, 'display': 31116, 'spotlight': 31117, 'snow': 31487, 'playback': 31755, 'search': 31118,
    'online': 31119, 'menu': 31330, 'rows': 31173, 'inforows': 31828, 'ratings': 31886, 'hero': 31129, EVERYTHING: 31059,
}


def places(kind):
    """The saved order of a row of places"""
    return ['%s.%d' % (PLACE_ROWS[kind][0], n) for n in range(1, SLOT_SCAN + 1)]


def hides(kind):
    """The switches that hide the entries of a row of places"""
    _prefix, hide, _tiles, choices = PLACE_ROWS[kind]
    return [hide % choice[0] for choice in choices if choice[0] not in PLACE_FIXED]


# The settings of each category. Switches and strings apart: asking Kodi for a switch as a string (or the other way
# round) makes one of that name, and Skin.Reset would then only find that one
SWITCHES = {
    'display': ['district.title.text', 'district.hero.desat', 'district.lib.noblur', 'district.playnext', 'district.spoiler',
                'district.spoiler.img', 'district.rain'],
    'spotlight': ['district.hero.stay', 'district.hero.hidebuttons', 'district.hero.hideposter', 'district.trailer',
                  'district.home.postertext', 'district.home.hidelandtext', 'district.home.noambient'],
    'playback': ['district.osd.text'],
    'search': ['district.search.nokeyboard', 'district.kb.nosuggest'],
    'online': ['district.tmdbh.off'],
    'menu': ['HideMenu.Search'] + [name for name, _hides in NAV_BOOL.values()],
    'inforows': hides('info') + hides('pinfo') + [PLACE_LAND % key for key in PLACE_FORMATS],
    'ratings': ['district.info.hide.ratings', 'district.home.hideratings', 'district.osd.hideratings', 'district.ratings.color',
                'district.rating.hide.top250'] + [rating_bool(key)[0] for key in RATING_DEFAULT],
    'hero': hides('pill') + hides('pill2') + ['district.hero.show.stars', 'district.hdr.dvclassic', 'district.runtime.minutes',
                                              'district.pill.yearonly'],
}
STRINGS = {
    'colours': ['district.colour.mode', 'district.colour.intensity', 'district.home.cardalpha', 'district.home.cardalpha.hex',
                'district.ring.alpha', 'district.ring.alpha.hex', 'district.btn.glass', 'district.btn.glass.hex'],
    'display': ['district.watchedmarkers'],
    'snow': ['district.snow.density', 'district.snow.speed', 'district.snow.start', 'district.snow.end', 'district.snow.range'],
    'spotlight': ['district.herorotate'],
    'playback': ['district.osdhide', 'district.osd.alpha', 'district.osd.alpha.hex', 'district.offsetbar'],
    'menu': ['district.nav.%d' % n for n in range(1, len(NAV_DEFAULT) + 1)]
            + ['CustomMenu.%d.%s' % (n, field) for n in range(1, CMENU_SLOTS + 1) for field in CMENU_FIELDS],
    'rows': ['CustomRow.%s.%s' % (name, field)
             for name in [*range(1, KIND_SLOTS['CustomRow'] + 1), *SOURCES] for field in SLOT_FIELDS]
            + ['district.%s.%s' % (what, key) for what in ('rowart', 'caption') for key in CARD_KEYS.values()],
    'inforows': places('info') + places('pinfo'),
    'ratings': ['district.rating.%d' % n for n in range(1, RATING_SLOTS + 1)],
    'hero': places('pill') + places('pill2'),
}
# switches that are on by default (Home.xml, district.defaults3 and 5)
ON = {'snow': 'district.nosnow', 'hero': 'district.hero.hide.end', 'display': 'district.playnext'}
# what goes with one of them when it is turned on
WITH_ON = {'district.playnext': 'RunScript(special://skin/scripts/district_next.py,on)'}
# what goes with a switch when it is turned off, as in its row of SkinSettings.xml
WITH = {
    'district.title.text': 'Skin.SetBool(TMDbHelper.EnableCrop)',
    'district.osd.text': 'Skin.SetBool(TMDbHelper.EnableCrop)',
    'district.hero.desat': 'Skin.Reset(TMDbHelper.EnableDesaturate)',
    'district.playnext': 'RunScript(special://skin/scripts/district_next.py,off)',
    'district.spoiler': 'RunScript(special://skin/scripts/district_spoiler.py,plot,off)',
    'district.spoiler.img': 'RunScript(special://skin/scripts/district_spoiler.py,still,off)',
}


def switched(name):
    return xbmc.getCondVisibility('Skin.HasSetting(%s)' % name)


def confirm(category):
    text = [loc(31943 if category == EVERYTHING else 31940)]
    if category == 'menu' and cmenu_load():
        text.append(loc(31941))
    elif category == 'rows' and row_used():
        text.append(loc(31942))
    # the focus is on Cancel
    return xbmcgui.Dialog().yesno(loc(NAMES[category]), '[CR][CR]'.join(text), nolabel=loc(222), yeslabel=loc(31756))


def reset(category):
    on = ON.get(category)
    for name in SWITCHES.get(category, ()):
        if name != on and switched(name):
            if name in WITH:
                builtin(WITH[name])
            builtin('Skin.Reset(%s)' % name)
    if on and not switched(on):
        if on in WITH_ON:
            builtin(WITH_ON[on])
        builtin('Skin.SetBool(%s)' % on)
    for name in STRINGS.get(category, ()):
        if skin_string(name):
            builtin('Skin.Reset(%s)' % name)
    if category == 'colours':
        if skin_string(district_accent.COLOUR):
            district_accent.reset()
        for mode, cfg in district_ground.MODES.items():
            if skin_string(cfg['colour']):
                district_ground.reset(mode)
        district_accent.recheck()
    elif category == 'online' and not skin_string('district.fanart.cycle'):  # on by default (district.defaults4)
        builtin('Skin.SetBool(TMDbHelper.EnableBlur)')
        builtin('Skin.SetString(district.fanart.cycle,on)')
    elif category == 'ratings':
        rating_migrate()


def reset_all():
    for name, command in WITH.items():
        if switched(name):
            builtin(command)
    builtin('Skin.ResetSettings')
    builtin('ReloadSkin()')


def main(args):
    category = args[0] if args else ''
    if category not in NAMES or not confirm(category):
        return
    if category == EVERYTHING:
        reset_all()
        return
    reset(category)
    xbmcgui.Dialog().notification(loc(NAMES[category]), loc(31944), time=3000, sound=False)


if __name__ == '__main__':
    main(sys.argv[1:])
