"""Build the custom-row slots and the own main-menu pills (1080i/Includes_CustomRowsGenerated.xml).

The file is built once, here in the repository, and shipped as it is: Home always holds MAX_ROWS row
slots and MAX_PILLS menu pills. What a row or a menu item shows (path, title, art, hidden, order) lives
in Skin.Strings (CustomRow.<n>.*, CustomMenu.<n>.*), and an unused slot or pill is simply not visible,
so adding, removing, reordering or renaming never needs a skin reload.

Run it after changing it (outside Kodi):
  python3 scripts/district_rowsgen.py 1080i/Includes_CustomRowsGenerated.xml
"""
import sys

MAX_ROWS = 10
MAX_PILLS = 10
FILE = 'Includes_CustomRowsGenerated.xml'
PILL_BASE = 60001     # control id of the pill of own menu item 1
ROW_TILES = 9730      # skin settings: the tile of row n is ROW_TILES + n, of own menu item n CMENU_TILES + n (district_slots.py)
CMENU_TILES = 9680
CLOCK_TILES = 9790    # below them: beside the clock (SkinSettings.xml)
MENU_LAST_LINE = 9782  # the first tile of the last line of the skin's own menu entries (SkinSettings.xml)
HOME_AREA = 9696      # the icon of the area "Home" (SkinSettings.xml), its page Widgets is ROWS_PAGE
ROWS_PAGE = 9555
PAGE_WIDTH = 1592     # a page of the skin settings

# focus ids: cell g is custom row g (9741..); 9902.. count the cells shown before cell g, 9930 counts them all.
# District: one row per line, full width, under the one fixed row of Includes_Home.xml (C, 9140)
LINE = 384    # one line: header + tiles 348 + gap 36


def nid(g):
    return 9740 + g


def focus_values(cells, prefix=''):
    return ['\t\t<value condition="%s$EXP[Home_GOn%d]">SetFocus(%d)</value>' % (prefix, k, nid(k)) for k in cells]


def variable(name, values):
    return ['\t<variable name="%s">' % name] + values + ['\t</variable>']


def expression(name, body):
    return ['\t<expression name="%s">%s</expression>' % (name, body)]


def counter_list(list_id, cells):
    out = ['\t\t<control type="list" id="%d">' % list_id,
           '\t\t\t<left>0</left>', '\t\t\t<top>0</top>', '\t\t\t<width>1</width>', '\t\t\t<height>1</height>',
           '\t\t\t<itemlayout width="1" height="1"/>', '\t\t\t<focusedlayout width="1" height="1"/>',
           '\t\t\t<content>']
    for k in cells:
        out += ['\t\t\t\t<item>', '\t\t\t\t\t<label>%d</label>' % k, '\t\t\t\t\t<onclick>noop</onclick>',
                '\t\t\t\t\t<visible>$EXP[Home_GOn%d]</visible>' % k, '\t\t\t\t</item>']
    return out + ['\t\t\t</content>', '\t\t</control>']


