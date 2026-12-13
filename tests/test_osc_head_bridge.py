"""osc_head_bridge: OSC packets (messages and bundles) become the page's monitor.rotate command, with the scene
turning against the head, recentring, flips, and poses merged so a fast tracker never queues work."""
import math
import os
import socket
import struct
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))

import osc_head_bridge as ob  # noqa: E402  (after the path insert)


def _s(text):
    b = text.encode() + b'\0'
    return b + b'\0' * (-len(b) % 4)


def msg(addr, *vals):
    tags = ',' + ''.join('i' if isinstance(v, int) else 'f' for v in vals)
    return _s(addr) + _s(tags) + b''.join(struct.pack('>i' if isinstance(v, int) else '>f', v) for v in vals)


def bundle(*msgs):
    return b'#bundle\0' + b'\0' * 8 + b''.join(struct.pack('>i', len(m)) + m for m in msgs)


class Bridge(unittest.TestCase):
    def test_messages_and_bundles(self):
        self.assertEqual(ob.parse(msg('/ypr', 30.0, -10.0, 5)), [('/ypr', [30.0, -10.0, 5])])
        got = ob.parse(bundle(msg('/yaw', 12.5), msg('/recentre')))
        self.assertEqual(got, [('/yaw', [12.5]), ('/recentre', [])])

    def test_quaternion(self):
        h = math.radians(40.0) / 2                         # 40 degrees about z
        y, p, r = ob.quaternion_to_ypr(math.cos(h), 0.0, 0.0, math.sin(h))
        self.assertAlmostEqual(y, 40.0, places=4)
        self.assertAlmostEqual(p, 0.0, places=4)
        self.assertAlmostEqual(r, 0.0, places=4)

    def test_the_scene_turns_against_the_head(self):
        pose = ob.Pose()
        self.assertTrue(pose.take('/ypr', [30.0, 10.0, -5.0]))
        self.assertEqual(pose.scene(), dict(yaw=-30.0, pitch=-10.0, roll=5.0))
        self.assertFalse(pose.dirty)
        pose.take('/recentre', [])
        self.assertEqual(pose.scene(), dict(yaw=0.0, pitch=0.0, roll=0.0))
        pose.take('/yaw', [230.0])                         # 200 degrees past the recentred front (30): -160, wrapped
        self.assertEqual(pose.scene()['yaw'], 160.0)
        flipped = ob.Pose(scene=True, flips=['pitch'])
        flipped.take('/ypr', [30.0, 10.0, 0.0])
        self.assertEqual(flipped.scene(), dict(yaw=30.0, pitch=-10.0, roll=0.0))
        self.assertFalse(pose.take('/unknown', [1.0]))

    def test_udp_to_command_merges_fast_poses(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        sent, stop = [], threading.Event()
        t = threading.Thread(target=ob.run, args=(port, 'http://x', 0.05, ob.Pose()),
                             kwargs=dict(send=lambda api, a: sent.append(a) or {'ok': True}, stop=stop), daemon=True)
        t.start()
        time.sleep(0.1)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as c:
            for yaw in range(50):                       # 50 packets, much faster than the send interval
                c.sendto(msg('/ypr', float(yaw), 0.0, 0.0), ('127.0.0.1', port))
        time.sleep(0.4)
        stop.set(); t.join(2)
        self.assertTrue(sent)
        self.assertLess(len(sent), 20)
        self.assertEqual(sent[-1]['yaw'], -49.0)


if __name__ == '__main__':
    unittest.main()
