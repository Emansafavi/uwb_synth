// One definition of both individual voices and monitor routing for live and NRT.
{ |routes|
    [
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
    }),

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
    })

    ]
}
