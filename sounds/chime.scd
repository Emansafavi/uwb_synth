// C · Struck C#m7. Tuned fundamentals stay still. The split overtones open out.
SynthDef(\danceContactGong, { |out|
    var t = Line.ar(0, 12.35, 12.35, doneAction: 2);
    var env = { |attack, decay| (1 - (t.neg / attack).exp) * (t.neg / decay).exp };
    var root = 37.midicps;
    var strike = (SinOsc.ar(root) * env.(0.006, 2.45) * 0.95)
        + (SinOsc.ar(root * 0.5) * env.(0.014, 1.7) * 0.74)
        + (SinOsc.ar(root * 2) * env.(0.004, 0.24) * 0.36);
    var choir = [
        [44,0.42,0.014], [49,0.38,0.021], [52,0.28,0.048], [59,0.23,0.074],
        [61,0.21,0.082], [64,0.17,0.14], [68,0.16,0.18], [71,0.11,0.24],
        [73,0.12,0.29], [80,0.09,0.32], [83,0.06,0.37], [88,0.04,0.42]
    ].sum { |row, i|
        var f = row[0].midicps, phase = (i * 2.39996) % 2pi;
        var width = (0.34 + (i * 0.16)) * (1 - (t.neg / 0.38).exp);
        var pair = SinOsc.ar(f - width, phase) + SinOsc.ar(f + width, phase * 0.75);
        pair * row[1] * 0.56 * env.(row[2], 2.2 + (0.057 * i))
    };
    var rim = [3.91, 5.84, 8.19, 9.51, 12.14, 15.72, 19.31, 24.44, 28.5].sum { |ratio,i|
        var f = root * ratio;
        SinOsc.ar(f, SinOsc.ar(f * 0.47) * (t.neg / 0.08).exp * 1.4)
            * (0.091 / (1 + (0.16*i))) * env.(0.002, 0.58 + (0.09*i))
    };
    var air = DelayN.ar(choir + rim, 0.03, 0.03);
    4.do { |i| air = AllpassC.ar(air, 0.08, [0.063,0.043,0.031,0.023][i], 1.9) };
    Out.ar(out, (strike + choir + rim + (air * 0.45)) * ((12.35 - t) / 2).clip(0,1).squared)
})