def grid(rows):
    cells = rows
    # above the first cell: the fixed row C, else the spotlight
    up_top = ['\t\t<value condition="$EXP[Home_HasC]">SetFocus(9140)</value>',
              '\t\t<value>SetFocus(9110)</value>']
    noop = ['\t\t<value>noop</value>']
    # down on the last row: back up to the first one, the fixed row C or the first custom row
    first = ['\t\t<value condition="$EXP[Home_HasC]">SetFocus(9140)</value>']
    out = ['\t<!-- rows under C: cells 1-%d = custom rows 1-%d, one per line -->' % (cells, rows)]
    out += expression('Home_RowsFocus', ' | '.join('Control.HasFocus(%d)' % nid(g) for g in range(1, cells + 1)))
    for g in range(1, cells + 1):
        out += expression('Home_GOn%d' % g, '$EXP[CustomRow%dOn]' % g)
    out.append('\t<include name="Home_GridCounters">')
    for g in range(2, cells + 1):
        out += counter_list(9900 + g, range(1, g))
    out += counter_list(9930, range(1, cells + 1))
    out.append('\t</include>')
    # focus on line k (0-based) of these rows or below it
    for k in range(1, cells):
        out += expression('Home_GLineFrom%d' % k, ' | '.join(
            '[Control.HasFocus(%d) + Integer.IsGreaterOrEqual(Container(%d).NumItems,%d)]' % (nid(g), 9900 + g, k)
            for g in range(k + 1, cells + 1)))
    for g in range(1, cells + 1):
        out += ['\t<include name="Home_GridCell%d">' % g, '\t\t<left>52</left>', '\t\t<top>home_rows_y</top>']
        for j in range(1, g):
            out.append('\t\t<animation effect="slide" start="0,0" end="0,%d" time="0" '
                       'condition="Integer.IsEqual(Container(%d).NumItems,%d)">Conditional</animation>'
                       % (LINE * j, 9900 + g, j))
        # a row the focus has gone below fades out, almost in its place (Anim_HomeRowGone, Includes_Animations.xml)
        fades = ['[Integer.IsEqual(Container(%d).NumItems,%d) + $EXP[Home_GLineFrom%d]]' % (9900 + g, j, j + 1)
                 if g > 1 else '$EXP[Home_GLineFrom%d]' % (j + 1)
                 for j in range(g) if j + 1 < cells]
        if fades:
            out += ['\t\t<include content="Anim_HomeRowGone">',
                    '\t\t\t<param name="gone" value="%s"/>' % ' | '.join(fades), '\t\t</include>']
        out.append('\t</include>')
    out += variable('Home_DownFromHero', ['\t\t<value condition="$EXP[Home_HasC]">SetFocus(9140)</value>']
                    + focus_values(range(1, cells + 1)) + noop)
    out += variable('Home_DownFromC', focus_values(range(1, cells + 1)) + noop)
    for g in range(1, cells + 1):
        out += variable('Home_GUp%d' % g, focus_values(range(g - 1, 0, -1)) + up_top)
        out += variable('Home_GDown%d' % g, focus_values(range(g + 1, cells + 1)) + first + focus_values(range(1, g)) + noop)
    # the row right under the spotlight shows landscape images: the fixed row, else the first own one (Home_HeroLand)
    out += expression('Home_FirstLand', ' | '.join(
        ['[$EXP[Home_ShowC] + $EXP[Home_LandC]]']
        + ['[!$EXP[Home_ShowC] + $EXP[Home_GOn%d] + $EXP[Home_LandCustom%d]%s]'
           % (g, g, ' + Integer.IsEqual(Container(%d).NumItems,0)' % (9900 + g) if g > 1 else '') for g in range(1, cells + 1)]))
    # which rows are there, for scripts/district_home.py (rescue): a focused row that finished empty is gone
    for name, there in [('C', 'Home_HasC')] + [(str(g), 'Home_GOn%d' % g) for g in range(1, cells + 1)]:
        out += variable('DSPy_HomeRow%s' % name, ['\t\t<value condition="true + [$EXP[%s]]">1</value>' % there])
    # true while such a row has the focus (district_home.py reads it through $VAR[DSPy_HomeRowsLost])
    out += expression('Home_RowsLost', ' | '.join(
        '[Control.HasFocus(%d) + !$EXP[Home_GOn%d]]' % (nid(g), g) for g in range(1, cells + 1)))
    out.append('\t<include name="Home_CustomRows">')
    for g in range(1, cells + 1):
        out += ['\t\t<control type="group">', '\t\t\t<include>Home_GridCell%d</include>' % g,
                '\t\t\t<include content="Home_CustomRow">',
                '\t\t\t\t<param name="n" value="%d"/>' % g, '\t\t\t\t<param name="id" value="%d"/>' % nid(g),
                '\t\t\t\t<param name="g" value="%d"/>' % g,
                '\t\t\t\t<param name="deco" value="$EXP[CustomRow%dOn]"/>' % g,
                '\t\t\t\t<param name="listvis" value="$EXP[CustomRow%dThere]"/>' % g,
                '\t\t\t</include>', '\t\t</control>']
    out.append('\t</include>')
    out.append('\t<!-- the rows scroll one line (384) per step down, so the focused row always sits where the first row\n'
               '\t     sits (home_cards_y); the spotlight above stays and shows the focused item.\n'
               '\t     Without the fixed row (Home_ShowC) the first line is there from the start -->')
    out.append('\t<include name="Home_RowsPageAnim">')
    conds = ['$EXP[Home_RowsFocus] | !$EXP[Home_ShowC]'] + ['$EXP[Home_GLineFrom%d]' % k for k in range(1, cells)]
    for cond in conds:
        out.append('\t\t<animation effect="slide" start="0,0" end="0,-%d" time="340" tween="sine" easing="out" condition="%s">Conditional</animation>' % (LINE, cond))
    out.append('\t</include>')
    return out


