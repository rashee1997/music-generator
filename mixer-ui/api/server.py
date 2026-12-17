#!/usr/bin/env python3
"""server.py - the HTTP API of the browser mixer. Routing only; the work is in the modules beside it.

    python mixer-ui/api/server.py                                   # API + the page from mixer-ui/web/ on :8765
    python mixer-ui/api/server.py --open ~/work/my_cue              # a project anywhere on disk
    python mixer-ui/api/server.py --projects ~/work --projects /mnt/cues
    python mixer-ui/api/server.py --api-only                        # serve the page from anywhere else

Layout (the page and the API never import each other; they share only the HTTP contract below):
  mixer-ui/api/   server.py (routes)  projects.py (where projects are)  session.py (read)  edits.py (write)
                  jobs.py (render, telemetry)  common.py (paths, engine import path, lock, file helpers)
  mixer-ui/web/   the static page; it reads the API base from ?api=<url> or web/config.js, default same origin

Standard library only; engine modules (scripts/) are imported lazily, so the API still answers with notes and presets on
a machine where numpy or pedalboard is missing. Binds to 127.0.0.1. Cross-origin requests are answered only for
loopback origins (a page served by another local static server); any other origin is refused.

Routes
  GET  /api/projects                       [{id, name, path, source, title, tracks, has_stems, has_telemetry}]
  GET  /api/startup                        {opened_id, engine: {ok, messages}}: an out-of-date Rust or WASM build
                                              (scripts/engine_build_check.py), so the page can say renders run slower
  POST /api/open                           {path, adopt?}: open a project folder or a film, or add a folder of projects as a
                                              scan root. An older folder (scores, no project.mgproj.json) is not opened:
                                              the answer is {kind: 'old', question: 'Old project, adopt it?'}, and the
                                              page asks; {adopt: true} (the person's yes) adopts it, then opens it.
                                              A broken manifest answers {kind: 'broken', problems}
  POST /api/adopt                          {path}: adopt an older project folder (or a film's cues) and open it
  GET  /api/browse?path=&hidden=           the folder browser: a folder's child folders, each with its status (valid,
                                              needs_upgrade, not_adopted, broken + problems), its parent and the roots
  GET  /api/schema/<name>                  a JSON Schema the page builds a form from (references/schemas/<name>.schema.json)
  POST /api/validate                       {schema, data}: [{path, message}] by scripts/schema_check.py, the one validator the
                                              CLI, the gate and the pipeline use (the editor checks as you type)
  GET  /api/licenses                       the output licence choices in plain words, and the recommendation
  POST /api/project/<p>/license            {license, words?}: the person's choice of output licence, written to the manifest
  POST /api/project/<p>/forget             drop a project from the recent list (nothing on disk is touched)
  GET  /api/project/<p>[?score=<file>]     the session the page edits (session.session); scores[] lists the choices
  GET  /api/project/<p>/stem/<track>.wav   a stage-4 stem (pre mix bus: no staging, EQ, fx, placement or room)
  GET  /api/project/<p>/telemetry          stems/telemetry.json (404 until computed)
  POST /api/project/<p>/telemetry          (re)compute it (scripts/stem_telemetry.py)
  GET  /api/project/<p>/version            {version}: the scores' and presets' token a save sends back as base_version
  POST /api/project/<p>/save               write the edits into the project's presets (edits.save; dry_run: plan only; score;
                                              base_version/force). 200 a plan or a save, 409 {conflict}, 400 refused
  POST /api/project/<p>/render             start pipeline.py on the project's score; returns the job
  GET  /api/jobs/<id>                      {state, returncode, log}
  GET  /api/fx-library                     the effect library (with installed processor plugins as plugin:<id>) and the
                                           shipped chain presets
  GET  /api/plugins                        the installed MGP plugins (scripts/plugin_host.py, docs/PLUGINS.md)
  GET  /api/plugins/<id>/file/<name>       a plugin's .wasm, panel or panel asset (only files inside its folder)
  POST /api/project/<p>/plugins/<id>/analyze  {file?, params?}: an analyzer plugin's report on a WAV under out/ (or on
                                           the stems, for an analyzer that reads them)
  GET  /api/project/<p>/plugins/files      the WAVs an analyzer can read (out/ and out/renders/), and the stems
  POST /api/plugins/<id>/enable            {on}: the plugin manager turns a plugin on or off (its state file only)
  POST /api/plugins/folders                {add | remove}: a folder on the plugin search path (nothing is copied)
  POST /api/plugins/rescan                 read the plugin folders again
  POST /api/plugins/catalog                the open-source VST3 / CLAP catalog (scripts/plugin_fetch.py)
  POST /api/plugins/catalog/<id>/fetch     download one (official release, SHA-256 checked) into the per-user cache
  POST /api/plugins/catalog/<id>/remove    delete it from the cache
  POST /api/project/<id>/upload?name=&role=&start=&source=&licence=   a recorded part (raw audio body)
  GET  /api/project/<id>/custom/<file>      a recorded part as dropped
  GET  /api/project/<p>/design/catalog     what an instrument design can be made of (designer.py)
  POST /api/project/<p>/design/start       {kind: model|hybrid, from | world | blank}: a preset to edit
  POST /api/project/<p>/design/check       {kind, preset}: the engine's problems and the project's rules
  POST /api/project/<p>/design/example     {kind: hybrid|model|vocal|sfx|environment|space}: a preset its designer's check accepts
  GET  /api/project/<p>/design/rooms       the spaces an audition can be heard in
  POST /api/project/<p>/design/audition    {kind, preset, notes?, room?, send?, solo?}: a WAV of the engine's render of a short phrase
                                              (header X-Expressive: GigaMIDI's NOMML/DNVR/DNODR of the take, scripts/expressive_metrics.py)
  POST /api/project/<p>/design/add-sfz-library {folder, name, licence, licence_read, where: project|library}: copy, scan and
                                           register an SFZ library for the designer's SFZ layers (designer.add_sfz_library)
  POST /api/project/<p>/design/testbed/(check|example|list|load|save|part|guide) the designer's test setup (testbed.py, testbed/1)
  POST /api/project/<p>/design/save        {kind, preset, overwrite?, assign? | add_track?}: presets/(hybrids|instruments)/<name>.json
  GET  /api/project/<p>/fx/chains          chain presets: shipped (copy only) and the project's own (fxpanel.py)
  POST /api/project/<p>/fx/check           {chain}: the engine's problems
  POST /api/project/<p>/fx/preview         {track, chain, start_s, end_s}: WAV of the stem segment through the chain
  POST /api/project/<p>/live/print         {track, chain}: the whole stem through the chain, for the page to play live
  POST /api/project/<p>/live/clear         {track}: drop that print; the page plays the stem and its own effects again
  GET  /api/project/<p>/live/<track>.wav   the print (docs/LIVE-PLUGINS.md)
  GET  /api/actions                        recorded action lists (scripts/actions.py); GET /api/actions/<name> one
  POST /api/project/<p>/dawproject/import?filename=  a .dawproject from a DAW as the raw body: kept, planned, not applied
  POST /api/project/<p>/dawproject/apply   {file, replace_lanes?, base_version?}: that plan through Save's checks
  POST /api/actions/save                   {name, title?, steps: [{name, args}], overwrite?};  /api/actions/delete {name}
  POST /api/project/<p>/fx/save            {name, character, chain, assign?}: presets/fx/<name>.json (+ mix fx[<inst>])
  GET  /api/project/<p>/fx/mics?track=     the track's SIMULATED microphone array (modelled instruments only)
  POST /api/project/<p>/fx/mics-preview    {track, mic_array, start_s, end_s}: WAV of the model through those mics
  POST /api/project/<p>/fx/mics-save       {track, mic_array}: the model preset's performance.mic_array
  GET  /api/project/<p>/room/catalog       spaces to start from, the material library, the score's space (rooms.py)
  POST /api/project/<p>/room/start         {from | blank, shape?}: a space preset to edit
  POST /api/project/<p>/room/analyze       {preset, source?}: Eyring per band, modes, image taps, the IR measured back
  POST /api/project/<p>/vocals/(check|lyrics|harmonize|singer|example|list|load|save|to_score) the vocal arranger (vocalarr.py)
  POST /api/project/<p>/room/audition      {preset, signal: ir|clap|stem, track?, start_s?, send?}: WAV
  POST /api/project/<p>/room/save          {preset, overwrite?, use?}: presets/spaces/<name>.json (+ the score's space)
  POST /api/project/<p>/room/material      {spec}: one material's alpha / scattering / angle curves (physical engine)
  POST /api/project/<p>/room/impulse       {preset, sr?}: WAV (float): the room's stereo bus IR, for the live preview
  POST /api/project/<p>/room/outdoor       {cfg, audition?}: the outdoor path's response (JSON) or a WAV across it
  GET  /api/project/<p>/ambience/catalog   environments, primitives, calls, biome schema (ambience.py)
  POST /api/project/<p>/ambience/start     {from | blank: layers|biome}
  POST /api/project/<p>/ambience/check     {preset}: the engine's problems and the project's rules
  POST /api/project/<p>/ambience/render    {preset, duration_s?, seed?}: {id, parts}; then GET .../ambience/part/<id>/<i>.wav
  POST /api/project/<p>/ambience/save      {preset, overwrite?, assign? | add_track?}: presets/environments/<name>.json
  POST /api/project/<p>/ambience/upload?environment=&filename=&source=&licence=   a recording (raw body), kept at
                                           sounds/ambience/<environment>/ (ambience.upload)
  GET  /api/project/<p>/ambience/sound?file=sounds/...   a recording of the project, to hear it
  POST /api/projects/new                   {name, title}: scaffold a project (setup_project.py) and open it (transfer.py)
  POST /api/films/new                      {name, title, fps, cues}: scaffold a film (setup_project.py --new-film), open its cues
  POST /api/project/<p>/midi/inspect?filename=   a MIDI file (raw body): its tracks, tempo, bar and GigaMIDI detectors
  POST /api/project/<p>/midi/apply         {file, tracks:[{index, name, instrument, role, replace?}], offset_beats?, set_tempo?}
  GET  /api/project/<p>/export/files       renders on disk (out/, midi/) and the stem count
  GET  /api/project/<p>/history            the page's undo history and unsaved edits kept with the project (undohistory.py)
  POST /api/project/<p>/history            {base, score, current, past, future, past_meta, future_meta, dirty}: written,
                                           or removed when it holds nothing
  GET  /api/project/<p>/renders            the render queue and the finished renders in out/renders/ (renderq.py)
  POST /api/project/<p>/renders/add        {range, outputs, parts, pattern, bits, loudness, render?}: queued (202)
  POST /api/project/<p>/renders/names      the same request: the file names it would write
  POST /api/project/<p>/renders/cancel     {id}: a queued request is dropped, a running one stopped
  GET  /api/project/<p>/renders/file?folder=&name=   one rendered file
  GET  /api/project/<p>/export/midi?kind=written|performed   the score as a MIDI file (performed: the humanize engine)
  GET  /api/project/<p>/export/stems.zip   every stem in one zip
  GET  /api/project/<p>/export/file?path=  one file under out/, midi/, stems/ or reports/
  GET  /api/project/<p>/spatial            deliverables (score output_targets) and the mix preset's immersive block (projectdocs.py)
  POST /api/project/<p>/spatial            {targets?: [names] | null, immersive?: {...}}: checked, then written
  POST /api/project/<p>/spatial/layout-decoder     {speakers, order?}: the render's AllRAD decoder for a speaker
                                           layout, [speakers][(order+1)^2] float32 (X-Decoder: meta); WASM layouts
  POST /api/project/<p>/spatial/headphone-filters  {sr?, order?}: the piece's MagLS decoder for the page's headphone
                                           monitor, [2][(order+1)^2][taps] float32 (header X-Filters: shape, head set)
  POST /api/project/<p>/spatial/map       {file?, expect?: [[az, el, label]]}: where an AmbiX deliverable in out/ puts its
                                           sound, per band (scripts/spatial_map.py; cached in analysis/spatial/)
  GET  /api/project/<p>/docs               the direction documents, performance presets and metadata of the project
  GET  /api/project/<p>/doc?kind=&file=    one document and its engine check
  POST /api/project/<p>/doc                {kind, file?, data | create: name}: written (old file backed up), then checked
  POST /api/project/<p>/plan               {approve: words} | {skip: words} | {sketch: {verdict, words}}: the person's own act on
                                           direction/plan.json, from a button they pressed (plan_gate.py)
  GET  /api/project/<p>/voice/presets      the voice presets the Browser lists (voicepanel.py)
  POST /api/project/<p>/voice/apply        {track, preset, score?}: a recorded part becomes a voice part with that preset
  POST /api/project/<p>/voice/check        {track}: the part's rendered voice measured against its preset, in words
  POST /api/project/<p>/voice/lane         {track, lane}: move a recorded part to the voice, music, sfx or ambience lane
  GET  /api/project/<p>/sfx/catalog        the sfx presets and what a hit can be made of (sfxdesign.py)
  POST /api/project/<p>/sfx/render         {preset, seed?, seconds?}: one hit as a WAV (header X-Sfx: the hit check, levels)
  POST /api/project/<p>/sfx/place          {sfx, at_beats, d_beats?, v?, name?}: a new effects part with that hit
  POST /api/project/<p>/sfx/upload?effect=&filename=&source=&licence=   a WAV for a recorded effect (raw body), kept at
                                           sounds/sfx/<effect>/ (sfxdesign.upload)
  GET  /api/project/<p>/sounds             the Browser's Sounds: every WAV under sounds/ and stems/ (sounds.py)
  GET  /api/project/<p>/sounds/audio?file= one of them, to hear it
  POST /api/project/<p>/sounds/place       {file, at_beats, name?, role?, source?, licence?}: a recorded part playing it
  POST /api/project/<p>/sounds/keep?filename=&source=&licence=   a take made on the page (raw body), at sounds/generated/
  GET  /api/project/<p>/instruments        the Browser's Instruments: presets, installed SFZ patches, the free library catalog
  POST /api/project/<p>/instruments/fetch  {id, parts?, licence_read}: download a free library into the project (instlib.py)
  GET  /api/project/<p>/presets            every preset kind, its presets and where each comes from (presetlib.py)
  GET  /api/project/<p>/preset?kind=&name= one preset merged, its origin and its check
  POST /api/project/<p>/preset/check       {kind, name, preset}: presets.preset_problems as the project would merge it
  POST /api/project/<p>/preset/save        {kind, name, preset, from?}: presets/<kind>/<name>.json (gate and chem read-only)
      Every save above takes "to": "library" to write the preset to the user's preset library (presets.user_dir(),
      ~/.config/music-generator/presets/, read by every project) instead of the project; the score is then left alone.
  POST /api/project/<p>/preset/preview     {kind, name, preset, phrase?, room?, send?}: a WAV (header X-Expressive)
  GET  /api/project/<p>/picture            the film picture for the Film workspace (film.py): source, timecode, cuts and
                                              their scdet scores, shots, scenes, motion, speech, hits with class windows,
                                              no-music windows, the video.* gate rows, what is prepared
  POST /api/project/<p>/picture/prepare    {force?}: the proxy (all-intra), filmstrip and guide envelope into analysis/picture/
  GET  /api/project/<p>/picture/proxy.mp4  the playback proxy (Range requests served, so the video element can seek);
                                              also filmstrip.jpg and guide.wav (the film's own sound)
  GET  /api/project/<p>/picture/frame?n=   frame n of the original as a JPEG (exact, cached)
  POST /api/project/<p>/picture/cuts       {cuts: [s], threshold?}: the reviewed cuts into the spotting cut list
  POST /api/project/<p>/picture/add        {path}: a video file becomes the picture (the film's, for a cue), then the
                                           analysis job runs (video_score.py --analyse-only) and the picture is prepared
  POST /api/project/<p>/picture/upload?filename=   a video file as the raw body (streamed to disk, never held whole):
                                           kept in the film's picture/ folder, then the same as picture/add
  POST /api/project/<p>/picture/analyse    the same job on the picture the project already has (a moved cue, a new cut)
  POST /api/project/<p>/picture/hits       {hits: [{t, class, offset_s?, kind?}] | null}: this cue's hand-spotted hits
                                           into the cue sheet (null: the picture analysis places them again)
  GET  /api/project/<p>/spotting           the film's cue sheet (spotting.py): each cue's window, no-music windows,
                                           what it has (analysed, master, certified) and each reel's gaps and overlaps
  POST /api/project/<p>/spotting           {cues: [{id, title?, reel?, in_s, out_s, no_music?, purpose?, music?, silence?}],
                                           film?: {title?, timecode_start?}}: the windows (on frames) and the notes
  POST /api/project/<p>/spotting/add       {id, title?, in_s, out_s}: a new cue (its own music project) and its entry; a
                                           cue folder taken out of the sheet before is put back
  POST /api/project/<p>/spotting/remove    {id}: the cue's entry leaves the cue sheet (its folder is kept)
  POST /api/project/<p>/picture/fit        {t, bar?, anchor_bar?, tempo_points?, keep?}: tempo points that put a bar line
                                           on the timeline time t (barfit.py); nothing is written, the page saves them
  POST /api/project/<p>/spotting/reel      {reel}: deliver/reel.py as a job, the certified masters placed on the reel
  POST /api/project/<p>/live/print-page   a part the page rendered itself, printed with the engine's effects: body = 4-byte length,
                                           {track, chain} JSON, the part's WAV; answer = the printed WAV (livefx.print_page)
  POST /api/project/<p>/components/mix    {track, edits: {part: {gain_db?, mute?}}, solo?}: the track's components summed with the
                                           page's unsaved edits, as a WAV laid out like the track's stem (envmix.py)
  POST /api/project/<p>/sfz/preview       {track, score?, sr?}: what the page's own sampler (preview_dsp.wasm ABI 11,
                                           sfz-worker.js) needs to play an SFZ part: its patches' text, the notes as the
                                           render prepares them, the dynamics curve and the round-robin draws (sfzpreview.py)
  GET  /api/project/<p>/sfz/sample?lib=&path=   one sample of an installed SFZ library (only from inside its folder)
  GET  /api/project/<p>/program?sr=        the dialogue program's gain curves for live listening (program.py): duck,
                                           band split, swell, bed and guide gains at control rate, the loudness target
  GET  /api/layouts[?project=<p>]           loudspeaker layouts (shipped + the project's), with their target's LFE roles
  GET  /api/copilot/settings               the AI co-pilot's model service, model and which keys are set (never a key)
  POST /api/copilot/settings               {provider?, base_url?, model?, tool_mode?, max_tokens?, api_key?, clear_key?}: kept
                                              in the user's own config folder, never in the repository (copilot.py)
  POST /api/copilot/models                 {provider?, base_url?}: the models the service lists
  POST /api/copilot/chat                   {messages, tools, system?}: the model's next turn (OpenAI-style, Anthropic or Gemini)
  GET  /api/copilot/rules[?file=&heading=&search=&offset=]   AGENTS.md, SKILL.md, CHECKLIST.md and references/, read-only
  GET  /api/copilot/project/<pid>[?part=&file=&offset=]   the project's plan sheet, direction, research notes, presets,
                                              STATUS.md and quality report for the agent panel, read-only (agentctx.py)
  GET  /<file>                             the page, from mixer-ui/web/ (unless --api-only)
"""
import argparse
import json
import mimetypes
import os
import re
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import common  # noqa: E402  (puts scripts/ on sys.path)
import fastio  # noqa: E402
import uibridge  # noqa: E402
import copilot  # noqa: E402
import ambience  # noqa: E402
import compose_tools  # noqa: E402
import designer  # noqa: E402
import edits  # noqa: E402
import film  # noqa: E402
import barfit  # noqa: E402
import program  # noqa: E402
import spotting  # noqa: E402
import fxpanel  # noqa: E402
import livefx  # noqa: E402
import dawimport  # noqa: E402
import gatepanel  # noqa: E402
import undohistory  # noqa: E402
import jobs  # noqa: E402
import layouts  # noqa: E402
import uploads  # noqa: E402
import presetlib  # noqa: E402
import instlib  # noqa: E402
import sfxdesign  # noqa: E402
import plugins  # noqa: E402
import sounds  # noqa: E402
import voicepanel  # noqa: E402
import projectdocs  # noqa: E402
import transfer  # noqa: E402
import projects  # noqa: E402
import renderq  # noqa: E402
import rooms  # noqa: E402
import session  # noqa: E402
import sfzpreview  # noqa: E402
import envmix  # noqa: E402

