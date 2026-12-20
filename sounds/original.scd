// One node per release, so a later passage can overlap a ringing plate.
// The pair bus carries the dry key until the following pair node replaces it.
SynthDef(\danceContactGong, { |out|
    var ease = { |x| var z = x.clip(0, 1); z.squared * (3 - (2 * z)) };
    var age = Line.kr(0, 29.35, 29.35, doneAction: 2);
    var body, plate, room, key;
    body = [
        [25, 0.48, 0.16, 3.9], [37, 1, 0.065, 4.6], [44, 0.45, 0.12, 4.5],
        [49, 0.43, 0.14, 5.2], [52, 0.22, 0.21, 5.7], [59, 0.14, 0.48, 6.6]
    ].sum { |row|
        var f = row[0].midicps;
        var env = (1 - (age.neg / row[2]).exp) * (age.neg / row[3]).exp;
        (SinOsc.ar(f) * 0.86 + (SinOsc.ar(f + 0.71) * 0.14)) * row[1] * env
    };
    plate = [
        [61, 0.34, 0.70, 6], [64, 0.25, 1.15, 7], [68, 0.25, 1.25, 6.8],
        [71, 0.21, 1.40, 7.2], [73, 0.24, 1.70, 7.4], [76, 0.25, 1.35, 7],
        [80, 0.20, 1.80, 7.8], [83, 0.16, 2.45, 8.3], [85, 0.13, 2.1, 8.2],
        [88, 0.11, 2.35, 8.6], [92, 0.075, 2.55, 8.2], [95, 0.056, 3.1, 8.6],
        [97, 0.035, 3, 7.6]
    ].sum { |row, i|
        var env = (1 - (age.neg / row[2]).exp).squared * (age.neg / row[3]).exp;
        var modes = [-4.2, 0, 3.1].sum { |cents, j|
            var phase = (((3 * i) + j + 1).squared * 2.39996) % 2pi;
            SinOsc.ar((row[0] + (cents / 100)).midicps, phase)
        };
        modes * env * row[1] / 1.9
    };
    // Stock mono diffusion replaces the offline stereo convolution.
    room = FreeVerb.ar(DelayN.ar(plate + (body * 0.2), 0.06, 0.06), 1, 0.9, 0.55);
    key = body + plate + (BPF.ar(room, 900, 1.8) * 0.46);
    Out.ar(out, key * ease.((29.35 - age) / 3))
})
