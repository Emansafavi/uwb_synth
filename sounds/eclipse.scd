// D · Pitched sub kick and dark cymbal, launched together by the release event.
// Audio-rate deterministic FM gives the cymbal a diffuse edge without a noise burst.
SynthDef(\danceContactGong, { |out|
    var t = Line.ar(0, 9.35, 9.35, doneAction: 2);
    var env = { |attack, decay| (1 - (t.neg / attack).exp) * (t.neg / decay).exp };
    var root = 37.midicps;
    var sweep = root * (1 + (1.42 * (t.neg / 0.028).exp));
    var kick = SinOsc.ar(sweep) * env.(0.0025, 0.34) * 1.14
        + (SinOsc.ar(sweep * 0.5) * env.(0.007, 0.77) * 0.88)
        + (SinOsc.ar(sweep * 2) * env.(0.002, 0.09) * 0.22);
    var body = [37,44,49,52,59,64].sum { |note,i|
        SinOsc.ar(note.midicps, i * 1.71) * [0.59,0.30,0.29,0.22,0.16,0.12][i]
            * env.(0.04 + (i * 0.016), 1.66 + (i * 0.1))
    };
    var metal = [6.82,8.06,9.57,11.92,13.87,15.77,17.14,18.96,21.64,23.98,
        26.31,29.52,31.81,35.28,39.46,42.57,45.46,48.83,53.79,58.4,62.2,68.81,73.9,82.58
    ].sum { |ratio, i|
        var f = root * ratio, phase = (i.squared * 2.39996) % 2pi;
        var beating = SinOsc.ar(f * 0.321, phase + SinOsc.ar(f * 0.173, 0, 2.5));
        var index = (t.neg / 0.72).exp * 2.1 + 0.28;
        var flex = SinOsc.ar(0.35 + (0.17 * (i % 7)), phase, 0.62);
        SinOsc.ar(f, phase + flex + (beating * index)) * env.(0.014 + (i * 0.0009), 2.55 - (i * 0.07))
            * (0.078 / (1 + (0.028*i)))
    };
    var wash = metal;
    5.do { |i| wash = AllpassC.ar(wash, 0.07, [0.029,0.041,0.023,0.061,0.017][i], 1.6) };
    Out.ar(out, ((kick + body + LPF.ar(metal + wash, 3850)) * 0.93)
        * ((9.35 - t) / 1.75).clip(0,1).squared)
})