LOOPBACK = re.compile(r'^https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$')
WEB = {'dir': common.WEB_DIR}
# Host names a request may name (DNS rebinding: a page on another domain that resolves to 127.0.0.1 sends its own name)
HOSTS = {'127.0.0.1', 'localhost', '[::1]', '::1'}
# POST actions on /api/project/<p>/... that only read the project (auditions, checks, previews): every other one changes
# files and runs under the project's write lock (common.project_lock), so two of them never interleave.
READ_ACTIONS = {'forget', 'start', 'check', 'audition', 'analyze', 'preview', 'mics-preview', 'stage-preview', 'inspect', 'render',
                'telemetry', 'versions', 'suggest', 'idioms', 'dawproject', 'fit', 'example', 'lyrics', 'harmonize', 'singer'}



def _actions_post(path, body):
    """POST /api/actions/save {name, title?, steps, overwrite?} | /api/actions/delete {name}."""
    import actions
    if path == ['save']:
        return actions.save({k: body[k] for k in ('name', 'title', 'steps') if k in body}, overwrite=body.get('overwrite') is True)
    if path == ['delete']:
        return actions.delete(body.get('name'))
    raise KeyError(f'no action route /api/actions/{"/".join(path)}')


def byte_range(header, size):
    """A `Range: bytes=...` header -> (first, last) inclusive, None (no range, or one this server does not serve:
    several ranges, another unit) or 'unsatisfiable' (416)."""
    m = re.fullmatch(r'\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*', header or '')
    if not m or (not m.group(1) and not m.group(2)):
        return None
    if not m.group(1):                                   # bytes=-N: the last N bytes
        n = int(m.group(2))
        return (max(0, size - n), size - 1) if n > 0 and size > 0 else 'unsatisfiable'
    first = int(m.group(1))
    last = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
    if first >= size or last < first:
        return 'unsatisfiable'
    return first, last


