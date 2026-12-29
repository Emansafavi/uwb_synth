// UWB Dance with the trained DDSP models as swappable sounds. See DANCE_DDSP.md.
// Launcher: ./start_ddsp demo   or   ./start_ddsp
// IDE: open this saved file and evaluate the block. It runs dance.scd (contact
// mode, gong D) and then adds one model synth per stem next to the original.
// Swap: ~danceDDSP.(\voice0, false)   stems: \all, \voice0, \voice1, \shared
// ~danceDDSPStart = \none;  // or \shared, [\voice0, \voice1]; default \all
(
var dir = thisProcess.nowExecutingPath.dirname;
var server = Server.default;
var names = [\voice0, \voice1, \shared];
var oldRun, oldHandle, run, previous, modelDir, bufferSize, selected, wantWindow, tagIDs, capturing;
var queryTree, tracker, idle;

if(~dancePreparing == true) { Error("Patch setup is already in progress").throw };

// dance.scd reads these. The models were trained with contact mode and gong D.
~danceContact = true;
~danceGongChoice = "D";
if(~danceGUI.isNil) { ~danceGUI = true };
if(~danceSplit.isNil) { ~danceSplit = false };
if(~danceTagIDs.isNil) { ~danceTagIDs = [0, 1] };

// Restored if dance.scd refuses to load: the patch that is playing stays switchable.
oldRun = ~danceDDSPRun;
oldHandle = ~danceDDSP;
~danceDDSPRun = (~danceDDSPRun ? 0) + 1;
run = ~danceDDSPRun;
tagIDs = ~danceTagIDs.copy;
capturing = ~danceCapturePath.notNil;
wantWindow = ~danceDDSPWindow ? ~danceGUI;
modelDir = "UWB_DDSP_MODELS".getenv;
if(modelDir.isNil or: { modelDir.isEmpty }) { modelDir = dir +/+ "dance-models" };
modelDir = modelDir.standardizePath.absolutePath;
bufferSize = ("UWB_DDSP_BUFFER".getenv ? "1024").asInteger;
selected = ~danceDDSPStart ?? {
    var env = "UWB_DDSP_START".getenv;
    if(env.isNil or: { env.isEmpty }, { \all }, { env.split($,).collect(_.asSymbol) })
};
selected = selected.asArray;
if(selected.includes(\all)) { selected = names };
selected.do { |name|
    if((names ++ [\none]).includes(name).not) { ("DDSP: unknown stem " ++ name).warn };
};

// One thread per model. An IDE start does not inherit shell variables on every
// system. A server that is already running keeps the values it was booted with.
"OMP_NUM_THREADS".setenv("1");
"MKL_NUM_THREADS".setenv("1");

idle = { |why| { ("DDSP: " ++ why).postln; nil } };
~danceDDSP = idle.("still loading, try again in a moment");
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

// Gong rule of dance_contact.scd: three readings <= 0.70 m arm it, then two
// readings above 0.70 m fire it once. An invalid reading or a 0.20 s gap disarms.
// Returns [valid, proximity, fire] for one /uwb/pair packet.
tracker = {
    var near = 0, far = 0, armed = false, last;
    { |distance, now|
        var ok = distance.isNumber and: { distance >= 0 } and: { distance < inf };
        var fire = false;
        if(ok.not or: { last.isNil } or: { (now - last) >= 0.20 }) {
            near = 0; far = 0; armed = false;
        };
        last = if(ok, now, nil);
        if(ok) {
            if(distance <= 0.70) { near = near + 1; far = 0 } { far = far + 1; near = 0 };
            if(armed) {
                if(far >= 2) { fire = true; armed = false };
            } {
                armed = near >= 3;
            };
        };
        [ok, if(ok, { 1 - (distance.min(10) / 10) }, { 0 }), fire]
    }
};

previous = ~danceStop;
try {
    (dir +/+ "dance.scd").load;
} { |error|
    ~danceDDSPRun = oldRun;
    ~danceDDSP = oldHandle;
    error.throw;
};

// The live plot opens with the patch; one that is already open stays.
if(wantWindow) {
    {
        if(~dancePlotWindow.isNil or: { ~dancePlotWindow.isClosed }) { (dir +/+ "dance_plot.scd").load };
    }.defer;
};

Routine({
    var waited = 0, synths, zones, pairs, mixers, sourceGroup, lib, nodes, stems = ();
    var keys, live, lastTag, lastPair = 0, stash, update, valid, status, apply, cleanup;
    var window, buttons = (), alive = true, fresh, zero, resets = 0, attached = false;
    var stale, gone, waiting, heard, deadline;

    // A newer evaluation or a stopped patch ends this setup.
    var current = { (run == ~danceDDSPRun) and: { alive } };
    var keep = { |why|
        ("DDSP: " ++ why ++ ". All stems stay original.").warn;
        ~danceDDSP = idle.(why ++ "; stems are original");
    };
    // The same while loading, when a stop or a newer evaluation ends this setup.
    gone = { if(run == ~danceDDSPRun) { ~danceDDSP = idle.("not running") } };
    stale = { current.().not or: { ~danceStop !== previous } };

    keys = [\Tag, \Motion, \Pair].collect { |k| "danceDDSP%_%".format(k, run).asSymbol };
    cleanup = {
        if(alive) {
            alive = false;
            keys.do { |key| OSCdef.all[key] !? { |responder| responder.free } };
            heard !? { heard.free };
            CmdPeriod.remove(cleanup);
            gone.();
            {
                if(window.notNil and: { window.isClosed.not }) { window.close };
            }.defer;
        };
    };
    CmdPeriod.add(cleanup);  // Cmd-Period also ends a setup that is still loading

    block { |quit|
        while { (~dancePreparing == true) and: { waited < 60 } } { 0.1.wait; waited = waited + 0.1 };
        if(run != ~danceDDSPRun) { quit.value };
        if((~dancePreparing == true) or: { ~danceStop.isNil } or: { ~danceStop === previous }) {
            keep.("dance.scd did not start, or was stopped");
            quit.value;
        };
        previous = ~danceStop;
        if(capturing or: { ~danceCapturePath.notNil }) {
            keep.("~danceCapturePath is set, so recordings contain only original sounds");
            quit.value;
        };
        server.sync;
        synths = queryTree.();
        zones = synths.select { |x| x.def == \danceZoneVoice };
        pairs = synths.select { |x| x.def == \danceContactPair };
        mixers = synths.select { |x| x.def == \danceMixer };
        // Start with the contact sound only: the two dancer voices change note as
        // people move. The "Tag % level" sliders of dance.scd bring them back.
        mixers.do { |x| server.sendMsg("/n_set", x.id, \level0, 0, \level1, 0) };
        {
            ~danceWindow !? { |main|
                main.view.children.do { |row|
                    var parts = row.children;
                    if(parts.any { |v| v.isKindOf(StaticText)
                        and: { tagIDs.any { |id| v.string == "Tag % level".format(id) } } }) {
                        parts.detect { |v| v.isKindOf(NumberBox) }.valueAction_(0);
                    };
                };
            };
        }.defer;
        if(\NN.asClass.isNil) {
            keep.("nn.ar is not installed");
            quit.value;
        };
        while { server.sampleRate.isNil and: { waited < 70 } } { 0.1.wait; waited = waited + 0.1 };
        if(server.sampleRate.isNil or: { server.sampleRate.round != 48000 }) {
            keep.("the models need a 48 kHz server (now %); restart the server".format(server.sampleRate));
            quit.value;
        };
        if((bufferSize < server.options.blockSize) or: { bufferSize.isPowerOfTwo.not }) {
            keep.("UWB_DDSP_BUFFER must be a power of two, at least the server block size");
            quit.value;
        };

        if((zones.size != 2) or: { pairs.size != 1 } or: { mixers.size != 1 }) {
            keep.("expected 2 voices, 1 pair and 1 mixer synth, found %, %, %"
                .format(zones.size, pairs.size, mixers.size));
            quit.value;
        };
        nodes = (
            voice0: zones.detect { |x| x.ctl[\out] == mixers[0].ctl[\bus0] },
            voice1: zones.detect { |x| x.ctl[\out] == mixers[0].ctl[\bus1] },
            shared: pairs.detect { |x| x.ctl[\out] == mixers[0].ctl[\pairBus] }
        );
        if(nodes.size != 3) {
            keep.("could not match the synths to the mixer buses");
            quit.value;
        };
        sourceGroup = Group.basicNew(server, nodes[\shared].groupID);

        // Load what exists. A missing or broken file only affects its own stem.
        lib = (dir +/+ "dance_ddsp_nn.scd").load;
        names.do { |name|
            var path = modelDir +/+ name ++ ".ts", synthName;
            stems[name] = (orig: Synth.basicNew(nodes[name].def, server, nodes[name].id), on: false,
                gen: 0, out: nodes[name].ctl[\out], why: "no model file");
            if(File.exists(path)) {
                synthName = ("danceDDSP_" ++ name).asSymbol;
                if(lib[\load].(server, path, synthName, name)) {
                    stems[name].synthName = synthName;
                    lib[\def].(synthName, name, bufferSize).add;
                } { stems[name].why = "model failed to load" };
            } { ("DDSP: no " ++ path).postln };
        };
        server.sync;
        if(stale.()) { gone.(); quit.value };
        if(names.every { |name| stems[name].synthName.isNil }) {
            keep.("no model in " ++ modelDir);
            quit.value;
        };

        // Models sit at the tail of the source group: after the gongs and the pair
        // synth, before the mixer. They start silent (mix 0).
        names.do { |name|
            var stem = stems[name];
            if(stem.synthName.notNil) {
                stem.model = Synth.tail(sourceGroup, stem.synthName, [\out, stem.out]);
            };
        };

        // No stem is swapped before its model has made sound. nn.ar loads in the
        // background and outputs zeros until then, or for ever if loading fails. So
        // at mix 0 each model gets a state that must sound, until it reports output.
        waiting = names.select { |name| stems[name].model.notNil };
        heard = OSCFunc({ |msg|
            waiting.do { |name|
                var stem = stems[name];
                if(stem.model.notNil and: { stem.model.nodeID == msg[1] }) {
                    stem.ready = true;
                    stem.model.set(\heard, 1);
                };
            };
        }, '/danceDDSP/ready', server.addr);
        deadline = Main.elapsedTime + (~danceDDSPTimeout ? 30);
        while {
            stale.().not and: { Main.elapsedTime < deadline }
                and: { waiting.any { |name| stems[name].ready != true } }
        } {
            waiting.do { |name|
                if(stems[name].ready != true) {
                    if(name == \shared) {
                        stems[name].model.set(\proximity, 1, \valid, 1, \t_frame, 1);
                    } {
                        stems[name].model.set(\ctl, [1, 0, 0, 0, 1, 0.5, 0.5, 0.4], \t_seen, 1);
                    };
                };
            };
            0.05.wait;
        };
        heard.free;
        if(stale.()) { gone.(); quit.value };
        waiting.do { |name|
            var stem = stems[name];
            if(stem.ready == true) {
                if(name == \shared) {
                    stem.model.set(\proximity, 0, \valid, 0);
                } {
                    stem.model.set(\ctl, 0.dup(8), \t_seen, 1);
                };
            } {
                "DDSP: the % model made no sound; % stays original.".format(name, name).warn;
                stem.model.free;
                stem.model = nil;
                stem.why = "model did not start";
            };
        };
        if(names.every { |name| stems[name].model.isNil }) {
            keep.("no model started");
            quit.value;
        };
        0.3.wait;  // let the zero state reach the output before anything is paused
        if(stale.()) { gone.(); quit.value };

        // Control state, filtered exactly as dance.scd filters the same messages.
        live = [false, false];
        lastTag = [0.0, 0.0];
        stash = [nil, nil];
        update = tracker.value;
        valid = { |v| v.isNumber and: { v.abs < inf } };
        fresh = { |slot| (Main.elapsedTime - lastTag[slot]) < 1 };
        // All eight inputs change in one message.
        zero = { |slot|
            stems[names[slot]].model !? { |node| node.set(\ctl, 0.dup(8), \t_seen, 1) };
        };
        OSCdef(keys[0], { |msg, time, addr|
            var slot;
            if((addr.ip == "127.0.0.1") and: { msg.size == 9 }) {
                slot = tagIDs.indexOf(msg[1]);
                if(slot.notNil and: { msg[1].isInteger } and: { msg.copyRange(2, 8).every(valid) }) {
                    lastTag[slot] = Main.elapsedTime;
                    live[slot] = msg[8] > 0;
                    if(live[slot]) {
                        // Wait for /uwb/motion, then commit both halves of the tick.
                        stash[slot] = msg.copyRange(4, 7).collect { |w| w.clip(0, 1) };
                    } {
                        stash[slot] = nil;
                        zero.(slot);
                        update.(-1, Main.elapsedTime);
                        stems[\shared].model !? { |node| node.set(\valid, 0) };
                    };
                };
            };
        }, '/uwb/tag');

        OSCdef(keys[1], { |msg, time, addr|
            var slot = tagIDs.indexOf(msg[1]);
            if((addr.ip == "127.0.0.1") and: { msg.size == 5 } and: { slot.notNil }
                and: { msg[1].isInteger } and: { msg.copyRange(2, 4).every(valid) }) {
                if(stash[slot].notNil) {
                    stems[names[slot]].model !? { |node|
                        node.set(\ctl, stash[slot] ++ [1, msg[2].clip(0, 1), msg[3].clip(0, 1),
                            msg[4].clip(0, 2.5) / 2.5], \t_seen, 1);
                    };
                    stash[slot] = nil;  // one commit per tag packet
                };
            };
        }, '/uwb/motion');

        OSCdef(keys[2], { |msg, time, addr|
            var distance = -1, state, ready, now = Main.elapsedTime;
            if(addr.ip == "127.0.0.1") {
                if((msg.size == 3) and: { [0, 1, 2].includes(msg[1]) } and: { valid.(msg[2]) }) {
                    ready = live.every(_ == true) and: { lastTag.every { |t| (now - t) < 0.20 } };
                    if(ready) { distance = msg[2] };
                };
                state = update.(distance, now);
                if(state[0]) { lastPair = now };
                stems[\shared].model !? { |node|
                    if(state[0]) {
                        // A gong sent to a paused synth would strike on resume.
                        node.set(*([\proximity, state[1], \valid, 1, \t_frame, 1]
                            ++ if(state[2] and: { stems[\shared].on }, { [\t_gong, 1] }, { [] })));
                    } { node.set(\valid, 0) };
                };
            };
        }, '/uwb/pair');

        attached = true;
        stems.do { |stem|
            stem.model !? { |node|
                NodeWatcher.register(node, true);
                node.onFree(cleanup);
            };
        };

        status = {
            var line = names.collect { |name|
                var stem = stems[name];
                "% = %".format(name, case
                    { stem.on } { "MODEL" }
                    { stem.model.isNil } { "original (" ++ stem.why ++ ")" }
                    { true } { "original" })
            };
            ("DDSP stems: " ++ line.join("  |  ")).postln;
            {
                if(window.notNil and: { window.isClosed.not }) {
                    buttons.keysValuesDo { |name, button| button.value = stems[name].on.binaryValue };
                };
            }.defer;
        };

        // Swap one stem. Only the audible version keeps running; nothing is freed.
        apply = { |name, on|
            var stem = stems[name], gen, slot = names.indexOf(name);
            if((on != stem.on) and: { stem.model.notNil }) {
                stem.on = on;
                stem.gen = stem.gen + 1;
                gen = stem.gen;
                if(on) {
                    resets = resets + 1;
                    // Drop controls that went stale while the synth was paused.
                    if(name == \shared) {
                        if((Main.elapsedTime - lastPair) >= 0.20) { stem.model.set(\valid, 0) };
                    } {
                        if(fresh.(slot).not) { zero.(slot) };
                    };
                    stem.model.set(\mix, 0, \reset, resets);
                    stem.model.run(true);
                } {
                    if(name == \shared) {
                        if((Main.elapsedTime - lastPair) >= 0.20) { stem.orig.set(\valid, 0) };
                    } {
                        if(fresh.(slot).not) { stem.orig.set(\active, 0) };
                    };
                    stem.orig.run(true);
                };
                Routine({
                    // Let fresh audio arrive (model) or old tails decay (original).
                    if(on) { 0.2.max(3 * bufferSize / 48000).wait } { 0.3.wait };
                    if(current.() and: { gen == stem.gen }) {
                        stem.model.set(\mix, on.binaryValue);
                        0.15.wait;
                        if(current.() and: { gen == stem.gen }) {
                            if(on) { stem.orig.run(false) } { stem.model.run(false) };
                        };
                    };
                }).play(SystemClock);
            };
        };

        names.do { |name|
            var stem = stems[name];
            if(stem.model.notNil) {
                if(selected.includes(name)) { apply.(name, true) } { stem.model.run(false) };
            };
        };

        ~danceDDSP = { |name = \all, on = true|
            case
            { ~danceCapturePath.notNil } {
                "DDSP: no swapping while ~danceCapturePath is set.".warn;
                status.();  // puts a clicked window button back
            }
            { current.().not } { "DDSP: not running".postln; status.() }
            { (name != \all) and: { names.includes(name).not } } {
                "DDSP: use \\all, \\voice0, \\voice1 or \\shared".warn;
            }
            { true } {
                (if(name == \all, { names }, { [name] })).do { |each|
                    var stem = stems[each];
                    if(on and: { stem.model.isNil }) {
                        "DDSP: % stays original (%)".format(each, stem.why).warn;
                    };
                    apply.(each, on == true);
                };
                status.();
            };
            nil
        };

        if(wantWindow) {
            {
                if(current.()) {
                    window = Window("UWB DDSP sounds", Rect(160, 610, 260, 116));
                    window.view.decorator = FlowLayout(window.view.bounds, Point(10, 10), Point(6, 6));
                    names.do { |name|
                        var button = Button(window, 240@28);
                        button.states_([["%: original".format(name)],
                            ["%: MODEL".format(name), Color.white, Color.new(0.1, 0.4, 0.2)]]);
                        button.value = stems[name].on.binaryValue;
                        button.enabled = stems[name].model.notNil;
                        button.action = { |b| ~danceDDSP.(name, b.value == 1) };
                        buttons[name] = button;
                    };
                    window.front;
                };
            }.defer;
        };
        "DDSP: nn.ar buffer %. The audio period (JACK/PipeWire) must not exceed it, or the models stutter."
            .format(bufferSize).postln;
        status.();
    };
    if(attached.not) { alive = false; CmdPeriod.remove(cleanup) };
}).play(SystemClock);
)
