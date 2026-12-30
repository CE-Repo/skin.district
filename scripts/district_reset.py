"""Skin settings: OK on the name of a category puts its settings back to their defaults, after a question.

RunScript(special://skin/scripts/district_reset.py,<category>)

category: its key in SkinSettings.xml (Dlg_SkinTab, Dlg_SkinArea). The defaults are those of a new installation (Home.xml sets the
ones that are not simply empty, once). The spoiler protection has changed a setting of Kodi's: it goes back with it.

RunScript(special://skin/scripts/district_reset.py,area,<area>)

OK on the icon of an area: all its categories at once. area: one of AREAS.

RunScript(special://skin/scripts/district_reset.py,slider,<setting>)

OK on a slider: the same for it alone. setting: one of SLIDERS; at its default there is nothing to ask.
"""
import os
import sys

import xbmc
import xbmcgui

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import district_ground  # noqa: E402
import district_owncolour  # noqa: E402
import district_spoiler  # noqa: E402
from district_common import batch, builtin, loc, skin_string  # noqa: E402
from district_slots import (CARD_KEYS, CMENU_FIELDS, CMENU_SLOTS, KIND_SLOTS, NAV_BOOL, NAV_DEFAULT,  # noqa: E402
                            PLACE_FIXED, PLACE_FORMATS, PLACE_LAND, PLACE_ROWS, RATING_DEFAULT, RATING_SLOTS, SLOT_FIELDS,
                            SLOT_SCAN, SOURCES, STARS_KEPT, cmenu_load, rating_bool, rating_migrate, row_used)

EVERYTHING = 'all'  # the category with the row that resets all of them
NAMES = {
    'colours': (31115, 31404), 'osdcolours': (31115, 31146), 'mosdcolours': (31115, 31235), 'seekcolours': (31115, 31189),
    'background': (31992,), 'display': (31865,), 'weather': (31991,),
    'menu': (31330,), 'spotlight': (31117,), 'rows': (31173,), 'inforows': (31828,), 'hero': (31129,), 'ratings': (31886,),
    'osd': (31146,), 'mosd': (31235,), 'seek': (31189,), 'online': (31118,), EVERYTHING: (31059,),
}
# the pages with the colours of the OSDs: their key in district_ground.TARGETS and district_owncolour.OFFERED
OWN = {'osdcolours': 'osd', 'mosdcolours': 'mosd', 'seekcolours': 'seek'}

# the areas (Dlg_SkinIn_<area>, Includes_Settings.xml): their name and their categories
AREAS = {
    'colours': (31115, ('colours', 'osdcolours', 'mosdcolours', 'seekcolours')),
    'look': (31116, ('background', 'display', 'weather')),
    'home': (31142, ('menu', 'spotlight', 'rows')),
    'films': (31143, ('inforows', 'hero', 'ratings')),
    'player': (31878, ('osd', 'mosd', 'seek')),
}


def title(category):
    """What the question and the note call it: the colours of an OSD apart from the OSD itself"""
    return ': '.join(loc(part) for part in NAMES[category])


# the sliders: the heading of the question, and what goes with them
SLIDERS = {'district.%s.clear' % OWN[page]: ((lambda page=page: title(page)), ()) for page in OWN}
for _group, _keys in district_owncolour.OFFERED.items():
    for _key in _keys:
        for _name in district_owncolour.clearness(_group, _key)[-1:]:
            SLIDERS[_name] = ((lambda group=_group, key=_key: district_owncolour.title(group, key)), district_owncolour.clearness(_group, _key))


def places(kind):
    """The saved order of a row of places"""
    return ['%s.%d' % (PLACE_ROWS[kind][0], n) for n in range(1, SLOT_SCAN + 1)]


def hides(kind):
    """The switches that hide the entries of a row of places"""
    _prefix, hide, _tiles, choices = PLACE_ROWS[kind]
    return [hide % choice[0] for choice in choices if choice[0] not in PLACE_FIXED.get(kind, ())]