_ENGINE_STATUS = None


def _engine_status():
    """Whether the compiled engine matches its source, asked once per server (an import and two file reads)."""
    global _ENGINE_STATUS
    if _ENGINE_STATUS is None:
        try:
            import engine_build_check
            st = engine_build_check.status()
            _ENGINE_STATUS = dict(ok=st['ok'], messages=st['messages'])
        except Exception as exc:                       # never let a status probe break startup
            _ENGINE_STATUS = dict(ok=True, messages=[], error=str(exc))
    return _ENGINE_STATUS

# A request the page dropped (a reload, a closed tab, a cancelled long-poll): writing to it fails with one of these
# (WinError 10053 on Windows), and so would a 500 sent back on the same socket.
CLIENT_GONE = (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], CLIENT_GONE):
            return                                      # the client went away mid-answer: not an error of the server
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = 'MixerAPI/1'
    # HTTP/1.1 keeps the connection open between the page's requests (dozens of modules and stems on open), so each
    # one skips a new TCP handshake. Every response below states its length; an error closes the connection, since
    # a refused request may leave its body unread on the socket.
    protocol_version = 'HTTP/1.1'
    _head = False

    def log_message(self, fmt, *args):
        if os.environ.get('MIXER_UI_VERBOSE'):
            super().log_message(fmt, *args)

    def _origin_ok(self):
        o = self.headers.get('Origin')
        return (not o) or bool(LOOPBACK.match(o))

    def _host_ok(self):
        h = (self.headers.get('Host') or '').strip().lower()
        if not h:
            return True                                  # HTTP/1.0 clients (curl -0) send none
        if h.startswith('['):                            # [::1] or [::1]:8765
            name = h[:h.index(']') + 1] if ']' in h else h
        else:                                            # name or name:port (a bare IPv6 address has several colons)
            name = h.split(':', 1)[0] if h.count(':') <= 1 else h
        return name in HOSTS

    def _send(self, code, body, ctype='application/json; charset=utf-8', headers=None):
        data = body if isinstance(body, (bytes, bytearray)) else json.dumps(body, default=str, separators=(',', ':')).encode('utf-8')
        gz = fastio.wants_gzip(self.headers.get('Accept-Encoding'), ctype, len(data))
        if gz:
            data = fastio.gzip_bytes(data)
        if code >= 400:
            self.close_connection = True
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        if gz:
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Vary', 'Accept-Encoding')
        if code >= 400:
            self.send_header('Connection', 'close')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        o = self.headers.get('Origin')
        if o and LOOPBACK.match(o):
            self.send_header('Access-Control-Allow-Origin', o)
            self.send_header('Vary', 'Origin')
        self.end_headers()
        if not self._head:
            self.wfile.write(data)

    def _file(self, path):
        # A file (a stem, a recording, the page's own code) is revalidated, never re-sent unchanged: the ETag is its
        # size and modification time, so reopening a project does not download hundreds of MB of stems again, and a
        # re-render (new mtime) is fetched fresh.
        if not os.path.isfile(path):
            return self._send(404, {'error': 'not found'})
        st = os.stat(path)
        etag = f'"{st.st_size:x}-{st.st_mtime_ns:x}"'
        ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        if path.endswith('.js'):
            ctype = 'text/javascript; charset=utf-8'
        elif path.endswith('.wasm'):
            ctype = 'application/wasm'
        if etag in [t.strip() for t in (self.headers.get('If-None-Match') or '').split(',')]:
            self.send_response(304)
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', 'no-cache')
            self._isolate(ctype)
            self._cors()
            return self.end_headers()
        # A video element seeks with Range requests; without them it can only play from the start. One range per
        # request (what browsers send for media); If-Range with a stale ETag gets the whole file, as RFC 9110 says.
        span = byte_range(self.headers.get('Range'), st.st_size)
        if span is not None and self.headers.get('If-Range') not in (None, etag):
            span = None
        if span == 'unsatisfiable':
            self.send_response(416)
            self.send_header('Content-Range', f'bytes */{st.st_size}')
            self.send_header('Content-Length', '0')
            self._cors()
            return self.end_headers()
        if span is None and fastio.wants_gzip(self.headers.get('Accept-Encoding'), ctype, st.st_size):
            data = fastio.gzip_file(path, etag)          # page code and JSON: compressed once per version, kept
            self.send_response(200)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Encoding', 'gzip')
            self.send_header('Vary', 'Accept-Encoding')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('ETag', etag)
            self.send_header('Cache-Control', 'no-cache')
            self._isolate(ctype)
            self._cors()
            self.end_headers()
            if not self._head:
                self.wfile.write(data)
            return
        first, last = span if span else (0, st.st_size - 1)
        self.send_response(206 if span else 200)
        self.send_header('Content-Type', ctype)
        self.send_header('Accept-Ranges', 'bytes')
        self.send_header('Content-Length', str(max(0, last - first + 1)))
        if span:
            self.send_header('Content-Range', f'bytes {first}-{last}/{st.st_size}')
        self.send_header('ETag', etag)
        self.send_header('Cache-Control', 'no-cache')
        self._isolate(ctype)
        self._cors()
        self.end_headers()
        if self._head:
            return
        with open(path, 'rb') as fh:
            fh.seek(first)
            left = last - first + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def _isolate(self, ctype):
        # The page is cross-origin isolated (COOP + COEP), so the preview can share memory between the audio thread
        # and its render-ahead workers (SharedArrayBuffer). COEP has to be on EVERY response, not only the page: a
        # dedicated worker whose script comes without it is blocked (net::ERR_BLOCKED_BY_RESPONSE) by an isolated page,
        # which silently turned the render-ahead workers and the SFZ worker off. CORP cross-origin lets the page's own
        # files load for a page hosted elsewhere (--api-only); its one outside script, Three.js from unpkg, loads with
        # CORS. MIXER_ISOLATE=0 turns it off; the preview then runs on the audio thread alone.
        if os.environ.get('MIXER_ISOLATE', '1') == '0':
            return
        if ctype.startswith('text/html'):
            self.send_header('Cross-Origin-Opener-Policy', 'same-origin')
        self.send_header('Cross-Origin-Embedder-Policy', 'require-corp')
        self.send_header('Cross-Origin-Resource-Policy', 'cross-origin')

    def _cors(self):
        o = self.headers.get('Origin')
        if o and LOOPBACK.match(o):
            self.send_header('Access-Control-Allow-Origin', o)
            self.send_header('Vary', 'Origin')

    def _length(self, limit):
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            raise ValueError('Content-Length is not a number')
        if n < 0:
            raise ValueError('Content-Length is negative')
        if n > limit:
            raise ValueError('request too large')
        return n

    def _body(self):
        n = self._length(8 * 1024 * 1024)
        raw = self.rfile.read(n) if n else b'{}'
        try:
            body = json.loads(raw.decode('utf-8') or '{}')
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f'the request body is not JSON ({exc})')
        if not isinstance(body, dict):
            raise ValueError('the request body must be a JSON object')
        return body

    def _guard(self, fn):
        try:
            if not self._host_ok():
                return self._send(403, {'error': 'unknown Host (the mixer answers loopback names only)'})
            if not self._origin_ok():
                return self._send(403, {'error': 'cross-origin request refused (loopback origins only)'})
            return fn()
        except KeyError as exc:
            msg = exc.args[0] if exc.args else ''
            if isinstance(msg, str) and ' ' in msg:     # a deliberate "no such ..." of the API
                return self._send(404, {'error': msg})
            traceback.print_exc()                       # a missing key in a payload or a file: a bug, not a missing thing
            return self._send(500, {'error': f'missing key {msg!r} (a malformed request or file)'})
        except ValueError as exc:
            return self._send(400, {'error': str(exc)})
        except CLIENT_GONE:
            self.close_connection = True                # the page dropped the request (reload, close, cancelled wait):
            return None                                 # nothing to answer and nothing to log
        except Exception as exc:
            traceback.print_exc()
            return self._send(500, {'error': f'{type(exc).__name__}: {exc}'})

    def do_OPTIONS(self):
        if not self._host_ok() or not self._origin_ok():
            return self._send(403, {'error': 'cross-origin request refused'})
        self.send_response(204)
        self.send_header('Content-Length', '0')
        o = self.headers.get('Origin')
        if o:
            self.send_header('Access-Control-Allow-Origin', o)
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type')
            self.send_header('Vary', 'Origin')
        self.end_headers()

    def do_GET(self):
        parts = [p for p in unquote(urlparse(self.path).path).split('/') if p]
        self._guard(lambda: self._get(parts))

    def do_HEAD(self):
        # The same answer as GET without its body: a client can ask a stem's size and version before fetching it.
        self._head = True
        try:
            self.do_GET()
        finally:
            self._head = False

    def do_POST(self):
        parts = [p for p in unquote(urlparse(self.path).path).split('/') if p]
        if len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'upload':
            return self._guard(lambda: self._locked(parts[2], self._upload))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['midi', 'inspect']:
            return self._guard(lambda: self._midi_in(parts[2]))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['dawproject', 'import']:
            return self._guard(lambda: self._locked(parts[2], self._daw_in))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['sfx', 'upload']:
            return self._guard(lambda: self._locked(parts[2], self._sfx_upload))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['ambience', 'upload']:
            return self._guard(lambda: self._locked(parts[2], self._amb_upload))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['live', 'print-page']:
            return self._guard(lambda: self._print_page(parts[2]))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['picture', 'upload']:
            return self._guard(lambda: self._video_upload(parts[2]))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['sounds', 'keep']:
            return self._guard(lambda: self._locked(parts[2], self._keep_take))
        if parts[:2] == ['api', 'ui']:
            return self._guard(lambda: self._send(200, uibridge.post(parts[2:], self._body())))
        if parts[:2] == ['api', 'copilot']:              # the co-pilot's model calls (copilot.py): never touch a project
            return self._guard(lambda: self._send(200, copilot.post(parts[2:], self._body())))
        if parts[:2] == ['api', 'plugins']:              # the plugin manager (plugins.py): its state file, never a project
            return self._guard(lambda: self._send(200, plugins.post(parts[2:], self._body())))
        if parts[:2] == ['api', 'actions']:              # recorded action lists (scripts/actions.py): never a project
            return self._guard(lambda: self._send(200, _actions_post(parts[2:], self._body())))
        self._guard(lambda: self._post_locked(parts))

    def _post_locked(self, parts):
        body = self._body()
        if len(parts) >= 4 and parts[:2] == ['api', 'project'] and parts[-1] not in READ_ACTIONS:
            with common.project_lock(projects.project_dir(parts[2])):
                return self._post(parts, body)
        return self._post(parts, body)

    def _locked(self, pid, fn):
        with common.project_lock(projects.project_dir(pid)):
            return fn(pid)

    def _upload(self, pid):
        """A recorded file as the raw request body; its name, role, start and licence in the query (uploads.py)."""
        n = self._length(uploads.MAX_BYTES)
        data = self.rfile.read(n) if n else b''
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        res = uploads.add_recording(pid, data, q)
        return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))

    def _sfx_upload(self, pid):
        """A sound for a recorded effect as the raw body; the effect, file name, source and licence in the query."""
        n = self._length(sfxdesign.MAX_UPLOAD)
        data = self.rfile.read(n) if n else b''
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        return self._send(200, sfxdesign.upload(pid, data, q))

    def _amb_upload(self, pid):
        """A recording for an ambience or a biome as the raw body; the environment, file name, source and licence in the query."""
        n = self._length(ambience.MAX_UPLOAD)
        data = self.rfile.read(n) if n else b''
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        return self._send(200, ambience.upload(pid, data, q))

    def _print_page(self, pid):
        """A part the page rendered (no stem on disk) printed with the engine's effects: the request is the chain then the
        part's WAV (livefx.print_page); the answer is the printed WAV. No project lock: a print takes seconds."""
        n = self._length(1 << 30)
        data = self.rfile.read(n) if n else b''
        return self._send(200, livefx.print_page(pid, data), 'audio/wav')

    def _video_upload(self, pid):
        """A video file as the raw request body, streamed to disk (film.receive_video); its name in ?filename=. The
        project lock is taken only for the rename and the start of the analysis, not while gigabytes arrive."""
        n = self._length(film.UPLOAD_MAX_BYTES)
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        return self._send(202, film.receive_video(pid, self.rfile, n, q.get('filename', '')))

    def _keep_take(self, pid):
        """A take made on the page (raw WAV body) kept at sounds/generated/ (sounds.keep)."""
        n = self._length(sfxdesign.MAX_UPLOAD)
        data = self.rfile.read(n) if n else b''
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        return self._send(200, sounds.keep(pid, data, q))

    def _midi_in(self, pid):
        """A MIDI file as the raw request body (transfer.midi_inspect); its file name in ?filename=."""
        n = self._length(transfer.MAX_MIDI)
        data = self.rfile.read(n) if n else b''
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        return self._send(200, transfer.midi_inspect(pid, data, q.get('filename', '')))

    def _daw_in(self, pid):
        """A .dawproject as the raw request body (dawimport.receive); its file name in ?filename=."""
        n = self._length(dawimport.MAX_BYTES)
        data = self.rfile.read(n) if n else b''
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        return self._send(200, dawimport.receive(pid, data, q.get('filename', '')))

    def _download(self, data, filename, ctype):
        return self._send(200, data, ctype, {'Content-Disposition': f'attachment; filename="{filename}"'})

    def _get(self, parts):
        if parts[:1] == ['api']:
            q = parse_qs(urlparse(self.path).query)
            if parts[1:2] == ['ui']:                     # the UI bridge (uibridge.py): never touches a project
                return self._send(200, uibridge.get(parts[2:], q))
            if parts[1:2] == ['copilot']:
                return self._send(200, copilot.get(parts[2:], q))
            if parts[1:] == ['projects']:
                return self._send(200, projects.list_projects())
            if parts[1:] == ['startup']:
                return self._send(200, dict(opened_id=projects.opened_id(), engine=_engine_status()))
            if parts[1:] == ['browse']:
                return self._send(200, projects.browse((q.get('path') or [None])[0],
                                                       (q.get('hidden') or [''])[0] in ('1', 'true')))
            if len(parts) == 3 and parts[1] == 'schema':
                import schema_check
                if not re.fullmatch(r'[a-z][a-z0-9_]*(\.[a-z0-9_]+)?', parts[2]):
                    raise KeyError(f'no schema {parts[2]!r}')
                try:
                    return self._send(200, schema_check.load(parts[2]))
                except FileNotFoundError as exc:
                    raise KeyError(str(exc)) from exc
            if parts[1:] == ['licenses']:
                return self._send(200, projectdocs.license_choices())
            if parts[1:] == ['fx-library']:
                return self._send(200, session._fx_library())
            if parts[1:] == ['plugins']:
                return self._send(200, plugins.listing())
            if parts[1:] == ['actions']:
                import actions
                return self._send(200, {'actions': actions.listing(), 'folder': actions.folder()})
            if len(parts) == 3 and parts[1] == 'actions':
                import actions
                return self._send(200, actions.load(parts[2]))
            if len(parts) == 5 and parts[1] == 'plugins' and parts[3] == 'file':
                return self._file(plugins.file_path(parts[2], parts[4]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3:] == ['plugins', 'files']:
                return self._send(200, plugins.files(parts[2]))
            if parts[1:] == ['layouts']:
                return self._send(200, layouts.list_layouts((q.get('project') or [None])[0]))
            if len(parts) == 3 and parts[1] == 'project':
                return self._send(200, session.session(parts[2], (q.get('score') or [None])[0]))
            if parts[3:] == ['sfz', 'sample'] and parts[1] == 'project':
                return self._file(sfzpreview.sample_file(parts[2], (q.get('lib') or [''])[0], (q.get('path') or [''])[0]))
            if parts[3:] == ['fx', 'chains'] and parts[1] == 'project':
                return self._send(200, fxpanel.chains(parts[2]))
            if parts[3:] == ['fx', 'mics'] and parts[1] == 'project':
                return self._send(200, fxpanel.mics(parts[2], (q.get('track') or [''])[0]))
            if parts[3:] == ['room', 'catalog'] and parts[1] == 'project':
                return self._send(200, rooms.catalog(parts[2]))
            if parts[3:] == ['ambience', 'catalog'] and parts[1] == 'project':
                return self._send(200, ambience.catalog(parts[2]))
            if parts[3:] == ['ambience', 'sound'] and parts[1] == 'project':
                q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                return self._send(200, ambience.sound(parts[2], q.get('file')), 'audio/wav')
            if len(parts) == 7 and parts[1] == 'project' and parts[3:5] == ['ambience', 'part']:
                return self._send(200, ambience.part(parts[2], parts[5], parts[6].removesuffix('.wav')), 'audio/wav')
            if parts[3:] == ['design', 'rooms'] and parts[1] == 'project':
                return self._send(200, designer.rooms(parts[2]))
            if parts[3:] == ['design', 'catalog'] and parts[1] == 'project':
                return self._send(200, designer.catalog(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'version':
                return self._send(200, dict(version=common.project_version(projects.project_dir(parts[2]))))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'versions':
                return self._send(200, jobs.list_versions(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'picture':
                return self._send(200, film.picture(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'spotting':
                return self._send(200, spotting.spotting(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'program':
                return self._send(200, program.curves(parts[2], (q.get('sr') or ['48000'])[0]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'picture':
                if parts[4] == 'frame':
                    return self._file(film.frame(parts[2], (q.get('n') or ['0'])[0]))
                return self._file(film.media_path(parts[2], parts[4]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'gate':
                return self._send(200, gatepanel.gate_report(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'hollywood-seating':
                return self._send(200, gatepanel.hollywood_seating(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'soundbanks':
                return self._send(200, gatepanel.soundbanks(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'history':
                return self._send(200, undohistory.load(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'renders':
                return self._send(200, renderq.listing(parts[2]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3:] == ['renders', 'file']:
                return self._file(renderq.file_path(parts[2], (q.get('folder') or [''])[0], (q.get('name') or [''])[0]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3:] == ['versions', 'audio']:
                return self._file(jobs.version_audio_path(parts[2], (q.get('file') or [''])[0]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'compose':
                pid, act = parts[2], parts[4]
                if act == 'suggest':
                    return self._send(200, compose_tools.suggest(pid, (q.get('brief') or [''])[0]))
                if act == 'idioms':
                    return self._send(200, compose_tools.idioms_catalog())
                if act == 'notes-plan':
                    return self._send(200, compose_tools.notes_plan_get(pid))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'telemetry':
                return self._file(os.path.join(projects.project_dir(parts[2]), 'stems', 'telemetry.json'))
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'custom':
                sd = os.path.join(projects.project_dir(parts[2]), 'stems', 'custom')
                if parts[4] not in (os.listdir(sd) if os.path.isdir(sd) else []):
                    return self._send(404, {'error': 'no such recording'})
                return self._file(os.path.join(sd, parts[4]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'stem':
                sd = os.path.join(projects.project_dir(parts[2]), 'stems')
                if parts[4] not in (os.listdir(sd) if os.path.isdir(sd) else []):
                    return self._send(404, {'error': 'no such stem'})
                return self._file(os.path.join(sd, parts[4]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'live':
                try:
                    return self._file(livefx.file_path(parts[2], parts[4]))
                except KeyError:
                    return self._send(404, {'error': 'no such print'})
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'component':
                cd = os.path.join(projects.project_dir(parts[2]), 'stems', 'components')
                if parts[4] not in (os.listdir(cd) if os.path.isdir(cd) else []):
                    return self._send(404, {'error': 'no such component'})
                return self._file(os.path.join(cd, parts[4]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'sounds':
                return self._send(200, sounds.listing(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] == 'instruments':
                return self._send(200, instlib.catalog(parts[2]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3:] == ['sounds', 'audio']:
                return self._send(200, sounds.audio(parts[2], (q.get('file') or [''])[0]), 'audio/wav')
            if len(parts) == 5 and parts[1] == 'project' and parts[3:] == ['voice', 'presets']:
                return self._send(200, voicepanel.catalog(parts[2]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3:] == ['sfx', 'catalog']:
                return self._send(200, sfxdesign.catalog(parts[2]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] in ('presets', 'preset'):
                if parts[3] == 'presets':
                    return self._send(200, presetlib.catalog(parts[2]))
                return self._send(200, presetlib.open_preset(parts[2], (q.get('kind') or [''])[0], (q.get('name') or [''])[0]))
            if len(parts) == 4 and parts[1] == 'project' and parts[3] in ('spatial', 'docs', 'doc'):
                pid = parts[2]
                if parts[3] == 'spatial':
                    return self._send(200, projectdocs.spatial(pid))
                if parts[3] == 'docs':
                    return self._send(200, projectdocs.docs(pid))
                return self._send(200, projectdocs.doc_get(pid, (q.get('kind') or [''])[0], (q.get('file') or [None])[0]))
            if len(parts) == 5 and parts[1] == 'project' and parts[3] == 'export':
                pid, what = parts[2], parts[4]
                if what == 'files':
                    return self._send(200, transfer.files(pid))
                if what == 'stems.zip':
                    return self._download(*transfer.stems_zip(pid), 'application/zip')
                if what == 'midi':
                    return self._download(*transfer.midi_export(pid, (q.get('kind') or ['written'])[0],
                                                                (q.get('score') or [None])[0]), 'audio/midi')
                if what == 'file':
                    data, name = transfer.download(pid, (q.get('path') or [''])[0])
                    ctype = 'audio/wav' if name.endswith('.wav') else 'audio/midi' if name.endswith(('.mid', '.midi')) else 'application/octet-stream'
                    return self._download(data, name, ctype)
            if len(parts) == 3 and parts[1] == 'jobs':
                job = jobs.JOBS.get(parts[2])
                if not job:
                    return self._send(404, {'error': 'no such job'})
                return self._send(200, dict(job, log=job['log'][-400:]))
            return self._send(404, {'error': 'unknown route'})
        if not WEB['dir']:
            return self._send(404, {'error': 'API only: serve mixer-ui/web/ separately'})
        root = os.path.abspath(WEB['dir'])
        target = os.path.normpath(os.path.join(root, *(parts or ['index.html'])))
        if target != root and not target.startswith(root + os.sep):
            return self._send(403, {'error': 'outside the web folder'})
        return self._file(target)

    def _post(self, parts, body):
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'vocals':
            import vocalarr                    # the vocal arranger (vocal_arrangement/1): several singers on one timeline
            pid, act = parts[2], parts[4]
            if act == 'singer':
                return self._send(200, vocalarr.singer(pid, body), 'audio/wav')
            if act in ('save', 'to_score'):
                res = getattr(vocalarr, act)(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
            if act in ('check', 'load'):
                return self._send(200, getattr(vocalarr, act)(pid, body))
            if act in ('lyrics', 'harmonize'):
                return self._send(200, getattr(vocalarr, act)(body))
            if act == 'list':
                return self._send(200, vocalarr.list_(pid))
            if act == 'example':
                return self._send(200, dict(arrangement=vocalarr.example(pid), keys=dict(
                    scales=list(vocalarr.SCALES), tonics=list(vocalarr.TONICS), intervals=list(vocalarr.INTERVALS),
                    note_extra=sorted(vocalarr.NOTE_EXTRA), gain_db=vocalarr.GAIN_DB, pan=vocalarr.PAN, max_singers=vocalarr.MAX_SINGERS)))
        if len(parts) == 6 and parts[:2] == ['api', 'project'] and parts[3:5] == ['design', 'testbed']:
            import testbed                     # the designer's test setup (testbed/1): rack, placement, arrangement
            pid, act = parts[2], parts[5]
            if act == 'part':
                return self._send(200, testbed.part(pid, body), 'audio/wav')
            if act == 'save':
                res = testbed.save(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
            if act in ('check', 'example', 'load'):
                return self._send(200, getattr(testbed, act)(pid, body))
            if act == 'list':
                return self._send(200, testbed.list_(pid))
            if act == 'guide':
                return self._send(200, dict(guide=testbed.guide()))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['sfz', 'preview']:
            return self._send(200, sfzpreview.spec(parts[2], body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'design':
            pid, act = parts[2], parts[4]
            if act == 'start':
                return self._send(200, designer.start(pid, body))
            if act == 'check':
                return self._send(200, designer.check(pid, body))
            if act == 'example':
                return self._send(200, designer.example(pid, body))
            if act == 'templates':
                return self._send(200, designer.templates(pid, body))
            if act == 'guide':
                return self._send(200, designer.guide(pid, body))
            if act == 'audition':
                wav, meta = designer.audition(pid, body, want_meta=True)
                return self._send(200, wav, 'audio/wav', {'X-Expressive': json.dumps(meta, separators=(',', ':'))})
            if act == 'add-sfz-library':
                res = designer.add_sfz_library(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
            if act == 'save':
                res = designer.save(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['components', 'mix']:
            wav, meta = envmix.mix(parts[2], body)
            return self._send(200, wav, 'audio/wav', {'X-Components': json.dumps(meta, separators=(',', ':'))})
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] in ('room', 'ambience'):
            pid, act, mod = parts[2], parts[4], (rooms if parts[3] == 'room' else ambience)
            if act == 'start':
                return self._send(200, mod.start(pid, body))
            if act in ('analyze', 'check') and hasattr(mod, act):
                return self._send(200, getattr(mod, act)(pid, body))
            if act == 'audition' and mod is rooms:
                return self._send(200, rooms.audition(pid, body), 'audio/wav')
            if act == 'stage-preview' and mod is rooms:
                return self._send(200, rooms.stage_preview(pid, body), 'audio/wav')
            if act == 'material' and mod is rooms:
                return self._send(200, rooms.material(pid, body))
            if act == 'impulse' and mod is rooms:
                return self._send(200, rooms.impulse(pid, body), 'audio/wav')
            if act == 'outdoor' and mod is rooms:
                res = rooms.outdoor(pid, body)
                return self._send(200, res, 'audio/wav') if isinstance(res, bytes) else self._send(200, res)
            if act == 'render' and mod is ambience:
                return self._send(200, ambience.render(pid, body))
            if act == 'save':
                res = mod.save(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['dawproject', 'apply']:
            res = dawimport.apply(parts[2], body)
            code = 409 if res.get('conflict') else 200 if res['ok'] else 400
            return self._send(code, res if code == 200 else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'live':
            pid, act = parts[2], parts[4]
            if act == 'print':
                return self._send(200, livefx.print_part(pid, body))
            if act == 'clear':
                return self._send(200, livefx.clear(pid, body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'fx':
            pid, act = parts[2], parts[4]
            if act == 'check':
                return self._send(200, fxpanel.check(pid, body))
            if act == 'preview':
                return self._send(200, fxpanel.preview(pid, body), 'audio/wav')
            if act == 'mics-preview':
                return self._send(200, fxpanel.mic_preview(pid, body), 'audio/wav')
            if act in ('save', 'mics-save'):
                res = (fxpanel.save_chain if act == 'save' else fxpanel.save_mics)(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if parts == ['api', 'open']:
            return self._send(200, projects.open_path(body.get('path'), adopt=body.get('adopt') is True))
        if parts == ['api', 'validate']:
            import schema_check
            name = str(body.get('schema') or '')
            if not re.fullmatch(r'[a-z][a-z0-9_]*(\.[a-z0-9_]+)?', name):
                raise ValueError('schema: a schema name, e.g. project.mgproj')
            try:
                schema = schema_check.load(name)
            except FileNotFoundError as exc:
                raise KeyError(str(exc)) from exc
            return self._send(200, dict(problems=[dict(path=p, message=m) for p, m in
                                                  schema_check.validate(body.get('data'), schema)]))
        if parts == ['api', 'adopt']:
            return self._send(200, projects.adopt(body.get('path')))
        if parts == ['api', 'projects', 'new']:
            res = transfer.new_project(body)
            return self._send(200, dict(res, opened=projects.open_path(res['path'])))
        if parts == ['api', 'films', 'new']:
            res = transfer.new_film(body)
            return self._send(200, dict(res, opened=projects.open_path(res['path'])))
        if parts[:2] == ['api', 'project'] and parts[3:] == ['instruments', 'fetch']:
            return self._send(200, instlib.fetch(parts[2], body))
        if parts[:2] == ['api', 'project'] and parts[3:] == ['sounds', 'place']:
            res = sounds.place(parts[2], body)
            return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'sfx':
            pid, act = parts[2], parts[4]
            if act == 'render':
                wav, meta = sfxdesign.render(pid, body)
                return self._send(200, wav, 'audio/wav', {'X-Sfx': json.dumps(meta, separators=(',', ':'))})
            if act == 'place':
                return self._send(200, sfxdesign.place(pid, body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'preset':
            pid, act = parts[2], parts[4]
            if act == 'check':
                return self._send(200, presetlib.check(pid, body))
            if act == 'save':
                res = presetlib.save(pid, body)
                return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
            if act == 'preview':
                wav, meta = presetlib.preview(pid, body)
                return self._send(200, wav, 'audio/wav', {'X-Expressive': json.dumps(meta, separators=(',', ':'))})
        if len(parts) == 6 and parts[:2] == ['api', 'project'] and parts[3] == 'plugins' and parts[5] == 'analyze':
            return self._send(200, plugins.analyze(parts[2], parts[4], body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['spatial', 'map']:
            return self._send(200, projectdocs.spatial_map(parts[2], body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['spatial', 'layout-decoder']:
            data, meta = projectdocs.layout_decoder(body)
            return self._send(200, data, 'application/octet-stream',
                              {'X-Decoder': json.dumps(meta, separators=(',', ':'))})
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['spatial', 'headphone-filters']:
            data, meta = projectdocs.headphone_filters(parts[2], body)
            return self._send(200, data, 'application/octet-stream',
                              {'X-Filters': json.dumps(meta, separators=(',', ':'))})
        if len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'license':
            return self._send(200, projectdocs.license_set(parts[2], body))
        if len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'plan':
            return self._send(200, projectdocs.plan_act(parts[2], body))
        if len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] in ('spatial', 'doc'):
            res = (projectdocs.spatial_save if parts[3] == 'spatial' else projectdocs.doc_save)(parts[2], body)
            return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['midi', 'apply']:
            res = transfer.midi_apply(parts[2], body)
            return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 4 and parts[:2] == ['api', 'project']:
            pid, action = parts[2], parts[3]
            if action == 'forget':
                return self._send(200, projects.forget(pid))
            if action == 'save':
                res = edits.save(pid, body)
                # a dry run is a plan (its problems are its content); a conflict is 409; a refused save is 400
                code = 409 if res.get('conflict') else 200 if res['ok'] or res.get('dry_run') else 400
                return self._send(code, res if code == 200 else dict(res, error='; '.join(res['problems'])))
            if action == 'render':
                return self._send(202, dict(jobs.start_render(pid, body), log=[]))
            if action == 'telemetry':
                return self._send(200, jobs.compute_telemetry(pid))
            if action == 'dawproject':
                return self._send(200, jobs.export_dawproject(pid, body))
            if action == 'sidecar':
                return self._send(200, jobs.save_sidecar(pid, body.get('kind', ''), body.get('data', {}), body.get('seq')))
            if action == 'versions':
                return self._send(200, jobs.list_versions(pid))
            if action == 'history':
                return self._send(200, undohistory.save(pid, body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'renders':
            pid, act = parts[2], parts[4]
            if act == 'add':
                return self._send(202, renderq.submit(pid, body))
            if act == 'cancel':
                return self._send(200, renderq.cancel(pid, body))
            if act == 'names':
                return self._send(200, renderq.preview(pid, body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'versions':
            pid, act = parts[2], parts[4]
            if act == 'tag':
                return self._send(200, jobs.tag_version(pid, body))
            if act == 'rollback':
                return self._send(200, jobs.rollback_version(pid, body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'picture':
            if parts[4] == 'prepare':
                return self._send(200, film.prepare(parts[2], body))
            if parts[4] == 'cuts':
                return self._send(200, film.save_cuts(parts[2], body))
            if parts[4] == 'add':
                return self._send(202, film.add_video(parts[2], body))
            if parts[4] == 'analyse':
                return self._send(202, film.analyse(parts[2]))
            if parts[4] == 'hits':
                return self._send(200, spotting.save_hits(parts[2], body))
            if parts[4] == 'fit':
                return self._send(200, barfit.fit(parts[2], body))
        if len(parts) == 4 and parts[:2] == ['api', 'project'] and parts[3] == 'spotting':
            return self._send(200, spotting.save_spotting(parts[2], body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'spotting':
            if parts[4] == 'add':
                return self._send(200, spotting.add_cue(parts[2], body))
            if parts[4] == 'reel':
                return self._send(202, spotting.build_reel(parts[2], body))
            if parts[4] == 'remove':
                return self._send(200, spotting.remove_cue(parts[2], body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'voice' and parts[4] in ('apply', 'check', 'lane'):
            res = dict(apply=voicepanel.apply, check=voicepanel.check, lane=voicepanel.lane)[parts[4]](parts[2], body)
            return self._send(200 if res['ok'] else 400, res if res['ok'] else dict(res, error='; '.join(res['problems'])))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3:] == ['soundbanks', 'assign']:
            return self._send(200, gatepanel.assign_instrument(parts[2], body))
        if len(parts) == 5 and parts[:2] == ['api', 'project'] and parts[3] == 'compose':
            pid, act = parts[2], parts[4]
            if act == 'save-suggestions':
                return self._send(200, compose_tools.save_suggestions(pid, body))
            if act == 'generate':
                return self._send(200, compose_tools.generate(pid, body))
            if act == 'audition':
                return self._send(200, compose_tools.audition(pid, body), 'audio/wav')
            if act == 'pattern':
                return self._send(200, compose_tools.pattern(pid, body))
            if act == 'chords':
                return self._send(200, compose_tools.chords(pid, body))
            if act == 'freeze':
                return self._send(200, compose_tools.freeze(pid, body))
            if act == 'insert':
                return self._send(200, compose_tools.insert_notes(pid, body))
            if act == 'notes-plan':
                res = compose_tools.notes_plan_action(pid, body)
                return self._send(200, res)
        return self._send(404, {'error': 'unknown route'})


def main(argv=None):
    ap = argparse.ArgumentParser(description='HTTP API of the browser mixer. Projects may live anywhere.')
    ap.add_argument('--host', default='127.0.0.1', help='bind address (default loopback only)')
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--projects', action='append', default=None, metavar='DIR',
                    help="a folder of project folders to list (repeatable; default: this skill's projects/ and the "
                         'current directory; $MIXER_UI_PROJECTS adds more)')
    ap.add_argument('--open', action='append', default=[], metavar='PROJECT_DIR',
                    help='a project folder to open, wherever it is (repeatable); it is remembered as recent')
    ap.add_argument('--web', default=common.WEB_DIR, help='folder of the page to serve (default mixer-ui/web)')
    ap.add_argument('--api-only', action='store_true', help='serve the API only; host the page elsewhere')
    ap.add_argument('--no-state', action='store_true', help='do not read or write the recent-projects state file')
    a = ap.parse_args(argv)
    if a.no_state:
        projects.STATE_PATH = os.devnull
    WEB['dir'] = None if a.api_only else os.path.abspath(a.web)
    roots = list(a.projects or [os.path.join(common.ROOT, 'projects'), os.getcwd()])
    roots += [p for p in (os.environ.get('MIXER_UI_PROJECTS') or '').split(os.pathsep) if p]
    projects.SCAN_ROOTS[:] = [os.path.abspath(os.path.expanduser(r)) for r in roots]
    for d in a.open:
        try:
            projects.open_path(d)
        except (KeyError, ValueError) as exc:
            print(f'[mixer-api] --open {d}: {exc}')
    if a.host not in ('0.0.0.0', '::', ''):              # a specific --host address names itself; a wildcard bind
        HOSTS.add(a.host.lower())                        # names nothing, and the API has no authentication for it
    else:
        print('[mixer-api] warning: bound to every interface; the API has no authentication, so only loopback Host '
              'names are answered', file=sys.stderr)
    srv = QuietServer((a.host, a.port), Handler)
    def _prewarm():
        with common.ENGINE_LOCK:
            for mod in ('numpy', 'scipy.signal', 'soundfile', 'presets', 'soundbank', 'daw_session'):
                try:
                    __import__(mod)
                except Exception:
                    pass
    import threading
    threading.Thread(target=_prewarm, daemon=True).start()
    import livefx
    threading.Thread(target=livefx.warm, daemon=True).start()          # the print workers start now, not at the first print
    print(f'[mixer-api] http://{a.host}:{a.port}/api/projects'
          + ('' if not WEB['dir'] else f'   page: http://{a.host}:{a.port}/'))
    print(f'[mixer-api] scanning: {", ".join(projects.SCAN_ROOTS)}; recent/opened kept in {projects.STATE_PATH}')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    sys.exit(main())
