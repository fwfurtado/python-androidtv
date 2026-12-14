"""Regression tests for isolating playback state by foreground package."""

import os
import shutil
import subprocess
import unittest

from androidtv import constants

SH = shutil.which("sh")
APP = "com.amazon.firetv.youtube"
OTHER = "com.amazon.alexamediaplayer.runtime.ftv"


def session(app, state=None):
    """Return a synthetic media-session block."""
    result = f"      package={app}\n      active=true\n"
    if state is not None:
        result += f"      state=PlaybackState {{state={state}, position=102699, speed=1.0}}\n"
    return result


def dump(*sessions):
    """Return a synthetic sessions stack."""
    return "  Sessions Stack - have sessions:\n" + "".join(sessions) + "  Session2Tokens:\n"


@unittest.skipUnless(SH, "This test needs a POSIX shell (sh)")
class TestMediaSessionIsolation(unittest.TestCase):
    """Exercise the actual ADB shell command against replayed dumpsys output."""

    def test_session_isolation(self):
        cases = [
            ("playing", dump(session(APP, 3)), APP, 0, "", 3),
            ("paused", dump(session(APP, 2)), APP, 0, "", 2),
            ("no session", dump(), APP, 0, "", None),
            ("other only", dump(session(OTHER, 3)), APP, 0, "", None),
            ("cross session", dump(session(APP), session(OTHER, 3)), APP, 0, "", None),
            ("paused then other playing", dump(session(APP, 2), session(OTHER, 3)), APP, 0, "", 2),
            ("same package multiple", dump(session(APP), session(APP, 2), session(APP, 3)), APP, 0, "", 2),
            ("prefix collision", dump(session(APP + ".beta", 3)), APP, 0, "", None),
            ("empty dump", "", APP, 0, "", None),
            ("truncated without state", "Sessions Stack\n" + session(APP), APP, 0, "", None),
            ("broken pipe", dump(session(APP, 3)), APP, 0, "Broken pipe\n", 3),
            ("no foreground", dump(session(OTHER, 3)), "", 0, "", None),
            ("failed dump", dump(session(APP, 3)), APP, 1, "", None),
            ("outside stack", dump(session(APP)) + session(APP, 3), APP, 0, "", None),
            ("regex collision", dump(session("comXamazonXfiretvXyoutube", 3)), APP, 0, "", None),
            ("long stack", dump(session(OTHER) * 40 + session(APP, 3)), APP, 0, "", 3),
        ]
        for name, media, app, rc, err, expected in cases:
            with self.subTest(name=name):
                env = dict(os.environ, CURRENT_APP=app, MEDIA=media, RC=str(rc), ERR=err)
                fake = 'dumpsys() { printf "%s" "$MEDIA"; printf "%s" "$ERR" >&2; return "$RC"; }; '
                result = subprocess.run(
                    [SH, "-c", fake + constants.CMD_MEDIA_SESSION_STATE],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=5,
                    check=False,
                )
                expected_output = (
                    "" if expected is None else f"state=PlaybackState {{state={expected}, position=102699, speed=1.0}}"
                )
                self.assertEqual(result.stdout.strip(), expected_output)
                self.assertEqual(result.stderr, "")
                self.assertEqual(result.returncode, 0)