# The settings of each category. Switches and strings apart: asking Kodi for a switch as a string (or the other way
# round) makes one of that name, and Skin.Reset would then only find that one
SWITCHES = {
    'background': ['district.home.noambient', 'district.lib.noblur'],
    'display': ['district.title.text', 'district.spoiler', 'district.spoiler.img', 'district.plot.noscroll',
                'district.tag.scroll', 'district.tile.noscroll'],
    'spotlight': ['district.hero.stay', 'district.hero.nobuttons', 'district.trailer', 'district.hero.desat'],
    'osd': hides('osd') + ['district.osd.text', 'district.osd.notitle', 'district.osd.noposter', 'district.osd.noslogan',
                           'district.osd.noscroll', 'district.osd.chapter', 'district.osd.pauseinfo',
                           'district.osd.end', 'district.osd.badgesup', 'district.osd.badgesjoin'],
    'seek': ['district.seek.text', 'district.seek.notitle', 'district.seek.noplot', 'district.seek.noslogan',
             'district.seek.noscroll', 'district.seek.nobadges', 'district.seek.nochapter',
             'district.seek.end'],
    'mosd': ['district.mosd.nocover', 'district.mosd.noscroll'],
    'online': ['district.search.field', 'district.kb.nosuggest', 'district.tmdbh.off'],
    'weather': ['district.rain'],
    'menu': ['HideMenu.Search'] + [name for name, _hides in NAV_BOOL.values()]
            + ['district.clock.noday', 'district.clock.nodate', 'district.clock.noweather'],
    'inforows': hides('info') + hides('pinfo') + [PLACE_LAND % key for key in PLACE_FORMATS],
    'ratings': ['district.info.hide.ratings', 'district.home.hideratings', 'district.osd.hideratings', 'district.ratings.color',
                'district.osd.ratings.color',
                'district.rating.hide.top250'] + [rating_bool(key)[0] for key in RATING_DEFAULT],
    'hero': hides('pill') + hides('pill2') + ['district.hero.show.stars', 'district.runtime.minutes',
                                              'district.pill.yearonly'],
}
STRINGS = {
    'colours': district_owncolour.settings('own'),
    **{page: district_owncolour.settings(key) + ['district.%s.ground' % key, 'district.%s.clear' % key] for page, key in OWN.items()},
    'background': ['district.blurbg.size', 'district.blurbg.spot', 'district.blurbg.info', 'district.blurbg.blur'],
    'display': ['district.watchedmarkers', 'district.view.spotart'],
    'spotlight': ['district.herorotate'],
    'osd': places('osd') + ['district.osdhide', 'district.osd.corner', 'district.osd.time', 'district.osd.badgealign'],
    'seek': ['district.seek.corner', 'district.seek.time', 'district.seek.badgealign'],
    'mosd': ['district.mosd.title', 'district.mosd.corner', 'district.mosd.time', 'district.mosd.hide'],
    'weather': ['district.snow.density', 'district.snow.speed', 'district.snow.start', 'district.snow.end',
                'district.snow.range'],
    'menu': ['district.nav.%d' % n for n in range(1, len(NAV_DEFAULT) + 1)]
            + ['CustomMenu.%d.%s' % (n, field) for n in range(1, CMENU_SLOTS + 1) for field in CMENU_FIELDS],
    'rows': ['CustomRow.%s.%s' % (name, field)
             for name in [*range(1, KIND_SLOTS['CustomRow'] + 1), *SOURCES] for field in SLOT_FIELDS]
            + ['district.%s.%s' % (what, key) for what in ('rowart', 'caption') for key in CARD_KEYS.values()],
    'inforows': places('info') + places('pinfo'),
    'ratings': ['district.rating.%d' % n for n in range(1, RATING_SLOTS + 1)],
    'hero': places('pill') + places('pill2') + [STARS_KEPT],
}
# switches that are on by default (Home.xml, district.defaults3)
ON = {'weather': 'district.nosnow', 'hero': 'district.hero.hide.end'}
# what Home.xml does once, noted here: after a reset of everything it would do it again at its next start, with what was chosen since then
# (the OSDs would take over the new colours of the interface)
ONCE = ['district.defaults%d' % n for n in (2, 3, 4, 5, 6, 8, 9)]


def switched(name):
    return xbmc.getCondVisibility('Skin.HasSetting(%s)' % name)


def confirm(heading, categories):
    text = [loc(31943 if EVERYTHING in categories else 31144 if len(categories) > 1 else 31940)]
    if len(categories) > 1:
        text.append(', '.join(loc(NAMES[category][-1]) for category in categories))
    if 'menu' in categories and cmenu_load():
        text.append(loc(31941))
    if 'rows' in categories and row_used():
        text.append(loc(31942))
    # the focus is on Cancel
    return xbmcgui.Dialog().yesno(heading, '[CR][CR]'.join(text), nolabel=loc(222), yeslabel=loc(31756))


def reset(category):
    spoiler = any(district_spoiler.wanted())
    on = ON.get(category)
    with batch():
        for name in SWITCHES.get(category, ()):
            if name != on and switched(name):
                builtin('Skin.Reset(%s)' % name)
        if on and not switched(on):
            builtin('Skin.SetBool(%s)' % on)
        for name in STRINGS.get(category, ()):
            if skin_string(name):
                builtin('Skin.Reset(%s)' % name)
        if category == 'colours':
            district_ground.reset()
        elif category in OWN:
            district_ground.reset(district_ground.TARGETS[OWN[category]])
    if category == 'background' and not skin_string('district.fanart.cycle'):  # on by default (district.defaults4)
        builtin('Skin.SetString(district.fanart.cycle,on)')
    elif category == 'ratings':
        rating_migrate()
    elif category == 'display' and spoiler:
        district_spoiler.protect(False, False)


def reset_all():
    if any(district_spoiler.wanted()):
        district_spoiler.protect(False, False)
    with batch():
        builtin('Skin.ResetSettings')
        district_ground.reset()  # at once after it: without a colour the page is grey
        for prefix in district_ground.TARGETS.values():
            district_ground.reset(prefix)
        # Home.xml sets these at its next start; the skin settings are open now
        for name in ON.values():
            builtin('Skin.SetBool(%s)' % name)
        for name in ONCE:
            builtin('Skin.SetBool(%s)' % name)
        builtin('Skin.SetString(district.fanart.cycle,on)')
    builtin('ReloadSkin()')


def reset_slider(setting):
    heading, others = SLIDERS[setting]
    names = [n for n in dict.fromkeys((*others, setting)) if skin_string(n)]
    # the focus is on Cancel
    if names and xbmcgui.Dialog().yesno(heading(), loc(31175), nolabel=loc(222), yeslabel=loc(31756)):
        for n in names:
            builtin('Skin.Reset(%s)' % n)


def main(args):
    if args[:1] == ['slider']:
        if len(args) > 1 and args[1] in SLIDERS:
            reset_slider(args[1])
        return
    if args[:1] == ['area']:
        if len(args) < 2 or args[1] not in AREAS:
            return
        name, categories = AREAS[args[1]]
        heading = loc(name)
    else:
        if not args or args[0] not in NAMES:
            return
        categories, heading = (args[0],), title(args[0])
    if not confirm(heading, categories):
        return
    if EVERYTHING in categories:
        reset_all()
        return
    for category in categories:
        reset(category)
    xbmcgui.Dialog().notification(heading, loc(31944), time=3000, sound=False)


if __name__ == '__main__':
    main(sys.argv[1:])
