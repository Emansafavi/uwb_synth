// Enable from the launcher with UWB_CONTACT_DUET=1 ./start. In the IDE,
// set ~danceContact = true before evaluating dance.scd from its saved file.
// Headless: UWB_CONTACT_DUET=1 ./start (omit this variable for legacy mode).
// No new OSC port or hardware outputs. Only the shared pair stem is replaced.
(
var ease, gong, pair, tracker, attach;
ease = { |x| var z = x.clip(0, 1); z.squared * (3 - (2 * z)) };

// One node per release, so a later passage can overlap a ringing plate.
// The pair bus carries the dry key until the following pair node replaces it.
gong = SynthDef(\danceContactGong, { |out|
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
});

pair = SynthDef(\danceContactPair, { |out, distance = 6.4, valid = 0, t_frame = 0, tension = 0|
    var key = In.ar(out, 1);
    var alive = valid * (Sweep.kr(t_frame, 1) < 0.20);
    var d = Lag.kr(distance, 0.12);
    var near = ((6.4 - d) / 5.2).clip(0, 1);
    var chord = Lag.kr(tension, 0.12);
    var shift = near * 1.6;
    var delay = 0.0024 + SinOsc.kr(0.155, shift, 0.00175)
        + SinOsc.kr(0.155 * 0.48, (shift * 0.48) + (pi/2), 0.00038);
    var tone = { |note, offset|
        var f = note.midicps, phase = (delay * pi * f) + offset;
        var base = SinOsc.ar(f, offset) * (0.66 + (phase.cos * 0.34));
        base + (2..6).sum { |n|
            var level = 1.25 * ((n * f / 1250).squared.neg.exp) / n.pow(1.25);
            SinOsc.ar(f * n, (offset * n) % 2pi) * level * (phase * n).cos
        }
    };
    var bed = (tone.(37, 0.1) * 0.48) + (tone.(44, 2.4) * 0.21);
    var rate = 1.15 * (50 / 1.15).pow((1 - (d / 1.65).clip(0, 1)).pow(1.45));
    var phase = Phasor.ar(0, K2A.ar(rate) * SampleDur.ir, 0, 1);
    var depth = ease.(d / 0.16);
    var bell = [0.36, 0.21, 0.12, 0.082].sum { |width, i|
        var pulse = ease.(phase / 0.035) * (phase.neg / width).exp * ease.((1 - phase) / 0.07);
        var gain = (pulse * depth) + ((1 - depth) * [0.64, 0.27, 0.27, 0.27][i]);
        SinOsc.ar(64.midicps * (i+1)) * gain * [1, 0.30, 0.10, 0.041][i]
    };
    var duck = (1 + (Amplitude.kr(key, 0.005, 0.32) * 3.6)).reciprocal;
    var shared;
    bed = bed + [37, 40, 44, 49].sum { |note, i|
        var gain = (((near * 3) - i).abs.clip(0, 1) * (pi/2)).cos;
        tone.(note, 0.9 + (i * 1.7)) * gain * 0.76
    };
    bed = bed + (tone.(52, 3.2) * ease.(chord * 1.6) * 0.42)
        + (tone.(47, 0.6) * chord * 0.64) + (tone.(59, 4.6) * chord.squared * 0.34);
    bed = LPF.ar(bed + (FreeVerb.ar(DelayN.ar(bed, 0.034, 0.034), 1, 0.72, 0.5) * 0.28), 1750);
    bell = bell * ease.((3 - d) / 1.25);
    shared = ((bed * duck * 0.10) + (bell * 0.12)) * LagUD.kr(alive, 0.7, 0.16);
    // Let already struck plates decay even after the tags disappear.
    ReplaceOut.ar(out, Limiter.ar(shared + (key * 0.19), 0.9, 0.005) ! 2)
});

// State advances once per /uwb/pair packet (~20 Hz), never on legacy strikes.
// Count sustained proximity and departure separately to reject boundary jitter.
tracker = {
    var last, inside = 0, outside = 0, armed = false;
    var entered, exited, peak = 0, recent;
    var curve = { |x| var z = x.clip(0, 1); z.squared * (3 - (2 * z)) };
    { |d, now|
        var fire = false, tension = 0, smooth;
        var ok = d.isNumber and: { d >= 0 } and: { d < inf };
        if(ok.not or: { last.isNil } or: { (now - last) >= 0.20 }, {
            inside = 0; outside = 0; armed = false;
            entered = nil; exited = nil; peak = 0; recent = nil;
        });
        last = if(ok, now, nil);
        if(ok, {
            // Causal three-sample median for pitch colour and pulse rate only.
            // Test the raw distance for three frames <= 0.70 then two > 0.70.
            recent = if(recent.isNil, { [d, d, d] }, { [recent[1], recent[2], d] });
            smooth = recent.copy.sort[1];
            if(armed, {
                outside = if(d > 0.70, outside + 1, 0);
                if(outside >= 2, { fire = true; armed = false; inside = 0; outside = 0 });
            }, {
                inside = if(d <= 0.70, inside + 1, 0);
                armed = inside >= 3;
            });
            if(entered.isNil and: { d <= 1.2 }, { entered = now; exited = nil });
            if(entered.notNil, {
                peak = curve.((now - entered) / 6.6);
                if(d >= 1.5, { exited = now; entered = nil });
            });
            tension = if(exited.isNil, peak, { peak * (1 - curve.((now - exited) / 2.3)) });
        });
        [ok, fire, tension, smooth]
    }
};
attach = { |group, bus|
    var update = tracker.value;
    var node = Synth.tail(group, \danceContactPair, [\out, bus.index]);
    { |distance|
        var state = update.(distance, Main.elapsedTime);
        if(state[0], {
            node.set(\distance, state[3], \valid, 1, \t_frame, 1, \tension, state[2]);
            if(state[1], { Synth.before(node, \danceContactGong, [\out, bus.index]) });
        }, { node.set(\valid, 0) });
    }
};
(defs: [gong, pair], tracker: tracker, attach: attach)
)
