// UWB Dance with Sentire's forestPad as the contact sound. See DANCE_DDSP.md.
// Open this saved file in the IDE and evaluate the block. It runs dance.scd in
// contact mode; forestPad then takes the place of the pair bed, bell and gong.
// The two dancer voices stay original.
// Switch: ~danceSentire.(false)  original    ~danceSentire.(true)  forestPad
// Model file: ~danceSentireModel = "/path/forestPad.ts", or the environment
// variable UWB_SENTIRE_MODEL, or dance-models/forestPad.ts
(
var dir = thisProcess.nowExecutingPath.dirname;
var server = Server.default;
var oldRun, oldHandle, oldDDSPRun, oldDDSP, run, ddspRun, previous;
var modelPath, bufferSize, tagIDs, capturing, idle, queryTree, addDef;

if(~dancePreparing == true) { Error("Patch setup is already in progress").throw };

// dance.scd reads these.
~danceContact = true;
if(~danceGUI.isNil) { ~danceGUI = true };
if(~danceSplit.isNil) { ~danceSplit = false };
if(~danceTagIDs.isNil) { ~danceTagIDs = [0, 1] };

tagIDs = ~danceTagIDs.copy;
capturing = ~danceCapturePath.notNil;
modelPath = ~danceSentireModel ?? { "UWB_SENTIRE_MODEL".getenv };
if(modelPath.isNil or: { modelPath.isEmpty }) { modelPath = dir +/+ "dance-models/forestPad.ts" };
modelPath = modelPath.standardizePath.absolutePath;
bufferSize = ("UWB_DDSP_BUFFER".getenv ? "1024").asInteger;

// Counts only for a server that is not running yet.
"OMP_NUM_THREADS".setenv("1");
"MKL_NUM_THREADS".setenv("1");
if(server.serverRunning.not) { server.options.sampleRate = 48000 };

// Node handles of the patch that dance.scd just built. Its variables are local,
// so ask the server: flag 1 also returns every synth's control values.
queryTree = {
    var reply, done = Condition(false), responder, found = List[], walk, i = 2;
    responder = OSCFunc({ |msg|
        reply = msg;
        done.test = true;
        done.signal;
    }, '/g_queryTree.reply', server.addr);
    server.sendMsg("/g_queryTree", server.defaultGroup.nodeID, 1);
    SystemClock.sched(3, { done.test = true; done.signal; nil });
    done.wait;
    responder.free;
    walk = { |parent|
        var id = reply[i], children = reply[i + 1], synth, count;
        i = i + 2;
        if(children < 0) {
            synth = (id: id, groupID: parent, def: reply[i].asSymbol, ctl: IdentityDictionary[]);
            count = reply[i + 1];
            i = i + 2;
            count.do {
                synth.ctl[reply[i].asSymbol] = reply[i + 1];
                i = i + 2;
            };
            found.add(synth);
        } {
            children.do { walk.(id) };
        };
    };
    if(reply.notNil) { walk.(nil) };
    found
};

// Call after NN.load: the model's index is fixed when the SynthDef is built.
addDef = { |nnClass|
    SynthDef(\danceSentirePad, { |out = 0, mix = 0, reset = 0, target = 0, valid = 0,
            t_frame = 0, probe = 0, heard = 0, gain = 1|
        var scaleFreqs = Scale.minorPentatonic.degrees.collect { |degree| 210 * (2 ** (degree / 12)) };
        // Timing of the training data: gate 64 and root 128 samples after the sensor.
        var delayed = { |sig, samples|
            DelayN.ar(sig, (samples + 1) / 48000, (samples + 0.5) / 48000)
        };
        var alive = valid * (Sweep.kr(t_frame, 1) < 0.20);
        var sensor = Lag.ar(K2A.ar((target * alive).max(probe)), 0.12);
        var gate = sensor > 0.98;
        // Sentire's note sequence: a new note at every touch.
        var freq = Demand.ar(gate, 0, Dseq([Dxrand(scaleFreqs, 3)]
            ++ [Dstutter(Drand([1, 2, 3], 1), Drand(scaleFreqs, 1))], inf));
        var root = Select.ar(freq > 1.0, [K2A.ar(scaleFreqs[0]), freq]);
        var inputs = [delayed.(root, 128), sensor, delayed.(gate, 64)];
        var sig = nnClass.new(\danceSentire, \forward).ar(inputs,
            bufferSize, warmup: 8, attributes: [\reset, reset]);
        var level;
        // For dance_plot.scd, once the start-up probe is over.
        SendReply.kr(Impulse.kr(20) * heard, '/dancePlot/sentire', A2K.kr(inputs));
        sig = Sanitize.ar(sig.asArray[0]);
        // Ready report. The first 50 ms may hold leftover buffer contents.
        level = Amplitude.kr(sig * (Sweep.ar(DC.ar(0), 1) > 0.05));
        SendReply.kr(Impulse.kr(20) * (level > 0.001) * (1 - heard), '/danceSentire/ready');
        sig = (sig * gain).clip2(1);
        // From what is on the bus (pair synth and gongs, mix 0) to the model (mix 1).
        XOut.ar(out, Slew.kr(mix, 20, 20), [sig, sig]);
    }).add;
};

idle = { |why| { ("DANCE SENTIRE: " ++ why).postln; nil } };

// Retire dance_ddsp.scd: a raised run number ends a setup that is still loading.
// A finished one is freed when dance.scd stops the old patch. All is restored if
// dance.scd refuses to load, so the patch that is playing stays switchable.
oldRun = ~danceSentireRun;
oldHandle = ~danceSentire;
oldDDSPRun = ~danceDDSPRun;
oldDDSP = ~danceDDSP;
run = (oldRun ? 0) + 1;
ddspRun = (oldDDSPRun ? 0) + 1;
~danceSentireRun = run;
~danceDDSPRun = ddspRun;
~danceSentire = idle.("still loading, try again in a moment");
~danceDDSP = { "DDSP: not running; use ~danceSentire".postln; nil };
previous = ~danceStop;
try {
    (dir +/+ "dance.scd").load;
} { |error|
    ~danceSentireRun = oldRun;
    ~danceSentire = oldHandle;
    ~danceDDSPRun = oldDDSPRun;
    ~danceDDSP = oldDDSP;
    error.throw;
};

// The live plot opens with the patch; one that is already open stays.
if(~danceGUI) {
    {
        if(~dancePlotWindow.isNil or: { ~dancePlotWindow.isClosed }) { (dir +/+ "dance_plot.scd").load };
    }.defer;
};

Routine({
    var waited = 0, nnClass = \NN.asClass, synths, pairs, mixers, loaded = false;
    var orig, model, on = false, audible = false, gen = 0, resets = 0, alive = true, attached = false;
    var keys, heard, ready = false, deadline, valid, status, apply;
    var live = [false, false], lastTag = [0.0, 0.0], lastPair = 0, touching = false, lost;

    // A newer evaluation of this file or dance_ddsp.scd, or a stop, ends this run.
    var newest = { (run == ~danceSentireRun) and: { ddspRun == ~danceDDSPRun } };
    var current = { newest.() and: { alive } };
    var stale = { current.().not or: { ~danceStop !== previous } };
    var gone = { if(run == ~danceSentireRun) { ~danceSentire = idle.("not running") } };
    var keep = { |why|
        "DANCE SENTIRE: contact sound = original (%)".format(why).warn;
        ~danceSentire = idle.("contact sound = original (%)".format(why));
    };
    var cleanup = {
        if(alive) {
            alive = false;
            keys.do { |key| OSCdef.all[key] !? { |responder| responder.free } };
            heard !? { heard.free };
            CmdPeriod.remove(cleanup);
            gone.();
        };
    };
    keys = [\Tag, \Pair].collect { |k| "danceSentire%_%".format(k, run).asSymbol };
    CmdPeriod.add(cleanup);

    block { |quit|
        while { (~dancePreparing == true) and: { waited < 60 } } { 0.1.wait; waited = waited + 0.1 };
        if(current.().not) { gone.(); quit.value };
        if((~dancePreparing == true) or: { ~danceStop.isNil } or: { ~danceStop === previous }) {
            keep.("dance.scd did not start, or was stopped");
            quit.value;
        };
        previous = ~danceStop;
        if(capturing or: { ~danceCapturePath.notNil }) {
            keep.("~danceCapturePath is set, recordings contain only original sounds");
            quit.value;
        };
        if(nnClass.isNil) { keep.("nn.ar is not installed"); quit.value };
        if(File.exists(modelPath).not) { keep.("no model file " ++ modelPath); quit.value };
        while { stale.().not and: { server.sampleRate.isNil } and: { waited < 70 } } {
            0.1.wait; waited = waited + 0.1;
        };
        if(stale.()) { gone.(); quit.value };
        if(server.sampleRate.isNil or: { server.sampleRate.round != 48000 }) {
            keep.("the model needs a 48 kHz server (now %); restart the server".format(server.sampleRate));
            quit.value;
        };
        if((bufferSize < server.options.blockSize) or: { bufferSize.isPowerOfTwo.not }) {
            keep.("UWB_DDSP_BUFFER must be a power of two, at least the server block size");
            quit.value;
        };

        server.sync;
        if(stale.()) { gone.(); quit.value };
        synths = queryTree.();
        if(stale.()) { gone.(); quit.value };
        mixers = synths.select { |x| x.def == \danceMixer };
        pairs = synths.select { |x|
            (x.def == \danceContactPair) and: { mixers.size == 1 }
                and: { x.ctl[\out] == mixers[0].ctl[\pairBus] }
        };
        if(pairs.size != 1) { keep.("could not find the pair synth of dance.scd"); quit.value };
        orig = Synth.basicNew(\danceContactPair, server, pairs[0].id);

        try {
            var method;
            nnClass.load(\danceSentire, modelPath, server: server);
            method = nnClass.new(\danceSentire, \forward);
            loaded = (method.numInputs == 3) and: { method.numOutputs == 1 }
                and: { nnClass.new(\danceSentire).attrIdx(\reset).notNil }
                and: { nnClass.new(\danceSentire).info.sampleRate == 48000 };
        } { |error| error.errorString.postln };
        if(stale.()) { gone.(); quit.value };
        if(loaded.not) {
            keep.("% is not a 48 kHz model with 3 inputs, 1 output and a reset".format(modelPath));
            quit.value;
        };
        addDef.(nnClass);
        server.sync;
        if(stale.()) { gone.(); quit.value };

        // Tail of the source group: after the gongs and the pair synth, before the mixer.
        model = Synth.tail(Group.basicNew(server, pairs[0].groupID), \danceSentirePad,
            [\out, pairs[0].ctl[\out], \probe, 0.95]);

        // nn.ar loads in the background and is silent until then, or for ever if
        // that fails. So the model has to sound once, unheard and without a touch.
        heard = OSCFunc({ |msg| if(msg[1] == model.nodeID) { ready = true } },
            '/danceSentire/ready', server.addr);
        deadline = Main.elapsedTime + 30;
        while { stale.().not and: { ready.not } and: { Main.elapsedTime < deadline } } { 0.05.wait };
        heard.free;
        if(stale.()) { gone.(); quit.value };  // whatever ended this run also freed the group
        if(ready.not) { model.free; keep.("the model made no sound"); quit.value };
        model.set(\heard, 1, \probe, 0);
        0.3.wait;
        if(stale.()) { gone.(); quit.value };

        // Same filters as dance.scd for the same messages.
        valid = { |v| v.isNumber and: { v.abs < inf } };
        lost = { touching = false; model.set(\valid, 0) };
        OSCdef(keys[0], { |msg, time, addr|
            var slot;
            if((addr.ip == "127.0.0.1") and: { msg.size == 9 }) {
                slot = tagIDs.indexOf(msg[1]);
                if(slot.notNil and: { msg[1].isInteger } and: { msg.copyRange(2, 8).every(valid) }) {
                    lastTag[slot] = Main.elapsedTime;
                    live[slot] = msg[8] > 0;
                    if(live[slot].not) { lost.() };
                };
            };
        }, '/uwb/tag');

        OSCdef(keys[1], { |msg, time, addr|
            var now = Main.elapsedTime, distance;
            if(addr.ip == "127.0.0.1") {
                if((msg.size == 3) and: { [0, 1, 2].includes(msg[1]) } and: { valid.(msg[2]) }
                    and: { msg[2] >= 0 } and: { live.every(_ == true) }
                    and: { lastTag.every { |t| (now - t) < 0.20 } }) {
                    distance = msg[2];
                    if((now - lastPair) >= 0.20) { touching = false };
                    lastPair = now;
                    // Touch starts at 0.70 m and ends at 0.80 m.
                    touching = if(touching) { distance < 0.80 } { distance <= 0.70 };
                    model.set(\target, if(touching) { 1 } { distance.linlin(0.70, 3.0, 0.95, 0) },
                        \valid, 1, \t_frame, 1);
                } { lost.() };
            };
        }, '/uwb/pair');

        attached = true;
        NodeWatcher.register(model, true);
        model.onFree(cleanup);

        status = {
            "DANCE SENTIRE: contact sound = %".format(if(on) { "forestPad" } { "original" }).postln
        };

        // Only the audible version keeps running; nothing is freed.
        apply = { |wanted|
            var mine, restart;
            if(wanted != on) {
                on = wanted;
                gen = gen + 1;
                mine = gen;
                // A paused synth cannot time out: drop a distance that went stale.
                if((Main.elapsedTime - lastPair) >= 0.20) { (if(on) { model } { orig }).set(\valid, 0) };
                // Back to the model before its fade-out began: it is still playing, keep it.
                restart = on and: { audible.not };
                if(restart) {
                    model.set(\mix, 0);
                    model.run(true);
                };
                if(on.not) { orig.run(true) };
                Routine({
                    // Let fresh audio arrive (model) or old tails decay (original).
                    if(restart) {
                        // Reset only once the sensor has left its value from before the pause.
                        0.2.wait;
                        if(current.() and: { mine == gen }) {
                            resets = resets + 1;
                            model.set(\reset, resets);
                        };
                        (3 * bufferSize / 48000).wait;
                    };
                    if(wanted.not) { 0.3.wait };
                    if(current.() and: { mine == gen }) {
                        audible = on;
                        model.set(\mix, on.binaryValue);
                        0.15.wait;
                        if(current.() and: { mine == gen }) {
                            (if(on) { orig } { model }).run(false);
                        };
                    };
                }).play(SystemClock);
            };
        };

        ~danceSentire = { |wanted = true|
            case
            { current.().not } { "DANCE SENTIRE: not running".postln }
            { ~danceCapturePath.notNil } {
                "DANCE SENTIRE: no switching while ~danceCapturePath is set.".warn;
            }
            { true } { apply.(wanted == true); status.() };
            nil
        };

        apply.(true);
        status.();
    };
    if(attached.not) { alive = false; CmdPeriod.remove(cleanup) };
}).play(SystemClock);
)