ROW = '''	<expression name="Home_LandCustom{n}">String.IsEqual(Skin.String(CustomRow.{n}.Art),landscape)</expression>
	<!-- text under its images: on unless switched off, as Home_TextC -->
	<expression name="Home_TextCustom{n}">!String.IsEqual(Skin.String(CustomRow.{n}.Text),off)</expression>
	<!-- a row is there while it has items or is still loading: it can take the focus at once and shows
	     "Loading"; one that stays empty goes (district_home.py moves the focus on, rescue).
	     CustomRow{n}There: a hidden or removed row goes at once. Kodi keeps a list's items when its path gets empty,
	     until the skin is loaded again -->
	<expression name="CustomRow{n}Used">!String.IsEmpty(Skin.String(CustomRow.{n}.Path))</expression>
	<expression name="CustomRow{n}There">$EXP[CustomRow{n}Used] + String.IsEmpty(Skin.String(CustomRow.{n}.Hidden))</expression>
	<expression name="CustomRow{n}On">$EXP[CustomRow{n}There] + [Integer.IsGreater(Container({id}).NumItems,0) | Container({id}).IsUpdating]</expression>
	<expression name="CustomRow{n}_ProbeStale">String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://) + !String.IsEmpty(Skin.String(CustomRow.{n}.Addon)) + !String.IsEqual(Window(Home).Property(district.customrow.{n}.probed),Skin.String(CustomRow.{n}.Addon))</expression>
	<expression name="CustomRow{n}_IsMusic">String.StartsWith(Skin.String(CustomRow.{n}.Path),musicdb://) | String.StartsWith(Skin.String(CustomRow.{n}.Path),library://music/) | String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://plugin.audio.) | String.StartsWith(Skin.String(CustomRow.{n}.Path),special://musicplaylists/) | String.Contains(Skin.String(CustomRow.{n}.Path),/playlists/music/)</expression>
	<expression name="CustomRow{n}_IsProgram">String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://plugin.program.) | String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://script.)</expression>
	<variable name="CustomRow_Target{n}">
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.Target))">$INFO[Skin.String(CustomRow.{n}.Target)]</value>
		<value condition="$EXP[CustomRow{n}_IsMusic]">music</value>
		<value condition="$EXP[CustomRow{n}_IsProgram]">programs</value>
		<value>videos</value>
	</variable>
	<!-- its sorting and number of titles, chosen in its options (scripts/district_slots.py, content_options); posters: at least 10 -->
	<variable name="CustomRow_Sort{n}">
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.SortBy))">$INFO[Skin.String(CustomRow.{n}.SortBy)]</value>
		<value>none</value>
	</variable>
	<variable name="CustomRow_Order{n}">
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.SortOrder))">$INFO[Skin.String(CustomRow.{n}.SortOrder)]</value>
		<value>descending</value>
	</variable>
	<variable name="CustomRow_Limit{n}">
		<value condition="String.IsEqual(Skin.String(CustomRow.{n}.Limit),5) + !$EXP[Home_LandCustom{n}]">10</value>
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.Limit))">$INFO[Skin.String(CustomRow.{n}.Limit)]</value>
		<value>40</value>
	</variable>
	<!-- the "See all" card at the end, when there are more titles than that: on unless switched off -->
	<variable name="CustomRow_Browse{n}">
		<value condition="String.IsEqual(Skin.String(CustomRow.{n}.More),off)">never</value>
		<value>auto</value>
	</variable>
	<!-- the two lines under its images: the title and details, or only details (Caption = info) -->
	<variable name="CustomRow_Caption{n}">
		<value condition="String.IsEqual(Skin.String(CustomRow.{n}.Caption),info) + $EXP[Home_LandCustom{n}]">$VAR[Home_TileInfo]</value>
		<value condition="String.IsEqual(Skin.String(CustomRow.{n}.Caption),info)">$VAR[Home_PosterInfo]</value>
		<value>$INFO[ListItem.Label]</value>
	</variable>
	<variable name="CustomRow_Sub{n}">
		<value condition="String.IsEqual(Skin.String(CustomRow.{n}.Caption),info)"></value>
		<value condition="$EXP[Home_LandCustom{n}]">$VAR[Home_TileSub]</value>
		<value>$VAR[DS_DurItem]</value>
	</variable>
	<variable name="CustomRow_Title{n}">
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.Label))">$INFO[Skin.String(CustomRow.{n}.Label)]</value>
		<value>$LOCALIZE[31951]</value>
	</variable>
	<!-- settings: the tile of place {n} -->
	<variable name="CustomRow_Place{n}">
		<value condition="!$EXP[CustomRow{n}Used]">$LOCALIZE[31872] {n}</value>
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.Hidden))">$LOCALIZE[31872] {n}  ·  $LOCALIZE[31786]</value>
		<value condition="$EXP[Home_LandCustom{n}]">$LOCALIZE[31872] {n}  ·  $LOCALIZE[31816]</value>
		<value>$LOCALIZE[31872] {n}  ·  $LOCALIZE[31009]</value>
	</variable>
	<variable name="CustomRow_Value{n}">
		<value condition="$EXP[CustomRow{n}Used]">$VAR[CustomRow_Title{n}]</value>
		<value>$LOCALIZE[31873]</value>
	</variable>
	<variable name="CustomRow_Plus{n}">
		<value condition="$EXP[CustomRow{n}Used]"></value>
		<value>+</value>
	</variable>
	<!-- second page: no path (no query) before Home's spotlight is there, for a hidden row or an empty slot.
	     Add-on rows reload once TMDb Helper reports a library update / finished playback; TMDb Helper rows
	     without red / italic labels for titles not out yet -->
	<variable name="CustomRow_Path{n}">
		<value condition="String.IsEmpty(Window(Home).Property(district.home.rows))"></value>
		<value condition="!String.IsEmpty(Skin.String(CustomRow.{n}.Hidden))"></value>
		<value condition="String.IsEmpty(Skin.String(CustomRow.{n}.Path))"></value>
		<value condition="[String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://) + [String.IsEmpty(Skin.String(CustomRow.{n}.Addon)) | String.IsEqual(Window(Home).Property(district.customrow.{n}.addon),Skin.String(CustomRow.{n}.Addon))]] + String.Contains(Skin.String(CustomRow.{n}.Path),?) + String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://plugin.video.themoviedb.helper/)">$INFO[Skin.String(CustomRow.{n}.Path)]&amp;labelformatting=false$INFO[Window(Home).Property(TMDbHelper.Widgets.Reload),&amp;reload=,]</value>
		<value condition="[String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://) + [String.IsEmpty(Skin.String(CustomRow.{n}.Addon)) | String.IsEqual(Window(Home).Property(district.customrow.{n}.addon),Skin.String(CustomRow.{n}.Addon))]] + String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://plugin.video.themoviedb.helper/)">$INFO[Skin.String(CustomRow.{n}.Path)]?labelformatting=false$INFO[Window(Home).Property(TMDbHelper.Widgets.Reload),&amp;reload=,]</value>
		<value condition="[String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://) + [String.IsEmpty(Skin.String(CustomRow.{n}.Addon)) | String.IsEqual(Window(Home).Property(district.customrow.{n}.addon),Skin.String(CustomRow.{n}.Addon))]] + String.Contains(Skin.String(CustomRow.{n}.Path),?)">$INFO[Skin.String(CustomRow.{n}.Path)]$INFO[Window(Home).Property(TMDbHelper.Widgets.Reload),&amp;reload=,]</value>
		<value condition="[String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://) + [String.IsEmpty(Skin.String(CustomRow.{n}.Addon)) | String.IsEqual(Window(Home).Property(district.customrow.{n}.addon),Skin.String(CustomRow.{n}.Addon))]]">$INFO[Skin.String(CustomRow.{n}.Path)]$INFO[Window(Home).Property(TMDbHelper.Widgets.Reload),?reload=,]</value>
		<value condition="!String.StartsWith(Skin.String(CustomRow.{n}.Path),plugin://)">$INFO[Skin.String(CustomRow.{n}.Path)]</value>
		<value></value>
	</variable>'''

