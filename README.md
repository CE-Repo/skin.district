# District

**Cinema after dark. The colour comes only from the film.**

![District](fanart.jpg)

A skin for Kodi 22 "Piers" and later in English and German, built on [Moonrise](https://github.com/CE-Repo/skin.moonrise): warm black, white type and one accent that follows the film.

## Features

- **Home:** spotlight, recently added films, up to 10 widgets of your own and a menu bar you arrange yourself
- **Colours:** a background colour of your choice, the accent from the title's clearlogo on Home, in the video info and, if you like, in the Video OSD, matching the background everywhere else, separate background colours for Video OSD, music OSD and seek bar, a colour of your own for buttons, focus frame, indicators and menu bar, in Video OSD, music OSD and seek bar for buttons, focus frame and progress bar, most of them with a transparency of their own
- **Library:** several views for films, shows and music, progress rings, season bar, next episode, optional spoiler protection
- **Info page:** cast and crew, film series, recommendations, trailers, images, reviews and pages for people; the rows of films and shows as posters or landscape images
- **Ratings:** IMDb, TMDb, Metacritic, Rotten Tomatoes and more, plus awards
- **Player:** its own Video OSD, *Sleep after this* and Up Next popups in District's look
- **Search:** library with episodes and songs, live TV and TMDb while you type, on-screen letter keys, filters, recent searches and genres

Everything can be set under *Skin settings*; OK on a category there puts it back to its defaults.

## Requirements

| Add-on | Version | |
|---|---|---|
| [script.module.pil](https://github.com/xbmc/repo-scripts) | ≥ 1.1.7 | required |
| [service.upnext](https://github.com/im85288/service.upnext) | ≥ 1.5.0 | required |
| [plugin.video.themoviedb.helper](https://github.com/jurialmunkey/plugin.video.themoviedb.helper) | ≥ 6.22.7 | optional: online ratings, artwork, recommendations, people, online search |
| [plugin.program.autocompletion](https://github.com/phil65/plugin.program.autocompletion) | ≥ 2.0.0 | optional: keyboard suggestions |

Most online ratings also need an OMDb key in TMDb Helper. The weather needs a weather add-on, set up in Kodi.

## Installation

1. Download the repository (**Code → Download ZIP**), unpack it and rename the folder to `skin.district`.
2. Zip it again, so that the archive contains only the folder `skin.district/`.
3. In Kodi, allow **Unknown sources** under **Settings → System → Add-ons**, then choose **Settings → Add-ons → Install from zip file**.
4. Choose District under **Settings → Interface → Skin**.

After uninstalling, delete `userdata/keymaps/district_playnext.xml`: the keymap District has written, so that the Play key starts the next episode of a show or season.

## Development

- `1080i/Includes_CustomRowsGenerated.xml` is generated; change the script and run
  `python3 scripts/district_rowsgen.py 1080i/Includes_CustomRowsGenerated.xml`.
- `1080i/Includes_PythonLabels.xml` is generated as well: after changing the labels of a `Labels(...)` in the scripts, run
  `python3 scripts/district_labelsgen.py 1080i/Includes_PythonLabels.xml`.
- After changing the Python code that runs in the background, raise `REV` in `scripts/district_host.py` and the same number in `DS_PyHostDown` (`1080i/Includes_District.xml`).
- The surface, raised and accent colours of `colors/defaults.xml` are repeated in `1080i/Includes_District.xml`; change both.
- The pictures are packed in `media/Textures.xbt` (format version 2, read by Kodi 21 and 22); the paths under `media/` named here are paths in that file. The single pictures are in the history: `git checkout 1646c34 -- media`. To change one, unpack the file or get them from there, then pack all of them again with the TexturePacker of Kodi 21, without `-dupecheck` (it mixes up pictures of different sizes) and with palette PNGs converted to RGBA first (it swaps red and blue in some of them).
- Textures named `*_2x.png` are shown at half size (`DS_Half`) to stay sharp at 4K. Inside lists, use the normal ones: Kodi would cut them off.

## License

[MIT](LICENSE). Based on work Copyright (C) 2026 Omar Kamel. The Archivo and Inter fonts are under the SIL Open Font License (`fonts/OFL-*.txt`).

The blurred background of Home and the info pages comes from another skin and stays under its licence, CC BY-NC-SA 4.0; origin and author are in [extras/LICENSE-background.txt](extras/LICENSE-background.txt). It covers `1080i/Includes_BlurBackground.xml`, `extras/`, `media/diffuse/`, `media/shadows/`, `media/common/box.png` and three colours in `colors/defaults.xml`.

The rating marks in `media/district/ratings/` come from [TinyPPI](https://github.com/CE-Repo/script.tinyppi). IMDb, TMDB, Trakt, Letterboxd, Metacritic, Rotten Tomatoes (and its Popcornmeter) and MyAnimeList wear those services' own logos: no licence to them is held or granted, and copyright and trademarks stay with their owners. The other marks are simplified drawings. All of them only name the source of a rating; no affiliation with or endorsement by their owners is claimed.
