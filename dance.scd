// Evaluate the full block. Set ~danceSplit to true separately for six outputs.
(
var split = ~danceSplit ? false;
var server = Server.default;

if(~danceWindow.notNil, { ~danceWindow.close });
if(server.serverRunning.not, {
    server.options.numInputBusChannels = 0;
    server.options.numOutputBusChannels = if(split, 6, 2);
});

server.waitForBoot({
    var routes, voices, buses, sourceGroup, mixer, window, watchdog;
    var labels, tagText, pairText, lastSeen, names;
    var strike, addSlider;

    routes = split and: { server.options.numOutputBusChannels >= 6 };
    if(split and: { routes.not }, {
        "Restart the SuperCollider server to enable six outputs. Using stereo.".warn;
    });

    SynthDef(\danceZoneVoice, {
        |out = 0, root = 130.81, active = 0, reed = 0, pad = 0,
        pulse = 0, glass = 0, brightness = 0.5, space = 0.3, pan = 0|
        var bright = Lag.kr(brightness.clip(0, 1), 0.25);
        var fade = LagUD.kr(active.clip(0, 1), 0.35, 0.55);
        var reedSound, padSound, pulseSound, glassSound, dry, wet;
        reedSound = RLPF.ar(
            Mix(VarSaw.ar(root * [1, 1.5, 2], 0, 0.37, [0.45, 0.22, 0.12])),
            bright.linexp(0, 1, 420, 2700), 0.65
        );
        padSound = Mix(SinOsc.ar(root * [1, 1.189207, 1.5, 2.244924], 0,
            [0.42, 0.21, 0.18, 0.11])) * SinOsc.kr(0.21).range(0.68, 0.93);
        pulseSound = LPF.ar(
            Mix(Pulse.ar(root * [0.5, 1, 1.5], 0.26, [0.42, 0.28, 0.13])),
            bright.linexp(0, 1, 360, 1850)
        ) * SinOsc.kr(1.7 + (bright * 0.6)).range(0.22, 0.93);
        glassSound = Mix(SinOsc.ar(root * [1.5, 2, 2.378414, 3], 0, [0.24, 0.31, 0.19, 0.12]))
            * (Mix(SinOsc.kr([0.24, 0.33], 0, [0.18, 0.12])) + 0.62);
        dry = Mix([reedSound, padSound, pulseSound, glassSound]
            * Lag.kr([reed, pad, pulse, glass].clip(0, 1), 0.4)) * fade * 0.24;
        wet = Pan2.ar(dry, pan);
        wet = FreeVerb2.ar(wet[0], wet[1], Lag.kr(space.clip(0, 0.8), 0.25), 0.65, 0.55);
        Out.ar(out, LeakDC.ar(wet));
    }).add;

    SynthDef(\danceBell, { |out = 0|
        var amp = EnvGen.kr(Env.perc(0.008, 2.5, 0.24, -4), doneAction: 2);
        var modes = SinOsc.ar(523.25 * [1, 2, 3.01, 4.23], 0, [0.63, 0.22, 0.15, 0.09]);
        var sig = Mix(modes * XLine.kr(1, [0.65, 0.15, 0.06, 0.025], 1.3));
        Out.ar(out, Pan2.ar(sig * amp));
    }).add;

    SynthDef(\danceGong, { |out = 0|
        var amp = EnvGen.kr(Env.perc(0.038, 4.7, 0.36, -4), doneAction: 2);
        var modes = SinOsc.ar(65.406 * [1, 1.499, 2, 2.76, 4.03, 6.19], 0,
            [0.36, 0.43, 0.22, 0.15, 0.12, 0.05]);
        var sig = Mix(modes * XLine.kr(1, [0.84, 0.57, 0.36, 0.16, 0.09, 0.03], 2.2));
        Out.ar(out, Pan2.ar(sig * amp));
    }).add;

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

    server.sync;
    buses = Array.fill(3, { Bus.audio(server, 2) });
    sourceGroup = Group.new(server);
    voices = [
        Synth.tail(sourceGroup, \danceZoneVoice, [\out, buses[0].index, \pan, -0.15]),
        Synth.tail(sourceGroup, \danceZoneVoice, [\out, buses[1].index, \root, 261.63, \pan, 0.15])
    ];
    mixer = Synth.after(sourceGroup, \danceMixer, [
        \bus0, buses[0].index, \bus1, buses[1].index, \pairBus, buses[2].index
    ]);
    names = ["Reed", "Pad", "Pulse", "Glass"];
    tagText = ["Tag 0   waiting", "Tag 1   waiting"];
    pairText = "Pair   waiting";
    lastSeen = [0.0, 0.0];
    strike = { |kind|
        Synth.tail(sourceGroup, if(kind == 2, \danceGong, \danceBell), [\out, buses[2].index]);
    };

    OSCdef(\danceTag, { |msg, time, addr|
        var tag, weights, zone;
        if((addr.ip == "127.0.0.1") and: { msg.size == 9 }, {
            tag = msg[1].asInteger;
            if((tag >= 0) and: { tag <= 1 }, {
                lastSeen[tag] = Main.elapsedTime;
                weights = msg.copyRange(4, 7);
                voices[tag].set(\reed, weights[0], \pad, weights[1],
                    \pulse, weights[2], \glass, weights[3], \active, msg[8]);
                zone = names[weights.maxIndex];
                tagText[tag] = if(msg[8] > 0, {
                    "Tag %   % m, % m   %".format(tag, msg[2].round(0.01), msg[3].round(0.01), zone)
                }, { "Tag %   waiting for ranges".format(tag) });
            });
        });
    }, '/uwb/tag');

    OSCdef(\dancePair, { |msg, time, addr|
        if((addr.ip == "127.0.0.1") and: { msg.size == 3 }, {
            pairText = if(msg[2] >= 0, {
                "Pair   % m   %".format(msg[2].round(0.01), ["Far", "Bell", "Gong"][msg[1]])
            }, { "Pair   waiting for both tags" });
        });
    }, '/uwb/pair');

    OSCdef(\danceStrike, { |msg, time, addr|
        if((addr.ip == "127.0.0.1") and: { msg.size == 2 }, { strike.value(msg[1]); });
    }, '/uwb/strike');

    {
        window = Window("UWB Dance", Rect(160, 130, 530, 432));
        ~danceWindow = window;
        window.view.decorator = FlowLayout(window.view.bounds, Point(13, 12), Point(6, 4));
        StaticText(window, 498@24).string_(
            if(routes, "Room mix 1-2   |   Tag 0 3-4   |   Tag 1 5-6", "Stereo room mix")
        );
        labels = Array.fill(3, { StaticText(window, 498@20) });
        addSlider = { |title, max, initial, action|
            EZSlider(window, 498@31, title, ControlSpec(0, max, \lin, 0.001), action, initial,
                labelWidth: 105);
        };
        addSlider.value("Master", 1, 0.65, { |ui| mixer.set(\master, ui.value); });
        addSlider.value("Room mix", 1, 0.75, { |ui| mixer.set(\room, ui.value); });
        addSlider.value("Tag 0 level", 1, 0.72, { |ui| mixer.set(\level0, ui.value); });
        addSlider.value("Tag 1 level", 1, 0.72, { |ui| mixer.set(\level1, ui.value); });
        addSlider.value("Bell / gong", 1, 0.55, { |ui| mixer.set(\proximity, ui.value); });
        addSlider.value("Brightness", 1, 0.5, { |ui| voices.do { |voice| voice.set(\brightness, ui.value); }; });
        addSlider.value("Space", 0.8, 0.3, { |ui| voices.do { |voice| voice.set(\space, ui.value); }; });
        Button(window, 124@28).states_([["Test bell"]]).action_({ strike.value(1); });
        Button(window, 124@28).states_([["Test gong"]]).action_({ strike.value(2); });
        Button(window, 124@28).states_([["Stop sound"]]).action_({ window.close; });

        watchdog = Routine({
            loop {
                2.do { |tag|
                    if((Main.elapsedTime - lastSeen[tag]) > 1, {
                        voices[tag].set(\active, 0);
                        tagText[tag] = "Tag %   no OSC".format(tag);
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

        window.onClose_({
            watchdog.stop;
            [\danceTag, \dancePair, \danceStrike].do { |key| OSCdef(key).free; };
            sourceGroup.freeAll;
            sourceGroup.free;
            mixer.free;
            buses.do { |bus| bus.free; };
            ~danceWindow = nil;
        });
        window.front;
    }.defer;
    ("UWB Dance listens on localhost UDP " ++ NetAddr.langPort).postln;
});
)
