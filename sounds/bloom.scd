// A, optional slow bloom. Same key bus, same pair SynthDef and duck as J.
SynthDef(\danceContactGong, { |out|
    var age = Line.ar(0, 29.35, 29.35, doneAction: 2);
    var swell = { |rise, decay| (1 - (age.neg / rise).exp) * (age.neg / decay).exp };
    var root = 37.midicps;
    var weight = SinOsc.ar(root) * swell.(0.115, 5.2)
        + (SinOsc.ar(root * 0.5) * swell.(0.18, 4.7) * 0.74)
        + (SinOsc.ar(root + 0.41) * swell.(0.21, 5.3) * 0.18);
    // Beating doublets hang between the chord tones. Let the flexing modes
    // settle in pitch, leaving the central C# stationary.
    var plate = [
        [1.476, 0.28, 0.24, 5.4], [2.019, 0.36, 0.29, 6.1],
        [2.716, 0.19, 0.46, 6.3], [3.91, 0.21, 0.68, 6.4],
        [4.08, 0.16, 0.87, 7.3], [4.82, 0.19, 1.14, 7.6],
        [5.67, 0.14, 1.21, 7.8], [6.97, 0.12, 1.54, 7.7],
        [8.14, 0.13, 1.63, 8.0], [9.47, 0.12, 1.7, 8.3],
        [12.13, 0.105, 1.89, 8], [13.82, 0.092, 2.1, 8.2],
        [16.4, 0.08, 2.34, 8], [20.24, 0.062, 2.56, 7.8],
        [24.76, 0.048, 2.6, 7.4], [29.9, 0.035, 2.68, 7.0]
    ].sum { |row, i|
        var f = root * row[0] * (1 + ((age.neg / 0.85).exp * 0.012));
        var env = swell.(row[2], row[3]) * (1 - (age.neg / row[2]).exp);
        var phase = (i * 2.39996) % 2pi;
        var split = 0.33 + ((i * 0.373) % 1.65);
        (SinOsc.ar(f, phase) + (SinOsc.ar(f + split, phase.neg) * 0.63)) * env * row[1]
    };
    var mist = DelayN.ar(plate, 0.09, 0.09);
    4.do { |i| mist = AllpassC.ar(mist, 0.11, [0.093,0.071,0.047,0.033][i], 2.8) };
    Out.ar(out, (weight + plate + (mist * 0.49)) * 0.92 * ((29.35 - age) / 3).clip(0,1).squared)
})