# skin settings: a tile per place (Dlg_RTile, Includes_Settings.xml): the taken places and the first free one
TILE = '''		<include content="Dlg_RTile">
			<param name="back" value="{back}"/>
			<param name="id" value="{id}"/>
			<param name="left" value="{left}"/>
			<param name="top" value="{top}"/>
			<param name="w" value="{w}"/>
			<param name="text" value="{text}"/>
			<param name="textw" value="{textw}"/>
			<param name="title" value="{title}"/>
			<param name="value" value="{value}"/>
			<param name="icon" value="{icon}"/>
			<param name="iconoff" value="{iconoff}"/>
			<param name="tint" value="{tint}"/>
			<param name="plus" value="{plus}"/>
			<param name="on" value="{on}"/>
			<param name="show" value="{show}"/>
			<param name="before" value="{before}"/>
			<param name="line" value="{line}"/>
			<param name="below" value="{below}"/>
			<param name="onup" value="{onup}"/>
			<param name="ondown" value="{ondown}"/>
			<param name="onleft" value="{onleft}"/>
			<param name="onright" value="{onright}"/>
			<param name="onclick" value="RunScript(special://skin/scripts/district_slots.py,{call}:{n})"/>
		</include>'''


def tile_shown(used, n):
    """place n has a tile: it is taken or the first free one"""
    return 'true' if n == 1 else '$EXP[%s] | $EXP[%s]' % (used % (n - 1), used % n)


