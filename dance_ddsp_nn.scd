// Everything that names nn.ar classes. dance_ddsp.scd loads this file only when
// nn.ar is installed, so that the rest still compiles without it.
(
var hold, report;

// Control rate to audio rate without interpolation: a ramp would feed the model
// values that were never measured. All model inputs must be audio rate.
hold = { |x| Latch.ar(K2A.ar(x), Impulse.ar(ControlRate.ir)) };

// Tells the language that the model makes sound, until it sets `heard`. The first
// 50 ms are ignored: UGens with memory can start from leftover buffer contents.
report = { |x|
    SendReply.ar((x > 0) * (Sweep.ar(DC.ar(0), 1) > 0.05) * (1 - \heard.kr(0)),
        '/danceDDSP/ready');
};

(
    // Call inside a Routine. Returns false, after a warning, if the file is unusable.
    load: { |server, path, key, name|
        var shape = if(name == \shared, { [3, 1] }, { [8, 2] }), ok = false;
        try {
            var method;
            NN.load(key, path, server: server);
            method = NN(key, \forward);
            ok = [method.numInputs, method.numOutputs] == shape;
            if(ok.not) {
                "DDSP: % needs % inputs and % outputs, has % and %".format(path, shape[0],
                    shape[1], method.numInputs, method.numOutputs).warn;
            };
        } { |error|
            error.errorString.postln;
            ("DDSP: cannot load " ++ path).warn;
        };
        ok
    },

    // XOut crossfades from the original stem on the bus (mix 0) to the model (mix 1).
    def: { |key, name, bufferSize|
        var defName = ("danceDDSP_" ++ name).asSymbol;
        if(name == \shared) {
            SynthDef(defName, { |out = 0, mix = 0, reset = 0, proximity = 0, valid = 0,
                    t_frame = 0, t_gong = 0|
                var alive = valid * (Sweep.kr(t_frame, 1) < 0.20);
                var sig = NN(key, \forward).ar(
                    [hold.(proximity * alive), hold.(alive), hold.(t_gong)],
                    bufferSize, warmup: 8, attributes: [\reset, reset]);
                // For dance_plot.scd, once the start-up probe is over. A gong lasts one
                // block, so it is held long enough to be seen.
                SendReply.kr(Impulse.kr(20) * \heard.kr(0), '/dancePlot/shared',
                    [proximity * alive, alive, Trig1.kr(t_gong, 0.06)]);
                sig = Sanitize.ar(sig.asArray[0]).clip2(1);
                report.(sig.abs);
                XOut.ar(out, Slew.kr(mix, 20, 20), [sig, sig]);
            })
        } {
            SynthDef(defName, { |out = 0, mix = 0, reset = 0, t_seen = 0|
                var controls = \ctl.kr(0.dup(8));
                var alive = Sweep.kr(t_seen, 1) < 1;  // no tag packet for 1 s: all zero
                var sig = NN(key, \forward).ar(controls.collect { |c| hold.(c * alive) },
                    bufferSize, warmup: 8, attributes: [\reset, reset]);
                sig = Sanitize.ar(sig).clip2(1);
                report.(Mix(sig.asArray.abs));
                XOut.ar(out, Slew.kr(mix, 20, 20), sig);
            })
        }
    }
)
)
