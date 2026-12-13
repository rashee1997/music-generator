# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""osc_head_bridge.py - a head tracker that speaks OSC turns the mixer page's headphone field.

It listens for OSC over UDP and sends the newest pose to the open mixer page as the `monitor.rotate` command,
through the API's UI bridge (POST /api/ui/command), at most once per `--interval`. Poses that arrive faster are
merged, so a 200 Hz tracker never queues work. Standard library only.

Messages understood (floats or ints; a bundle may hold several):

    /ypr  yaw pitch roll        degrees
    /yaw  deg   /pitch deg   /roll deg
    /quaternion w x y z         (also /quat): converted to yaw, pitch, roll (Z-Y-X)
    /recentre                   the current pose becomes the front

A tracker reports the head's own turn; the scene has to turn the other way for sources to stay put, so the bridge
sends the negative unless `--scene` says the tracker already sends the scene's turn. Trackers disagree on axis
signs: reverse one with `--flip yaw` (repeatable) or with the flips in the page's Head menu.

    python scripts/osc_head_bridge.py --port 9000
    python scripts/osc_head_bridge.py --port 9000 --api http://127.0.0.1:8765 --flip pitch
"""
import argparse
import json
import math
import socket
import struct
import threading
import time
import urllib.request

AXES = ('yaw', 'pitch', 'roll')


def _string(data, i):
    end = data.index(b'\0', i)
    return data[i:end].decode('utf-8', 'replace'), (end + 4) & ~3


def parse(data):
    """[(address, [args])] of one OSC packet: a message or a bundle (nested bundles too)."""
    if data.startswith(b'#bundle\0'):
        out, i = [], 16
        while i + 4 <= len(data):
            (size,) = struct.unpack('>i', data[i:i + 4])
            out += parse(data[i + 4:i + 4 + size])
            i += 4 + size
        return out
    addr, i = _string(data, 0)
    if i >= len(data) or data[i:i + 1] != b',':
        return [(addr, [])]
    tags, i = _string(data, i)
    args = []
    for t in tags[1:]:
        if t in 'fi':
            args.append(struct.unpack('>f' if t == 'f' else '>i', data[i:i + 4])[0]); i += 4
        elif t in 'dh':
            args.append(struct.unpack('>d' if t == 'd' else '>q', data[i:i + 8])[0]); i += 8
        elif t == 's':
            s, i = _string(data, i); args.append(s)
        elif t in 'TF':
            args.append(t == 'T')
        else:
            break                                   # a type this bridge does not need: stop reading the message
    return [(addr, args)]


def quaternion_to_ypr(w, x, y, z):
    """(yaw, pitch, roll) in degrees of a unit quaternion, Z-Y-X order."""
    n = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
    w, x, y, z = w / n, x / n, y / n, z / n
    yaw = math.atan2(2.0 * (w * z + x * y), 1.0 - 2.0 * (y * y + z * z))
    pitch = math.asin(max(-1.0, min(1.0, 2.0 * (w * y - z * x))))
    roll = math.atan2(2.0 * (w * x + y * z), 1.0 - 2.0 * (x * x + y * y))
    return math.degrees(yaw), math.degrees(pitch), math.degrees(roll)


def _wrap(d):
    return (d + 540.0) % 360.0 - 180.0


class Pose:
    """The newest head pose, what to send for it, and whether it changed since the last send."""

    def __init__(self, scene=False, flips=()):
        self.head = dict(yaw=0.0, pitch=0.0, roll=0.0)
        self.ref = dict(yaw=0.0, pitch=0.0, roll=0.0)
        self.sign = 1.0 if scene else -1.0
        self.flips = set(flips)
        self.dirty = False
        self.lock = threading.Lock()

    def take(self, addr, args):
        nums = [float(a) for a in args if isinstance(a, (int, float)) and not isinstance(a, bool)]
        a = addr.lower()
        with self.lock:
            if a == '/ypr' and len(nums) >= 3:
                self.head.update(yaw=nums[0], pitch=nums[1], roll=nums[2])
            elif a in ('/yaw', '/pitch', '/roll') and nums:
                self.head[a[1:]] = nums[0]
            elif a in ('/quaternion', '/quat') and len(nums) >= 4:
                self.head.update(zip(AXES, quaternion_to_ypr(*nums[:4])))
            elif a in ('/recentre', '/recenter'):
                self.ref = dict(self.head)
            else:
                return False
            self.dirty = True
            return True

    def scene(self):
        """The command's arguments: the scene's turn in degrees."""
        with self.lock:
            out = {}
            for k in AXES:
                v = self.sign * _wrap(self.head[k] - self.ref[k])
                out[k] = round(-v if k in self.flips else v, 2) + 0.0
            self.dirty = False
            return out


def post(api, args, timeout=3.0):
    body = json.dumps(dict(name='monitor.rotate', args=args, wait=2)).encode()
    req = urllib.request.Request(api.rstrip('/') + '/api/ui/command', body, {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def run(port, api, interval, pose, host='127.0.0.1', send=post, stop=None):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, port))
    sock.settimeout(0.2)
    stop = stop or threading.Event()

    def receive():
        while not stop.is_set():
            try:
                data, _ = sock.recvfrom(4096)
            except TimeoutError:
                continue
            except OSError:
                break
            try:
                for addr, args in parse(data):
                    pose.take(addr, args)
            except (ValueError, struct.error):
                continue                                # a broken packet: wait for the next

    threading.Thread(target=receive, daemon=True).start()
    warned = False
    try:
        while not stop.is_set():
            if pose.dirty:
                try:
                    r = send(api, pose.scene())
                    if not r.get('ok', True) and not warned:
                        print(f"the page answered: {r.get('error')}"); warned = True
                except OSError as exc:
                    if not warned:
                        print(f'cannot reach the mixer at {api} ({exc}); is the page open?'); warned = True
            time.sleep(interval)
    finally:
        sock.close()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--port', type=int, default=9000, help='UDP port the tracker sends to (default 9000)')
    ap.add_argument('--host', default='127.0.0.1', help='address to listen on (default loopback; 0.0.0.0 for another device)')
    ap.add_argument('--api', default='http://127.0.0.1:8765', help='the mixer API (default http://127.0.0.1:8765)')
    ap.add_argument('--interval', type=float, default=0.03, help='seconds between sends (default 0.03)')
    ap.add_argument('--scene', action='store_true', help='the tracker already sends the scene\'s turn (no sign change)')
    ap.add_argument('--flip', action='append', choices=AXES, default=[], help='reverse one axis (repeatable)')
    a = ap.parse_args(argv)
    print(f'listening for OSC on {a.host}:{a.port}, turning the page at {a.api} (Ctrl+C stops)')
    try:
        run(a.port, a.api, max(0.005, a.interval), Pose(a.scene, a.flip), a.host)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
