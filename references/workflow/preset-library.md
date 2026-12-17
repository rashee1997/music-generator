# The user's preset library

A preset you want in every project lives in **your preset library**, one folder outside any project:

    ~/.config/music-generator/presets/<kind>/<name>.json        (MUSICGEN_USER_PRESETS moves it)

It sits next to the plugin state (`MUSICGEN_PLUGIN_STATE`) and the taste file in `~/.config/music-generator/`.
Its folders are the same as a project's `presets/` (`fx/`, `instruments/`, `hybrids/`, `vocals/`, `spaces/`,
`environments/`, `sfx/`, ...), and each file is an ordinary preset.

## Lookup order

`scripts/presets.py` merges three layers, later wins, key by key:

1. shipped: `references/data/presets/<kind>/`
2. the library: `~/.config/music-generator/presets/<kind>/` (read only when the folder exists)
3. the project: `<project>/presets/<kind>/`

So a project can still override a library preset by writing a file of the same name. The library never takes a
shipped name: the UI and `to-library` refuse it, so a shipped preset means the same thing on every machine.

## Headless use (no UI)

A score or a mix preset names a library preset exactly as it names a project one (`"instrument": "synth:my_kalimba"`,
`"fx": {"lead": "my_tape_wobble"}`, `"space": "my_room"`). Nothing else changes.

    python scripts/presets.py list                                   # origin column: shipped / library / project
    python scripts/presets.py to-project fx my_tape_wobble --project <dir>    # copy library -> project
    python scripts/presets.py to-library fx my_tape_wobble --project <dir>    # copy project -> library
    # --force replaces a file of that name; the old one is backed up to <root>/.backups/<time>/

In Python, `presets.user_dir()` is the folder, `presets.origin(path)` says where a preset came from, and
`presets.copy_preset(kind, name, 'project' | 'library', project_dir)` copies one.

## Reproducibility (agents)

A render that reads a library preset depends on a file outside the project. **Before the final render of a piece
you deliver, copy every library preset it plays into the project with `to-project`**, so the project folder and the
skill alone reproduce it. `presets.py list --project <dir>` shows which ones are `library`.

The project rules still hold: an fx chain from the library is the user's own starting point, and the piece's
`fx_plan` still says what the chain does here (AGENTS.md section 1).

## In the mixer UI

The preset, sfx, instrument, voice, room, ambience and FX-chain panels each have **Save to my library** beside the
project save. It writes the preset alone (the score is not changed), refuses a shipped name, and backs up a file it
replaces to the open project's `.ui_backups/`. The preset browser marks library presets with ◆; saving a library
preset there without "to my library" makes a project copy. Over the API, every save takes `"to": "library"`.

### The JSON box and its AI guide

Every designer's JSON box takes a whole preset or one part of it (a layer, a voice, a resonator, an effect), and
the engine's own check runs on the result. **Show an example** returns a shipped preset that passes that check with
`for_an_ai` lines on top (`mixer-ui/api/guides.py`): the goal, what to research, how to be creative, every accepted
field with its range, this kind's strictness (what is refused, warned or ignored) and what to listen for. One copy
of the JSON is therefore a whole prompt for an AI. `for_an_ai` is ignored on Apply and dropped on save, never a value
the engine reads.

Every kind in `presets.KINDS` has a box and a guide: the seven designer kinds read their engine's own field tables,
every other kind lists its required keys and the keys its shipped presets carry. The box shows the guide folded
under it with the strictness line, **Load a template…** lists the shipped presets of that kind, and **Copy for an
AI** copies the guide and the JSON together.

| Kinds | Unknown key | Out of range |
|---|---|---|
| instruments, hybrids | error | error |
| sfx, fx | error | error |
| vocals | reported and ignored | clamped, with a warning |
| environments | scene/biome: error; layers ambience: warning (error in a project) | a problem |
| spaces | ignored at the top level | ignored |
| mix, voice, outputs, performance, humanize, mics | the kind's own check on save says | the kind's own check on save says |
| cultures, styles, soul, materials, calls, gate, layouts, sfzlib, video, film, ear, intent, mic_models, mic_rigs, chem | ignored (only the required keys are checked) | not checked: test it and say "starting values, not measured" |

### A project's own fields

A project may document more fields of a kind in `presets/<kind>/_fields.json` (the leading `_` keeps it out of the
preset list): `{"fields": [{"path": "...", "type": "number", "range": [0, 1], "doc": "..."}]}`. The rows join the
kind's field list and its guide for that project only. They document keys the engine already reads; they cannot
make an unread key render, so preflight warns (`preflight.preset_fields`) when one names a key the engine ignores,
and when the file cannot be read. `preflight.preset_keys` warns when a track's preset carries a top-level key its
kind ignores.