def tiles(name, places, base, top, cols, back, area, up, down, used, **look):
    """the include with the tiles of all places, cols in a line: place n is control base + n; up = the controls above the
    first line, down = where Down leads from the last line; back = the name of the category, area = the icon of its area"""
    out = ['\t<include name="%s">' % name]
    width = (PAGE_WIDTH - 12 * (cols - 1)) // cols
    for n in range(1, places + 1):
        col, first = (n - 1) % cols, n - (n - 1) % cols
        out += TILE.format(
            n=n, id=base + n, back=back, left=(width + 12) * col, top=top + 84 * ((n - 1) // cols), w=width, text=78, textw=width - 92,
            show=tile_shown(used, n), before=base + n - 1 if col else 'noop', line=tile_shown(used, first), below=down,
            onup=up[col] if n <= cols else base + n - cols,
            ondown=base + min(n + cols, places) if first + cols <= places else down,
            onleft=base + n - 1 if col else 'SetFocus(%d)' % area,
            onright='noop' if col == cols - 1 or n == places else base + n + 1,
            **{key: value.replace('#', str(n)) for key, value in look.items()}).split('\n')
    return out + ['\t</include>']


def cmenu_tiles(places, cols=6):
    """the own menu items on the page of the menu bar (SkinSettings.xml): lines of six below the places of the skin's
    entries, in the same list; the first line has the heading"""
    used = 'CustomMenu%dUsed'
    width = (PAGE_WIDTH - 12 * (cols - 1)) // cols
    out = ['\t<include name="CustomMenu_SettingsTiles">']
    for first in range(1, places + 1, cols):
        line = tile_shown(used, first)
        out += ['\t\t<control type="group">', '\t\t\t<left>6</left>', '\t\t\t<width>%d</width>' % PAGE_WIDTH,
                '\t\t\t<height>%d</height>' % (84 if first > 1 else 120)]
        if first > 1:
            out.append('\t\t\t<visible>%s</visible>' % line)
        else:
            out += ['\t\t\t<include content="Dlg_RHeading">', '\t\t\t\t<param name="top" value="4"/>',
                    '\t\t\t\t<param name="label" value="$LOCALIZE[31804]"/>', '\t\t\t</include>']
        for n in range(first, min(first + cols, places + 1)):
            col = n - first
            below = CLOCK_TILES + 1 + min(col, 2)  # three tiles there
            tile = TILE.format(
                n=n, id=CMENU_TILES + n, back=9554, left=(width + 12) * col, top=4 if first > 1 else 40, w=width, text=72, textw=width - 86,
                show=tile_shown(used, n), before=CMENU_TILES + n - 1 if col else 'noop', line=line,
                onup=CMENU_TILES + n - cols if first > 1 else MENU_LAST_LINE + col,
                # below the last whole line there may be fewer tiles
                ondown=CMENU_TILES + min(n + cols, places) if first + cols <= places else below,
                below=below,
                onleft=CMENU_TILES + n - 1 if col else 'SetFocus(%d)' % HOME_AREA,
                onright=CMENU_TILES + n + 1 if col < cols - 1 and n < places else 'noop',
                title='$LOCALIZE[31872] %d' % n, value='$VAR[CustomMenu_Value%d]' % n, icon='$VAR[CustomMenu_Icon%d]' % n,
                iconoff='', tint='$VAR[CustomMenu_Tint%d]' % n, plus='+', on='$EXP[CustomMenu%dUsed]' % n, call='cmenu')
            out += ['\t' + part for part in tile.split('\n')]
        out.append('\t\t</control>')
    return out + ['\t</include>']


def icon_part(kind, n, plain):
    """the picture of a taken place: the one of its source, else a symbol for what it opens"""
    path = 'Skin.String(%s.%d.Path)' % (kind, n)
    out = ['\t<variable name="%s_Icon%d">' % (kind, n),
           '\t\t<value condition="!String.IsEmpty(Skin.String(%s.%d.Icon))">$INFO[Skin.String(%s.%d.Icon)]</value>' % (kind, n, kind, n)]
    for symbol, tests in (
            ('playlist', ['String.Contains(%s,.xsp)', 'String.Contains(%s,.m3u)', 'String.StartsWith(%s,special://)']),
            ('film', ['String.Contains(%s,db://movies)', 'String.Contains(%s,db://recentlyaddedmovies)', 'String.Contains(%s,video/movies)']),
            ('tv', ['String.Contains(%s,db://tvshows)', 'String.Contains(%s,db://recentlyaddedepisodes)',
                    'String.Contains(%s,db://inprogresstvshows)', 'String.Contains(%s,video/tvshows)']),
            ('music', ['String.StartsWith(%s,musicdb://)', 'String.StartsWith(%s,library://music)']),
            ('addon', ['String.StartsWith(%s,plugin://)', 'String.StartsWith(%s,addons://)', 'String.StartsWith(%s,Run)'])):
        out.append('\t\t<value condition="%s">district/icons/%s_l.png</value>' % (' | '.join(t % path for t in tests), symbol))
    out += ['\t\t<value>district/icons/%s_l.png</value>' % plain, '\t</variable>',
            '\t<variable name="%s_Tint%d">' % (kind, n),
            '\t\t<value condition="!String.IsEmpty(Skin.String(%s.%d.Icon))">FFFFFFFF</value>' % (kind, n),
            '\t\t<value>$VAR[DS_IconInkBody]</value>', '\t</variable>']
    return out


def rows_part():
    """per-row variables, settings tiles and their preview: always all MAX_ROWS rows"""
    rows = MAX_ROWS
    out = []
    for n in range(1, rows + 1):
        out += ROW.format(n=n, id=9740 + n).split('\n')
        out += icon_part('CustomRow', n, 'folder')
    out += expression('CustomRows_ProbeStale', ' | '.join('$EXP[CustomRow%d_ProbeStale]' % n for n in range(1, rows + 1)))
    out += tiles('CustomRows_SettingsTiles', rows, ROW_TILES, 326, 5, ROWS_PAGE, HOME_AREA, (9721, 9721, 9721, 9722, 9722), ROWS_PAGE, 'CustomRow%dUsed',
                 title='$VAR[CustomRow_Place#]', value='$VAR[CustomRow_Value#]', icon='$VAR[CustomRow_Icon#]',
                 iconoff='$VAR[CustomRow_IconOff#]', tint='$VAR[CustomRow_Tint#]', plus='$VAR[CustomRow_Plus#]',
                 on='$EXP[CustomRow#Used] + String.IsEmpty(Skin.String(CustomRow.#.Hidden))', call='row')
    for n in range(1, rows + 1):
        out += variable('CustomRow_IconOff%d' % n, ['\t\t<value condition="$EXP[CustomRow%dUsed]">$VAR[CustomRow_Icon%d]</value>' % (n, n)])
    out.append('\t<include name="CustomRows_Preview">')
    for n in range(1, rows + 1):
        out += ['\t\t<include content="Dlg_WPreview">', '\t\t\t<param name="id" value="9656%02d"/>' % (n + 2),
                '\t\t\t<param name="left" value="9656%02d"/>' % (n + 1),
                '\t\t\t<param name="right" value="%s"/>' % ('9656%02d' % (n + 3) if n < rows else 'noop'),
                '\t\t\t<param name="up" value="%d"/>' % ROWS_PAGE, '\t\t\t<param name="back" value="%d"/>' % ROWS_PAGE,
                '\t\t\t<param name="down" value="9721"/>', '\t\t\t<param name="onclick" value="SetFocus(%d)"/>' % (ROW_TILES + n),
                '\t\t\t<param name="label" value="$VAR[CustomRow_Title%d]"/>' % n,
                '\t\t\t<param name="when" value="$EXP[CustomRow%dThere]"/>' % n,
                '\t\t\t<param name="land" value="$EXP[Home_LandCustom%d]"/>' % n, '\t\t</include>']
    out.append('\t</include>')
    return out


PILL = '''			<control type="button" id="{id}">
				<include>DS_NavPillLook</include>
				<texturefocus colordiffuse="$VAR[DS_NavLine]">district/nav_line.png</texturefocus>
				<texturenofocus colordiffuse="$VAR[CustomMenu_Line{n}]">district/nav_line.png</texturenofocus>
				<label>$INFO[Skin.String(CustomMenu.{n}.Label)]</label>
				<textcolor>$VAR[DS_Ink]</textcolor>
				<include content="DS_NavFade">
					<param name="lit" value="Control.HasFocus({id}) | [$EXP[CustomMenu{n}Active] + ![$EXP[DS_NavInBar]]]"/>
				</include>
				<onclick>SetProperty(district.custommenu,{id},home)</onclick>
				<onclick>SetProperty(district.custommenu.path,$ESCINFO[Skin.String(CustomMenu.{n}.Path)],home)</onclick>
				<onclick>SetProperty(district.custommenu.addon,$ESCINFO[Skin.String(CustomMenu.{n}.Addon)],home)</onclick>
				<onclick condition="!String.IsEmpty(Skin.String(CustomMenu.{n}.Target))">$PARAM[open]($INFO[Skin.String(CustomMenu.{n}.Target)],"$INFO[Skin.String(CustomMenu.{n}.Path)]",return)</onclick>
				<onclick condition="String.IsEmpty(Skin.String(CustomMenu.{n}.Target))">$INFO[Skin.String(CustomMenu.{n}.Path)]</onclick>
				<ondown>$PARAM[ondown]</ondown>
				<onfocus condition="$EXP[DS_NavPaged] + !String.Contains(Window(Home).Property(district.nav.page),.{id}.) + String.IsEqual(Window(Home).Property(district.nav.page),Window(Home).Property(district.nav.o{n}.next))">SetProperty(district.nav.gone,$ESCINFO[Window(Home).Property(district.nav.o{n}.leftgone)],home)</onfocus>
				<onfocus condition="$EXP[DS_NavPaged] + !String.Contains(Window(Home).Property(district.nav.page),.{id}.) + String.IsEqual(Window(Home).Property(district.nav.page),Window(Home).Property(district.nav.o{n}.next))">SetProperty(district.nav.move,$INFO[Window(Home).Property(district.nav.o{n}.leftmove)],home)</onfocus>
				<onfocus condition="$EXP[DS_NavPaged] + !String.Contains(Window(Home).Property(district.nav.page),.{id}.) + String.IsEqual(Window(Home).Property(district.nav.page),Window(Home).Property(district.nav.o{n}.next))">SetProperty(district.nav.page,$INFO[Window(Home).Property(district.nav.o{n}.left)],home)</onfocus>
				<onfocus condition="$EXP[DS_NavPaged] + !String.Contains(Window(Home).Property(district.nav.page),.{id}.) + !String.IsEqual(Window(Home).Property(district.nav.page),Window(Home).Property(district.nav.o{n}.next))">SetProperty(district.nav.gone,$ESCINFO[Window(Home).Property(district.nav.o{n}.rightgone)],home)</onfocus>
				<onfocus condition="$EXP[DS_NavPaged] + !String.Contains(Window(Home).Property(district.nav.page),.{id}.) + !String.IsEqual(Window(Home).Property(district.nav.page),Window(Home).Property(district.nav.o{n}.next))">SetProperty(district.nav.move,$INFO[Window(Home).Property(district.nav.o{n}.rightmove)],home)</onfocus>
				<onfocus condition="$EXP[DS_NavPaged] + !String.Contains(Window(Home).Property(district.nav.page),.{id}.) + !String.IsEqual(Window(Home).Property(district.nav.page),Window(Home).Property(district.nav.o{n}.next))">SetProperty(district.nav.page,$INFO[Window(Home).Property(district.nav.o{n}.right)],home)</onfocus>
				<enable>$EXP[CustomMenu{n}Used]</enable>
				<visible allowhiddenfocus="true">$EXP[CustomMenu{n}Used] + [[$EXP[DS_NavAll]] | String.Contains(Window(Home).Property(district.nav.page),.{id}.) | [$EXP[DS_NavStarting] + [String.Contains(Skin.String(district.nav.start),.{id}.) | Control.HasFocus({id})]]]</visible>
			</control>'''

def pills_part():
    """the own main-menu items: pill n (1-based) is control PILL_BASE + n - 1, shown while item n is set
    (items stay packed from 1, as the rows do)"""
    pills = MAX_PILLS
    out = []
    for n in range(1, pills + 1):
        out += expression('CustomMenu%dUsed' % n, '!String.IsEmpty(Skin.String(CustomMenu.%d.Path))' % n)
        # the last item in use: the one whose next slot is empty
        last = '$EXP[CustomMenu%dUsed]' % n + (' + !$EXP[CustomMenu%dUsed]' % (n + 1) if n < pills else '')
        out += expression('CustomMenu%dLast' % n, last)
    out += expression('CustomMenu_Has', '$EXP[CustomMenu1Used]')
    out += ['\t<!-- the page of the own item chosen last is open: its path or a folder below it, or its add-on (district.custommenu: the item;',
            '\t     .path, .addon: what it opens, set by its pill, so that this stays short: every name of the menu bar asks it; Home clears it) -->']
    out += expression('CustomMenu_On', '!String.IsEmpty(Window(Home).Property(district.custommenu)) + [Window.IsActive(videos) | Window.IsActive(music)] + '
                      '[String.StartsWith(Container.FolderPath,Window(Home).Property(district.custommenu.path)) | [!String.IsEmpty(Container.PluginName) + '
                      'String.IsEqual(Container.PluginName,Window(Home).Property(district.custommenu.addon))]]')
    for n in range(1, pills + 1):
        out += expression('CustomMenu%dActive' % n, 'String.IsEqual(Window(Home).Property(district.custommenu),%d) + $EXP[CustomMenu_On]' % (PILL_BASE + n - 1))
        out += variable('CustomMenu_Line%d' % n, ['\t\t<value condition="$EXP[CustomMenu%dActive]">$VAR[DS_NavLineOn]</value>' % n,
                                                  '\t\t<value>00ffffff</value>'])
    out.append('\t<!-- own main-menu items: pill n is control %d + n - 1, inside the bar\'s grouplist -->' % (PILL_BASE - 1))
    out += ['\t<include name="DS_CustomMenuPills">', '\t\t<definition>']
    for n in range(1, pills + 1):
        out += PILL.format(id=PILL_BASE + n - 1, n=n).split('\n')
    out += ['\t\t</definition>', '\t</include>']
    # left from the clock: the last item's pill
    out.append('\t<variable name="CustomMenu_LastPill">')
    for n in range(1, pills + 1):
        out.append('\t\t<value condition="$EXP[CustomMenu%dLast]">SetFocus(%d)</value>' % (n, PILL_BASE + n - 1))
    out.append('\t</variable>')
    # skin settings: the tiles and the preview
    for n in range(1, pills + 1):
        out += icon_part('CustomMenu', n, 'app')
        out += variable('CustomMenu_Value%d' % n, [
            '\t\t<value condition="$EXP[CustomMenu%dUsed]">$INFO[Skin.String(CustomMenu.%d.Label)]</value>' % (n, n),
            '\t\t<value>$LOCALIZE[31873]</value>'])
    out += cmenu_tiles(pills)
    out.append('\t<include name="CustomMenu_Preview">')
    for n in range(1, pills + 1):
        out += ['\t\t<include content="Dlg_NPreview">', '\t\t\t<param name="id" value="96549%02d"/>' % n,
                '\t\t\t<param name="label" value="$INFO[Skin.String(CustomMenu.%d.Label)]"/>' % n,
                '\t\t\t<param name="onclick" value="SetFocus(%d)"/>' % (CMENU_TILES + n),
                '\t\t\t<param name="when" value="$EXP[CustomMenu%dUsed]"/>' % n, '\t\t</include>']
    out.append('\t</include>')
    return out


def build():
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<!-- Generated by scripts/district_rowsgen.py: do not edit, change the script. -->',
           '<includes>']
    out += rows_part()
    out += grid(MAX_ROWS)
    out += pills_part()
    out.append('</includes>')
    return '\n'.join(out) + '\n'


if __name__ == '__main__':
    with open(sys.argv[1] if len(sys.argv) > 1 else FILE, 'w', encoding='utf-8') as out_file:
        out_file.write(build())
