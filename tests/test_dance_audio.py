"""Exercise the actual OSC patch and inspect digital stems using a private, portless JACK dummy.

The test allocates its own language/server ports, starts scsynth on that JACK graph,
and reads finalized 24-bit PCM plus frame markers. It requires Linux JACK2 and SC.
"""

import csv
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import wave


PATCH = Path(__file__).resolve().parents[1] / "dance.scd"
PROGRAM = r"""
// Boot only inside the Python fixture's portless dummy JACK graph.
(
var peer = NetAddr("127.0.0.1", NetAddr.langPort);
var tag, tick, peaks, probe, reply, server;
server = Server(\danceTest, NetAddr("127.0.0.1", "DANCE_TEST_PORT".getenv.asInteger));
server.options.blockSize = 64;
Server.default = server;
~danceGUI = false;
~danceSplit = true;
~danceTagIDs = [17, 93];
~danceCapturePath = "DANCE_TEST_WAV".getenv;
"DANCE_TEST_PATCH".getenv.load;

// Use the original tag format, also exercising a sender that omits motion.
tag = { |id, gate| peer.sendMsg('/uwb/tag', id, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0, gate) };
tick = { |seq| peer.sendMsg('/uwb/sync', seq) };
Routine({
    // The start marker is flushed only once DiskOut has actually begun.
    while { File.exists(~danceCapturePath ++ ".sync.csv").not or: {
        File.readAllString(~danceCapturePath ++ ".sync.csv").contains("start,").not
    } } { 0.05.wait };
    // Observe actual output buses after the production mixer; no JACK output
    // ports are connected. Snapshot smoothed levels to verify monitor isolation.
    SynthDef(\danceTestProbe, {
        SendReply.kr(Impulse.kr(20), '/dance/test/peaks', Amplitude.kr(In.ar(0, 6), 0.01, 0.05));
    }).add;
    server.sync;
    reply = OSCFunc({ |msg| peaks = msg.copyRange(3, 8) }, '/dance/test/peaks', server.addr);
    probe = Synth.tail(server.defaultGroup, \danceTestProbe);
    0.15.wait;
    // The unassigned ID and motion-only packets must leave all six stems quiet.
    tag.value(0, 1.0);
    peer.sendMsg('/uwb/motion', 93, 1.0, 1.0, 1.0);
    peer.sendMsg('/uwb/strike', 2);
    tick.value(0);
    0.25.wait;
    // A left then a right position should reverse stereo energy for slot one.
    tag.value(17, 1.0);
    peer.sendMsg('/uwb/motion', 17, 0.0, 0.0, 0.0);
    tick.value(1);
    0.45.wait;
    ("MONITOR_A " ++ peaks.asArray.join(",")).postln;
    tag.value(17, 1.0);
    peer.sendMsg('/uwb/motion', 17, 1.0, 1.0, 2.5);
    tick.value(2);
    0.45.wait;
    // Switch slots and inspect headphones after the first voice releases.
    tag.value(17, 0.0);
    tag.value(93, 1.0);
    tick.value(3);
    0.45.wait;
    ("MONITOR_B " ++ peaks.asArray.join(",")).postln;
    // With zero zone weights and two live gates the only new energy is the gong.
    2.do {
        [17, 93].do { |id| peer.sendMsg('/uwb/tag', id, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0) };
        0.45.wait;
    };
    peer.sendMsg('/uwb/pair', 2, 0.4);
    peer.sendMsg('/uwb/strike', 2);
    tick.value(4);
    0.25.wait;
    ("MONITOR_PAIR " ++ peaks.asArray.join(",")).postln;
    // Enable both voices, then let all heartbeats expire. Sync and motion continue.
    [17, 93].do { |id| tag.value(id, 1.0) };
    tick.value(5);
    1.45.wait;
    peer.sendMsg('/uwb/motion', 93, 0.0, 0.0, 2.5);
    peer.sendMsg('/uwb/strike', 1);
    tick.value(16777217);
    0.35.wait;
    // Hold pitch, X, zone and Y constant to isolate the speed-driven tremolo.
    [0.0, 2.5].do { |speed, index|
        8.do { |beat|
            tag.value(17, 1.0);
            peer.sendMsg('/uwb/motion', 17, 0.5, 0.5, speed);
            if(beat == 3, { tick.value(10 + index) });
            0.15.wait;
        };
    };
    // Repeated finalize is idempotent and leaves the running patch available.
    ~danceStopCapture.value;
    ~danceStopCapture.value;
    0.4.wait;
    probe.free;
    server.sync;
    // Re-evaluate the ordinary stereo GUI with default tag IDs and no capture.
    // The test probe remains digital even while the offscreen window is open.
    ~danceGUI = true;
    ~danceSplit = false;
    ~danceTagIDs = nil;
    ~danceCapturePath = nil;
    "DANCE_TEST_PATCH".getenv.load;
    while { ~danceWindow.isNil } { 0.05.wait };
    probe = Synth.tail(server.defaultGroup, \danceTestProbe);
    tag.value(0, 1.0);
    0.45.wait;
    ("MONITOR_PREVIEW " ++ peaks.asArray.join(",")).postln;
    // Exercise the first panel slider (master) through the same action as a user.
    ~danceWindow.view.allChildren.detect { |v| v.isKindOf(Slider) }.valueAction_(0);
    tag.value(0, 1.0);
    0.65.wait;
    ("MONITOR_MUTED " ++ peaks.asArray.join(",")).postln;
    ~danceWindow.close;
    0.1.wait;
    if(~danceStop.notNil, { Error("Window close did not retire the patch").throw });
    probe.free;
    reply.free;
    server.sync;
    server.quit;
    0.5.wait;
    0.exit;
}).play(AppClock);
)
"""


