// Render one C-minor voice per tracked participant and a separate shared strike bus.
// The mixer feeds the room and optional headphones. DiskOut captures all three
// stereo stems together and timestamps OSC ticks against the recorder's sample clock.
// Before evaluating: ~danceTagIDs = [0, 1]; ~danceSplit = true; // six outputs
// Optional: ~danceCapturePath = "/absolute/session/stems.wav"; nil disables capture.
// Finalize with ~danceStopCapture.value; wait for the "Finalized" message.
(
var split = ~danceSplit ? false;
var tagIDs = (~danceTagIDs ? [0, 1]).copy;
var capturePath = ~danceCapturePath;
var gui = ~danceGUI ? true;
var server = Server.default;
var setup;
var contact = if(~danceContact == true, {
    (thisProcess.nowExecutingPath.dirname +/+ "dance_contact.scd").load
});

// Validate settings before replacing the current graph or allocating audio resources.
if(~dancePreparing == true, { Error("Patch setup is already in progress").throw });
if((tagIDs.size != 2) or: { tagIDs.asSet.size != 2 }
    or: { tagIDs.every(_.isInteger).not }, { Error("Set two distinct integer ~danceTagIDs").throw });
if(capturePath.notNil, {
    capturePath = capturePath.standardizePath.absolutePath;
    if(File.exists(capturePath) or: { File.exists(capturePath ++ ".sync.csv") }, {
        Error("Capture already exists: " ++ capturePath).throw;
    });
    if(PathName(PathName(capturePath).pathOnly).isFolder.not, {
        Error("Create the capture directory first: " ++ capturePath).throw;
    });
});
~danceStop.value;
~dancePreparing = true;
if(server.serverRunning.not, {
    server.options.numInputBusChannels = 0;
    server.options.numOutputBusChannels = if(split, 6, 2);
});

// Install the definitions, source graph, OSC responders, writer and panel after boot.
setup = {
    var contactFrame, routes, voices, buses, sourceGroup, mixer, window, watchdog;
    var labels, tagText, pairText, lastSeen, names;
    var strike, addSlider, liveBus, live, valid, stop, stopCapture;
    var buffer, recorder, markers, markerReply, captureReady = false, syncDef, opened;

    // Keep stereo preview usable when a running server has fewer than six ports.
    routes = split and: { server.options.numOutputBusChannels >= 6 };
    if(split and: { routes.not }, {
        "Restart the SuperCollider server to enable six outputs. Using stereo.".warn;
    });

    // Crossfade the four zone instruments. X chooses an audible scale degree and
    // pans the sound; Y changes spectral colour; speed animates the tremolo.
    SynthDef(\danceZoneVoice, {
        |out = 0, root = 130.81, active = 0, reed = 0, pad = 0,
        pulse = 0, glass = 0, brightness = 0.5, space = 0.3, pan = 0,
        x = 0.5, y = 0.5, speed = 0, t_seen = 0, t_motion = 0, liveOut = 0|
        var moving = Sweep.kr(t_motion, 1) < 1;
        var bright = Lag.kr((brightness + ((y - 0.5) * moving * 0.6)).clip(0, 1), 0.25);
        var pace = Lag.kr(speed.clip(0, 2.5) * moving / 2.5, 0.3);
        var fresh = active.clip(0, 1) * (Sweep.kr(t_seen, 1) < 1);
        var fade = LagUD.kr(fresh, 0.25, 0.18);
        var degree = (x.clip(0, 0.999) * 8).floor;
        var semitone = Select.kr(degree, [0, 2, 4, 5, 7, 9, 11, 12]);
        var frequency = root * (2 ** (Lag.kr(semitone, 0.12) / 12));
        var reedSound, padSound, pulseSound, glassSound, dry, wet;
        reedSound = RLPF.ar(
            Mix(VarSaw.ar(frequency * [1, 1.5, 2], 0, 0.37, [0.45, 0.22, 0.12])),
            bright.linexp(0, 1, 420, 2700), 0.65
        );
        padSound = Mix(SinOsc.ar(frequency * [1, 1.189207, 1.5, 2.244924], 0,
            [0.42, 0.21, 0.18, 0.11])) * SinOsc.kr(0.21).range(0.68, 0.93);
        pulseSound = LPF.ar(
            Mix(Pulse.ar(frequency * [0.5, 1, 1.5], 0.26, [0.42, 0.28, 0.13])),
            bright.linexp(0, 1, 360, 1850)
        ) * SinOsc.kr(1.4 + (pace * 3)).range(0.22, 0.93);
        glassSound = Mix(SinOsc.ar(frequency * [1.5, 2, 2.378414, 3], 0, [0.24, 0.31, 0.19, 0.12]))
            * (Mix(SinOsc.kr([0.24, 0.33], 0, [0.18, 0.12])) + 0.62);
        dry = Mix([reedSound, padSound, pulseSound, glassSound]
            * Lag.kr([reed, pad, pulse, glass].clip(0, 1), 0.2)) * 0.24;
        dry = dry * (1 - (pace * SinOsc.kr(2 + (pace * 3)).range(0, 0.32)));
        wet = Pan2.ar(dry, Lag.kr(pan + ((x - 0.5) * moving * 1.4), 0.22));
        wet = FreeVerb2.ar(wet[0], wet[1], Lag.kr(space.clip(0, 0.8), 0.25), 0.65, 0.55);
        Out.kr(liveOut, fresh);
        Out.ar(out, LeakDC.ar(wet) * fade);
    }).add;

    // Both struck instruments decay naturally and release early on tracking loss.
    SynthDef(\danceBell, { |out = 0, liveBus = 0, manual = 0|
        var gate = In.kr(liveBus, 2).product.max(manual);
        var release = EnvGen.kr(Env.asr(0.001, 1, 0.12), gate, doneAction: 2);
        var amp = EnvGen.kr(Env.perc(0.008, 2.5, 0.24, -4), doneAction: 2);
        var modes = SinOsc.ar(523.25 * [1, 2, 3.01, 4.23], 0, [0.63, 0.22, 0.15, 0.09]);
        var sig = Mix(modes * XLine.kr(1, [0.65, 0.15, 0.06, 0.025], 1.3));
        Out.ar(out, Pan2.ar(sig * amp * release));
    }).add;

    // Lower inharmonic partials and a longer decay distinguish close approaches.
    SynthDef(\danceGong, { |out = 0, liveBus = 0, manual = 0|
        var gate = In.kr(liveBus, 2).product.max(manual);
        var release = EnvGen.kr(Env.asr(0.001, 1, 0.12), gate, doneAction: 2);
        var amp = EnvGen.kr(Env.perc(0.038, 4.7, 0.36, -4), doneAction: 2);
        var modes = SinOsc.ar(65.406 * [1, 1.499, 2, 2.76, 4.03, 6.19], 0,
            [0.36, 0.43, 0.22, 0.15, 0.12, 0.05]);
        var sig = Mix(modes * XLine.kr(1, [0.84, 0.57, 0.36, 0.16, 0.09, 0.03], 2.2));
        Out.ar(out, Pan2.ar(sig * amp * release));
    }).add;

    // Limit each monitor mix independently. The recorder taps the pre-fader buses.
    SynthDef(\danceMixer, {
        |bus0 = 0, bus1 = 0, pairBus = 0, master = 0.65, room = 0.75,
        level0 = 0.72, level1 = 0.72, proximity = 0.55|
        var a = In.ar(bus0, 2) * Lag.kr(level0, 0.2);
        var b = In.ar(bus1, 2) * Lag.kr(level1, 0.2);
        var pair = In.ar(pairBus, 2) * Lag.kr(proximity, 0.2);
        var gain = Lag.kr(master, 0.2);
        Out.ar(0, Limiter.ar(((a + b) * 0.67 + pair) * Lag.kr(room, 0.2) * gain, 0.8));
        if(routes, {
            Out.ar(2, Limiter.ar((a + pair) * gain, 0.8));
            Out.ar(4, Limiter.ar((b + pair) * gain, 0.8));
        });
    }).add;

    // Count blocks from the first DiskOut block. Split counters and tick IDs
    // into 16-bit words to retain integer precision across SC's float controls.
    SynthDef(\danceRecorder, { |buf, bus0, bus1, pairBus, t_tick, seqHi, seqLo|
        var block = Phasor.kr(0, 1, 0, 65536);
        var epoch = PulseCount.kr(HPZ1.kr(block) < 0);
        var start = Impulse.kr(0);
        DiskOut.ar(buf, In.ar(bus0, 2) ++ In.ar(bus1, 2) ++ In.ar(pairBus, 2));
        SendReply.kr(start + t_tick, '/dance/frame',
            [start, seqHi, seqLo, epoch, block, BlockSize.ir, SampleRate.ir]);
    }).add;

    // Sources execute before the mixer and recorder. Each voice owns one live flag.
    contact !? { contact[\defs].do(_.add) };
    server.sync;
    buses = Array.fill(3, { Bus.audio(server, 2) });
    liveBus = Bus.control(server, 2);
    sourceGroup = Group.new(server);
    voices = [
        Synth.tail(sourceGroup, \danceZoneVoice, [\out, buses[0].index, \liveOut, liveBus.index, \pan, -0.15]),
        Synth.tail(sourceGroup, \danceZoneVoice, [\out, buses[1].index, \liveOut, liveBus.index + 1,
            \root, 261.63, \pan, 0.15])
    ];
    contact !? { contactFrame = contact[\attach].(sourceGroup, buses[2]) };
    mixer = Synth.after(sourceGroup, \danceMixer, [
        \bus0, buses[0].index, \bus1, buses[1].index, \pairBus, buses[2].index
    ]);
    names = ["Reed", "Pad", "Pulse", "Glass"];
    tagText = tagIDs.collect { |id| "Tag %   waiting".format(id) };
    pairText = "Pair   waiting";
    lastSeen = [0.0, 0.0];
    live = [false, false];
    // Reject nonnumeric or nonfinite OSC controls before updating the heartbeat.
    valid = { |v| v.isNumber and: { v.abs < inf } };
    // Manual panel checks also work before the first range estimate arrives.
    strike = { |kind, manual = 0|
        Synth.tail(sourceGroup, if(kind == 2, \danceGong, \danceBell),
            [\out, buses[2].index, \liveBus, liveBus.index, \manual, manual]);
    };

    // Legacy tag messages remain authoritative for weights and liveness.
    OSCdef(\danceTag, { |msg, time, addr|
        var tag, weights, zone;
        if((addr.ip == "127.0.0.1") and: { msg.size == 9 }, {
            tag = tagIDs.indexOf(msg[1]);
            if(tag.notNil and: { msg[1].isInteger } and: { msg.copyRange(2, 8).every(valid) }, {
                lastSeen[tag] = Main.elapsedTime;
                live[tag] = msg[8] > 0;
                if(live[tag].not, { contactFrame !? { contactFrame.value(-1) } });
                weights = msg.copyRange(4, 7);
                voices[tag].set(\reed, weights[0], \pad, weights[1],
                    \pulse, weights[2], \glass, weights[3], \active, msg[8], \t_seen, 1);
                zone = names[weights.maxIndex];
                tagText[tag] = if(msg[8] > 0, {
                    "Tag %   % m, % m   %".format(msg[1], msg[2].round(0.01), msg[3].round(0.01), zone)
                }, { "Tag %   waiting for ranges".format(msg[1]) });
            });
        });
    }, '/uwb/tag');

    // Motion changes expression only. It cannot wake a stale participant.
    OSCdef(\danceMotion, { |msg, time, addr|
        var slot = tagIDs.indexOf(msg[1]);
        if((addr.ip == "127.0.0.1") and: { msg.size == 5 } and: { slot.notNil }
            and: { msg[1].isInteger } and: { msg.copyRange(2, 4).every(valid) }, {
            voices[slot].set(\x, msg[2].clip(0, 1), \y, msg[3].clip(0, 1),
                \speed, msg[4].clip(0, 2.5), \t_motion, 1);
        });
    }, '/uwb/motion');

    // Show the controller's pair tier and distance without retriggering strikes.
    OSCdef(\dancePair, { |msg, time, addr|
        if((addr.ip == "127.0.0.1") and: { msg.size == 3 }
            and: { [0, 1, 2].includes(msg[1]) } and: { valid.value(msg[2]) }, {
            contactFrame !? {
                var ready = live.every(_ == true) and: {
                    lastSeen.every { |t| (Main.elapsedTime - t) < 0.20 }
                };
                contactFrame.value(if(ready, msg[2], -1));
            };
            pairText = if(msg[2] >= 0, {
                "Pair   % m   %".format(msg[2].round(0.01), ["Far", "Bell", "Gong"][msg[1]])
            }, { "Pair   waiting for both tags" });
        }, {
            if(addr.ip == "127.0.0.1", { contactFrame !? { contactFrame.value(-1) } });
        });
    }, '/uwb/pair');

    // Admit automatic strikes only while both participants have recent live fixes.
    OSCdef(\danceStrike, { |msg, time, addr|
        if((addr.ip == "127.0.0.1") and: { msg.size == 2 } and: { [1, 2].includes(msg[1]) }
            and: { live.every(_ == true) } and: { lastSeen.every { |t| (Main.elapsedTime - t) < 1 } }, {
            if(contact.isNil, { strike.value(msg[1]) });
        });
    }, '/uwb/strike');

    // Stop taking ticks, retire DiskOut, then close the WAV before recycling its
    // buffer. Keep the reply handler alive until previously submitted markers drain.
    stopCapture = {
        var old = recorder;
        if(old.notNil, {
            recorder = nil;
            captureReady = false;
            syncDef.free;
            // Free the writer immediately, before any re-evaluation can reuse its buses.
            old.free;
            Routine({
                server.sync;
                buffer.close;
                server.sync;
                buffer.free;
                markerReply.free;
                markers.close;
                ("Finalized " ++ capturePath).postln;
            }).play(SystemClock);
        });
    };

    // Open a fresh six-channel PCM WAV. Create the writer only on successful
    // /b_write completion. Frame zero and subsequent ticks come from that node.
    if(capturePath.notNil, {
        markers = File(capturePath ++ ".sync.csv", "wx");
        if(markers.isOpen, {
            markers.write("event,sequence,frame,sample_rate,block_size\n");
            buffer = Buffer.alloc(server, 65536, 6);
            server.sync;
            recorder = Synth.basicNew(\danceRecorder, server);
            markerReply = OSCFunc({ |msg|
                var start = msg[3] > 0;
                var seq = (msg[4].asInteger << 16) + msg[5].asInteger;
                var frame = ((msg[6].asInteger * 65536) + msg[7].asInteger) * msg[8].asInteger;
                markers.write("%,%,%,%,%\n".format(if(start, "start", "tick"),
                    if(start, "", seq), frame, msg[9].asInteger, msg[8].asInteger));
                markers.flush;
                if(start, { captureReady = true; ("Recording " ++ capturePath).postln });
            }, '/dance/frame', server.addr, argTemplate: [recorder.nodeID]);
            // A sequence identifies the end of one controller tick's OSC sends.
            syncDef = OSCFunc({ |msg, time, addr|
                var seq;
                if(captureReady and: { addr.ip == "127.0.0.1" } and: { msg.size == 2 }
                    and: { msg[1].isInteger }, {
                    seq = msg[1];
                    recorder.set(\seqHi, seq >> 16, \seqLo, seq.bitAnd(65535), \t_tick, 1);
                });
            }, '/uwb/sync');
            buffer.write(capturePath, "wav", "int24", 0, 0, true,
                recorder.newMsg(mixer, [\buf, buffer.bufnum, \bus0, buses[0].index,
                    \bus1, buses[1].index, \pairBus, buses[2].index], \addAfter));
            server.sync;
            // A failed /b_write never runs its completion message. Check the
            // actual header before enabling finalize, and release failed resources.
            opened = SoundFile.openRead(capturePath);
            if(opened.isNil, {
                ("Could not start WAV capture at " ++ capturePath).warn;
                markerReply.free;
                syncDef.free;
                markers.close;
                buffer.free;
                recorder = nil;
            }, { opened.close });
        }, { ("Cannot open sync CSV for " ++ capturePath).warn });
    });

    // Panel close and headless shutdown release only this instance's resources.
    stop = {
        stopCapture.value;
        watchdog !? { watchdog.stop };
        [\danceTag, \danceMotion, \dancePair, \danceStrike].do { |key| OSCdef(key).free };
        sourceGroup.free;
        mixer.free;
        buses.do(_.free);
        liveBus.free;
        ~danceWindow = nil;
        ~danceStop = nil;
        ~danceStopCapture = nil;
        if(window.notNil and: { window.isClosed.not }, { window.onClose_({}); window.close });
    };
    ~danceStop = stop;
    ~danceStopCapture = stopCapture;

    // The GUI is optional for headless installations. Levels affect monitoring.
    if(gui, {
        window = Window("UWB Dance", Rect(160, 130, 530, 432));
        ~danceWindow = window;
        window.view.decorator = FlowLayout(window.view.bounds, Point(13, 12), Point(6, 4));
        StaticText(window, 498@24).string_(
            if(routes, "Room 1-2   |   Tag % 3-4   |   Tag % 5-6".format(*tagIDs), "Stereo room mix")
        );
        labels = Array.fill(3, { StaticText(window, 498@20) });
        // Share geometry and a linear gain scale across the performance controls.
        addSlider = { |title, max, initial, action|
            EZSlider(window, 498@31, title, ControlSpec(0, max, \lin, 0.001), action, initial,
                labelWidth: 105);
        };
        addSlider.value("Master", 1, 0.65, { |ui| mixer.set(\master, ui.value); });
        addSlider.value("Room mix", 1, 0.75, { |ui| mixer.set(\room, ui.value); });
        addSlider.value("Tag % level".format(tagIDs[0]), 1, 0.72, { |ui| mixer.set(\level0, ui.value); });
        addSlider.value("Tag % level".format(tagIDs[1]), 1, 0.72, { |ui| mixer.set(\level1, ui.value); });
        addSlider.value("Bell / gong", 1, 0.55, { |ui| mixer.set(\proximity, ui.value); });
        addSlider.value("Brightness", 1, 0.5, { |ui| voices.do { |voice| voice.set(\brightness, ui.value); }; });
        addSlider.value("Space", 0.8, 0.3, { |ui| voices.do { |voice| voice.set(\space, ui.value); }; });
        if(contact.isNil, {
            Button(window, 102@28).states_([["Test bell"]]).action_({ strike.value(1, 1); });
            Button(window, 102@28).states_([["Test gong"]]).action_({ strike.value(2, 1); });
        });
        Button(window, 102@28).states_([["Stop sound"]]).action_({ window.close; });
        if(recorder.notNil, {
            Button(window, 144@28).states_([["Finalize WAV"]]).action_({ stopCapture.value });
        });

        // Refresh visual status only. The synth enforces its own one-second timeout.
        watchdog = Routine({
            loop {
                2.do { |tag|
                    if((Main.elapsedTime - lastSeen[tag]) > 1, {
                        tagText[tag] = "Tag %   no OSC".format(tagIDs[tag]);
                    });
                    labels[tag].string_(tagText[tag]);
                };
                if(lastSeen.every { |stamp| (Main.elapsedTime - stamp) > 1 }, {
                    pairText = "Pair   no OSC";
                });
                labels[2].string_(pairText);
                0.2.wait;
            };
        }).play(AppClock);

        window.onClose_(stop);
        window.front;
    });
    ("UWB Dance listens on localhost UDP " ++ NetAddr.langPort).postln;
};
// Serialize patch evaluations even across asynchronous buffer and server setup.
server.waitForBoot({ protect { setup.value } { ~dancePreparing = false } },
    onFailure: { ~dancePreparing = false; "UWB Dance server boot failed".warn });
)
