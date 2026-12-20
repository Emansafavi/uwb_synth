// Offline score. All events for a tick and its numbered audio marker travel
// together in one bundle. No OSC listener or realtime audio server required.
try {
    var root = thisProcess.nowExecutingPath.dirname.dirname;
    var dir = "DUET_DIR".getenv;
    var data = File.readAllString(dir +/+ "controls.scd").interpret;
    var rows = data[0], tail = data[1], version = data[2];
    var contact, tracker, defs, tick, events, score = List.new;
    var voices = (root +/+ "dance_voices.scd").load.value(true);
    var tap = SynthDef(\captureTap, { |t_sync, number, t_gong|
        Out.ar(6, In.ar(32, 6));
        Out.ar(12, K2A.ar(t_sync * number));
        Out.ar(20, K2A.ar(t_gong))
    });
    ~danceProbe = { |key, duck, bed, bell, pre, rate, depth|
        Out.ar(13, [key, K2A.ar(duck), bed, bell, pre, K2A.ar(rate), K2A.ar(depth)])
    };
    ~danceGongChoice = ["J", "A", "B"][version];
    contact = (root +/+ "dance_contact.scd").load;
    tracker = contact[\tracker].value;
    defs = contact[\defs] ++ voices ++ [tap];
    defs.do { |def| score.add([0, [\d_recv, def.asBytes]]) };
    score.add([0.01,
        [\s_new, \danceZoneVoice, 101, 1, 0, \out, 32, \liveOut, 0, \pan, -0.15],
        [\s_new, \danceZoneVoice, 102, 1, 0, \out, 34, \liveOut, 1, \pan, 0.15, \root, 261.63],
        [\s_new, \danceContactPair, 103, 1, 0, \out, 36],
        [\s_new, \danceMixer, 104, 1, 0, \bus0, 32, \bus1, 34, \pairBus, 36],
        [\s_new, \captureTap, 105, 1, 0]
    ]);
    events = File(dir +/+ "states.csv", "w");
    rows.do { |row, i|
        var now = i / 20, state = tracker.(row[0], now);
        var bundle = List[now + 0.02];
        2.do { |j|
            var v = row[j+1];
            bundle.add([\n_set, 101+j, \t_seen, 1, \active, v[4],
                \reed, v[0], \pad, v[1], \pulse, v[2], \glass, v[3]]);
            if(v.size > 5) { bundle.add([\n_set, 101+j, \t_motion, 1,
                \x, v[5], \y, v[6], \speed, v[7]]) }
        };
        if(state[0], {
            bundle.add([\n_set, 103, \distance, state[3], \t_frame, 1, \valid, 1, \tension, state[2]]);
            if(state[1]) { bundle.add([\s_new, \danceContactGong, -1, 2, 103, \out, 36]) };
        }, { bundle.add([\n_set, 103, \valid, 0]) });
        events.write([i, state[0].asInteger, state[1].asInteger, state[2], state[3] ? -1,
            state[4].asInteger].join(",") ++ "\n");
        bundle.add([\n_set, 105, \t_sync, 1, \number, i+1, \t_gong, state[1].asInteger]);
        score.add(bundle.asArray)
    };
    events.close;
    tick = (rows.size / 20) + 0.02;
    score.add([tick, [\n_set, 101, \active, 0], [\n_set, 102, \active, 0],
        [\n_set, 103, \valid, 0], [\n_set, 105, \t_sync, 1, \number, rows.size+1]]);
    score.add([tick + tail + 0.05, [0]]);
    Score(score.asArray).write(dir +/+ "take.osc");
    "SCORE READY".postln;
    0.exit
} { |err| err.reportError; 1.exit };