def udp_port():
    """Reserve a temporary port while selecting test endpoints."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    return sock


def rms_channels(wav, first_frame, seconds):
    """Measure per-channel RMS in a marked window of signed 24-bit PCM."""
    wav.setpos(first_frame)
    count = round(seconds * wav.getframerate())
    raw = wav.readframes(count)
    if len(raw) != count * 18:
        raise AssertionError("Marker window extends beyond the finalized WAV")
    return [
        math.sqrt(sum(int.from_bytes(raw[i:i + 3], "little", signed=True) ** 2
                      for i in range(channel * 3, len(raw), 18)) / count) / 2**23
        for channel in range(6)
    ]


@unittest.skipUnless(sys.platform.startswith("linux") and
                     all(shutil.which(x) for x in ("jackd", "jack_lsp", "sclang", "scsynth", "ldd")),
                     "requires JACK2 dummy driver and SuperCollider")
class DanceAudioTest(unittest.TestCase):
    """Verify the production patch over localhost without physical audio devices."""

    def test_isolated_stems_motion_stale_and_sync(self):
        """Check startup silence, pan, slot routing, strikes, timeout, and frame alignment."""
        # A non-JACK scsynth could ignore our portless graph and open a system device.
        libs = subprocess.check_output(["ldd", shutil.which("scsynth")], text=True)
        if "libjack.so" not in libs or "libportaudio" in libs or "librtaudio" in libs:
            self.skipTest("requires Linux scsynth built for JACK")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            wav_path = root / "stems.wav"
            program = root / "audio-test.scd"
            program.write_text(PROGRAM)
            name = "dance_" + uuid.uuid4().hex[:12]
            env = dict(os.environ, JACK_DEFAULT_SERVER=name, JACK_NO_START_SERVER="1",
                       SC_JACK_DEFAULT_INPUTS="", SC_JACK_DEFAULT_OUTPUTS="",
                       QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=directory,
                       XDG_CONFIG_HOME=directory, XDG_DATA_HOME=directory, XDG_CACHE_HOME=directory,
                       DANCE_TEST_WAV=str(wav_path), DANCE_TEST_PATCH=str(PATCH))
            # Pick distinct loopback ports before starting the private language and server.
            with udp_port() as lang, udp_port() as server:
                lang_port = str(lang.getsockname()[1])
                env["DANCE_TEST_PORT"] = str(server.getsockname()[1])
            # Require our named JACK server to be running with zero device ports.
            with (root / "jack.log").open("w+") as log:
                jack = subprocess.Popen(
                    ["jackd", "--no-realtime", "--name", name, "-d", "dummy",
                     "-C", "0", "-P", "0", "-r", "48000", "-p", "256"],
                    env=env, stdout=log, stderr=subprocess.STDOUT)
                try:
                    for _ in range(50):
                        ports = subprocess.run(["jack_lsp"], capture_output=True, env=env)
                        if ports.returncode == 0 or jack.poll() is not None:
                            break
                        time.sleep(0.1)
                    log.flush()
                    self.assertIsNone(jack.poll(), (root / "jack.log").read_text())
                    self.assertEqual(ports.returncode, 0, ports.stderr)
                    self.assertEqual(ports.stdout.strip(), b"")
                    # Preserve diagnostics if sclang fails or the patch never becomes ready.
                    with (root / "sc.log").open("w+") as sc_log:
                        try:
                            result = subprocess.run(["sclang", "-D", "-u", lang_port, str(program)],
                                                    env=env, stdout=sc_log, stderr=subprocess.STDOUT,
                                                    timeout=30)
                        except subprocess.TimeoutExpired:
                            self.fail((root / "sc.log").read_text())
                    output = (root / "sc.log").read_text()
                    self.assertEqual(result.returncode, 0, output)
                    self.assertNotIn("ERROR:", output, output)
                    self.assertNotIn("FAILURE IN SERVER", output, output)
                    self.assertEqual(output.count("Finalized " + str(wav_path)), 1, output)
                    self.assertEqual(output.count("Recording " + str(wav_path)), 1, output)
                finally:
                    jack.terminate()
                    jack.wait(timeout=8)

            # Check the three actual monitor pairs independently of the pre-fader WAV.
            monitor = {line.split()[0]: list(map(float, line.split()[1].split(",")))
                       for line in output.splitlines() if line.startswith("MONITOR_")}
            for name, present, silent in [("MONITOR_A", [0, 2], [4]),
                                          ("MONITOR_B", [0, 4], [2]),
                                          ("MONITOR_PAIR", [0, 2, 4], []),
                                          ("MONITOR_PREVIEW", [0], [2, 4]),
                                          ("MONITOR_MUTED", [], [0, 2, 4])]:
                for left in present:
                    self.assertGreater(max(monitor[name][left:left + 2]), 0.0005, (name, monitor))
                for left in silent:
                    self.assertLess(max(monitor[name][left:left + 2]), 0.00001, (name, monitor))

            # Validate header finalization and find PCM windows from server frames alone.
            with Path(str(wav_path) + ".sync.csv").open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual((rows[0]["event"], rows[0]["frame"]), ("start", "0"))
            self.assertEqual([int(row["sequence"]) for row in rows[1:]],
                             [0, 1, 2, 3, 4, 5, 16777217, 10, 11])
            frames = [int(row["frame"]) for row in rows[1:]]
            self.assertTrue(all(b > a for a, b in zip(frames, frames[1:])))
            with wave.open(str(wav_path), "rb") as wav:
                rate = wav.getframerate()
                self.assertEqual((wav.getnchannels(), wav.getsampwidth(), rate), (6, 3, 48000))
                for row in rows:
                    self.assertEqual(int(row["sample_rate"]), rate)
                    self.assertEqual(int(row["block_size"]), 64)
                    self.assertEqual(int(row["frame"]) % int(row["block_size"]), 0)
                levels = [rms_channels(wav, frame + round(0.13 * rate), 0.08) for frame in frames]
                self.assertEqual(max(levels[0]), 0)
                self.assertGreater(levels[1][0], 1.4 * levels[1][1])
                self.assertGreater(levels[2][1], 1.4 * levels[2][0])
                self.assertEqual(max(levels[1][2:] + levels[2][2:]), 0)
                self.assertGreater(min(levels[3][2:4]), 0.001)
                self.assertEqual(max(levels[3][4:]), 0)
                self.assertGreater(min(levels[4][4:]), 0.001)
                self.assertLess(max(levels[4][:4]), 0.0005)
                self.assertGreater(min(levels[5][:4]), 0.001)
                self.assertLess(max(levels[6]), 0.00001)
                # The shared bus was silent until the struck event. Measure its actual
                # onset against the same tick's marker, allowing local OSC scheduling.
                radius = round(0.025 * rate)
                wav.setpos(frames[4] - radius)
                raw = wav.readframes(2 * radius)
                onset = next((i for i in range(2 * radius)
                              if raw[i * 18 + 12:i * 18 + 15] != b"\0\0\0"), None)
                self.assertIsNotNone(onset, "Gong attack outside ±25 ms of tick 4")
                self.assertGreater(onset, 0, "Gong started before the alignment window")
                # Compare the envelope across two steady 0.6 s windows. Only speed
                # changes; fixed-length windows contain nearly four periods of C3.
                depths = []
                for frame in frames[-2:]:
                    envelope = [rms_channels(wav, frame + round(i * 0.03 * rate), 0.03)[0]
                                for i in range(20)]
                    depths.append(max(envelope) / min(envelope))
                self.assertGreater(depths[1], 1.12 * depths[0], depths)
