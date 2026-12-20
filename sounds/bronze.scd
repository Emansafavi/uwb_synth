// B. A short felt contact bends the plate, while C#2 stays in tune.
SynthDef(\danceContactGong, { |out|
    var t = Line.ar(0, 29.35, 29.35, doneAction: 2);
    var root = 37.midicps;
    var env = { |attack, decay| (1 - (t.neg / attack).exp) * (t.neg / decay).exp };
    var bend = (t.neg / 0.41).exp;
    var hub = (SinOsc.ar(root) * env.(0.045, 4.7) * 0.89)
        + (SinOsc.ar(root * 0.5) * env.(0.115, 5.2) * 0.72)
        + (SinOsc.ar(root * (1.51 + (bend * 0.19))) * env.(0.019, 0.53) * 0.51)
        + (SinOsc.ar(root * (2.14 + (bend * 0.33))) * env.(0.029, 0.39) * 0.31);
    var sheet = [1.43, 1.97, 2.61, 3.18, 3.99, 4.14, 4.86, 5.78, 6.62, 7.93,
        8.44, 9.91, 11.83, 13.41, 15.9, 17.76, 19.33, 22.76, 25.91, 30.13, 33.5
    ].sum { |ratio, i|
        var f = root * ratio;
        var freq = f * (1 + (bend * (0.023 + ((i % 3) * 0.011))));
        var rise = 0.09 + (i * 0.057);
        var phase = (i.squared * 2.39996) % 2pi;
        var drift = SinOsc.ar((i % 4) + 1.2, phase) * (t.neg / 2.2).exp;
        var modes = SinOsc.ar(freq, phase + drift)
            + (SinOsc.ar(freq * 1.0027, phase.neg) * 0.62)
            + (SinOsc.ar(freq - (0.37 + (i * 0.12)), phase * 2) * 0.47);
        modes * (env.(rise, 5.9 + (i * 0.12)) + (env.(0.04, 0.36) * 0.28))
            * (0.215 / (1 + (ratio * 0.155)))
    };
    var cloud = DelayN.ar(sheet, 0.055, 0.055);
    5.do { |i| cloud = AllpassC.ar(cloud, 0.10, [0.087,0.071,0.043,0.037,0.029][i], 3.7) };
    Out.ar(out, (hub + sheet + (cloud * 0.68)) * ((29.35 - t) / 3).clip(0,1).squared)
})
