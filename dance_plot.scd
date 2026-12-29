// Live plot of the control signals: the OSC streams from positions.py and the
// inputs that the contact model really receives. See DANCE_DDSP.md.
// dance_sentire.scd and dance_ddsp.scd open it. To reopen it, evaluate the block.
// The plot only listens. The sliders on top replace positions.py for tests: with
// "Send" on, they send the same /uwb/tag, /uwb/motion and /uwb/pair messages.
// Optional, before evaluating: ~dancePlotSeconds = 30;  // visible time, default 20
(
var span = ~dancePlotSeconds ? 20;
var tagIDs = { ~danceTagIDs ? [0, 1] };
var colors = [Color.new255(31, 119, 180), Color.new255(230, 110, 0),
    Color.new255(44, 150, 44), Color.new255(200, 40, 40)];
var data = IdentityDictionary[], model, responders, window, view;

// Slider values, and the room settings that positions.py uses too.
var room = (thisProcess.nowExecutingPath.dirname +/+ "room.json").parseYAMLFile;
var setting = { |key| room[key].asFloat };
var width = setting.("width_m"), depth = setting.("depth_m"), blend = setting.("zone_blend_m");
var bell = setting.("bell_m"), gong = setting.("gong_m"), margin = setting.("hysteresis_m");
var ctl = (distance: 2.0, x: [width * 0.375, width * 0.625], y: [depth / 2, depth / 2],
    speed: [0.3, 0.3], signal: [true, true]);
var sending = false, mode = 0, otherSender = 0, sender, panel, status, place;

// title, stream, lowest and highest value, names of the lines, unit
var osc = {
    var ids = tagIDs.();
    [
        ["/uwb/tag  %: zone weights".format(ids[0]), \tag0, 0, 1, ["reed", "pad", "pulse", "glass"]],
        ["/uwb/tag  %: zone weights".format(ids[1]), \tag1, 0, 1, ["reed", "pad", "pulse", "glass"]],
        ["/uwb/motion  %: position and speed".format(ids[0]), \motion0, 0, 2.5, ["x", "y", "m/s"]],
        ["/uwb/motion  %: position and speed".format(ids[1]), \motion1, 0, 2.5, ["x", "y", "m/s"]],
        ["/uwb/pair: distance (red line: 0.70 m)", \pair, 0, 4, ["m"], 0.70]
    ]
};
var inputs = (
    sentire: [
        ["forestPad input 1: note", \in0, 200, 400, ["Hz"]],
        ["forestPad input 2: sensor (red line: touch above 0.98)", \in1, 0, 1, ["sensor"], 0.98],
        ["forestPad input 3: touch", \in2, 0, 1, ["touch"]]
    ],
    shared: [
        ["shared input 1: proximity", \in0, 0, 1, ["proximity"]],
        ["shared input 2: signal valid", \in1, 0, 1, ["valid"]],
        ["shared input 3: gong", \in2, 0, 1, ["gong"]]
    ]
);

var add = { |key, values|
    var now = Main.elapsedTime, rows = data[key] ? [];
    // Copy instead of List:removeAt, which damaged the stored rows in a long test.
    if(rows.notEmpty and: { rows[0][0] < (now - span - 2) }) {
        rows = rows.select { |row| row[0] >= (now - span - 1) };
    };
    data[key] = rows.add([now] ++ values);
};
var numbers = { |msg, size|
    (msg.size == size) and: { msg.drop(1).every { |v| v.isNumber and: { v.abs < inf } } }
};
// The patches ignore messages from other computers, so the plot does too.
var listen = { |path, size, action|
    OSCFunc({ |msg, time, addr|
        if((addr.ip == "127.0.0.1") and: { numbers.(msg, size) }) { action.(msg) };
    }, path).fix  // survives Cmd-Period
};
var fromModel = { |name|
    listen.("/dancePlot/" ++ name, 6, { |msg|
        if(model != name) { model = name; 3.do { |i| data[[\in0, \in1, \in2][i]] = nil } };
        3.do { |i| add.([\in0, \in1, \in2][i], [msg[3 + i]]) };
    })
};

// Equal-power zone weights, as Room.weights in positions.py.
var weights = { |x, y|
    var across = { |v, center|
        var t = ((v - center + blend) / (2 * blend)).clip(0, 1);
        t * t * (3 - (2 * t))
    };
    var right = across.(x, width / 2), top = across.(y, depth / 2);
    [(1 - right) * (1 - top), right * (1 - top), (1 - right) * top, right * top].sqrt
};
// One tick of positions.py. A tag without signal sends zeros and no motion.
var send = {
    var out = NetAddr("127.0.0.1", NetAddr.langPort), d = ctl[\distance];
    tagIDs.().do { |id, i|
        var x = ctl[\x][i], y = ctl[\y][i];
        if(ctl[\signal][i]) {
            out.sendMsg('/uwb/tag', id, x, y, *(weights.(x, y) ++ [1.0]));
            out.sendMsg('/uwb/motion', id, x / width, y / depth, ctl[\speed][i]);
        } { out.sendMsg('/uwb/tag', id, *(0.0 ! 7)) };
    };
    if(ctl[\signal].every(_ == true)) {
        mode = case
            { d <= (gong + if(mode == 2) { margin } { 0 }) } { 2 }
            { d <= (bell + if(mode > 0) { margin } { 0 }) } { 1 }
            { 0 };
    } { mode = 0; d = -1.0 };
    out.sendMsg('/uwb/pair', mode, d);
};

var drawPanel = { |panel, rect, now|
    var title, key, low, high, names, limit, list, x, y, fresh;
    #title, key, low, high, names, limit = panel;
    list = data[key] ? [];
    fresh = list.notEmpty and: { (now - list.last[0]) < 0.5 };
    x = { |t| rect.right - ((now - t) / span * rect.width) };
    y = { |v| rect.bottom - (v.clip(low, high).linlin(low, high, 0.04, 0.96) * rect.height) };

    Pen.fillColor = Color.white;
    Pen.fillRect(rect);
    Pen.width = 1;
    Pen.strokeColor = Color.gray(0.88);
    (0, 5 .. span).do { |s| Pen.line(x.(now - s) @ rect.top, x.(now - s) @ rect.bottom) };
    Pen.stroke;
    if(limit.notNil) {
        Pen.strokeColor = Color.red(0.9, 0.5);
        Pen.line(rect.left @ y.(limit), rect.right @ y.(limit));
        Pen.stroke;
    };

    Pen.width = 1.5;
    names.do { |name, i|
        var last, drawing = false;
        Pen.strokeColor = colors[i];
        list.do { |row|
            var value = row[i + 1];
            if((row[0] < (now - span)) or: { value.isNil }) {
                last = nil;
            } {
                // A pause in the messages stays visible as a gap.
                if(last.isNil or: { (row[0] - (last ? 0)) > 0.3 }) {
                    Pen.moveTo(x.(row[0]) @ y.(value));
                } { Pen.lineTo(x.(row[0]) @ y.(value)); drawing = true };
                last = row[0];
            };
        };
        if(drawing) { Pen.stroke };
        Pen.stringAtPoint(
            name ++ "  " ++ if(fresh and: { list.last[i + 1].notNil }) { list.last[i + 1].round(0.01) } { "-" },
            (rect.right + 10) @ (rect.top + (i * 15)), Font.sansSerif(11), colors[i]);
    };
    Pen.stringAtPoint(title, rect.left @ (rect.top - 16), Font.sansSerif(11), Color.gray(0.2));
    [high, low].do { |v, i|
        Pen.stringAtPoint(v.asString, 8 @ (if(i == 0) { rect.top - 2 } { rect.bottom - 13 }),
            Font.sansSerif(10), Color.gray(0.45));
    };
};

~dancePlotWindow !? { |old| if(old.isClosed.not) { old.close } };

responders = [
    listen.('/uwb/tag', 9, { |msg|
        tagIDs.().indexOf(msg[1]) !? { |slot| add.([\tag0, \tag1][slot], msg.copyRange(4, 7)) };
    }),
    listen.('/uwb/motion', 5, { |msg|
        tagIDs.().indexOf(msg[1]) !? { |slot| add.([\motion0, \motion1][slot], msg.copyRange(2, 4)) };
    }),
    listen.('/uwb/pair', 3, { |msg| add.(\pair, [if(msg[2] >= 0) { msg[2] }]) }),
    OSCFunc({ |msg, time, addr|
        if((addr.ip == "127.0.0.1") and: { addr.port != NetAddr.langPort }) { otherSender = Main.elapsedTime };
    }, '/uwb/pair').fix,
    fromModel.(\sentire),
    fromModel.(\shared)
];

// To the right of the other two windows, so that it does not cover them.
window = Window("UWB Dance: control signals",
    Rect(710, 80, (Window.availableBounds.width - 720).clip(480, 900), 760));
~dancePlotWindow = window;

// Sliders: distance over the full width, then one column for each tag.
panel = CompositeView(window, Rect(0, 0, window.view.bounds.width, 138)).resize_(2);
place = { |column, row, columns = 2|
    var w = (window.view.bounds.width - 30) / 2;
    Rect(10 + (column * (w + 10)), 6 + (row * 26), if(columns == 1) { w * 2 + 10 } { w }, 22)
};
Button(panel, place.(0, 0)).states_([
    ["Send slider values: off"], ["Send slider values: ON", Color.white, Color.new255(44, 130, 44)]
]).action_({ |button| sending = button.value == 1 });
status = StaticText(panel, place.(1, 0)).font_(Font.sansSerif(11));
EZSlider(panel, place.(0, 1, 1), "Distance m", ControlSpec(0, 4, \lin, 0.01),
    { |ui| ctl[\distance] = ui.value }, ctl[\distance], labelWidth: 62, numberWidth: 38).font_(Font.sansSerif(11));
2.do { |i|
    var id = tagIDs.()[i];
    [[\x, "x m", width], [\y, "y m", depth], [\speed, "m/s", 2.5]].do { |row, k|
        var key, name, max;
        #key, name, max = row;
        EZSlider(panel, place.(i, k + 2).width_(place.(i, 0).width - 66), "Tag % %".format(id, name),
            ControlSpec(0, max, \lin, 0.01), { |ui| ctl[key][i] = ui.value }, ctl[key][i],
            labelWidth: 62, numberWidth: 38).font_(Font.sansSerif(11));
    };
    Button(panel, Rect(place.(i, 0).right - 60, place.(i, 2).top, 60, 74))
        .states_([["Signal\nlost", Color.white, Color.new255(190, 50, 50)], ["Signal\non"]])
        .value_(1).action_({ |button| ctl[\signal][i] = button.value == 1 });
};
// 20 messages per second as positions.py, on SystemClock so that drawing cannot delay them.
sender = SkipJack({ if(sending) { send.() } }, 0.05, name: "danceSliders", clock: SystemClock);

view = UserView(window, window.view.bounds.top_(138).height_(window.view.bounds.height - 138)).resize_(5).background_(Color.gray(0.96));
view.drawFunc = { |v|
    var now = Main.elapsedTime;
    var panels = osc.() ++ (inputs[model] ? []);
    var height = (v.bounds.height - 24) / 8;
    status.string = if(sending and: { (now - otherSender) < 1 }) {
        "positions.py is sending too: stop it"
    } { "" };
    panels.do { |panel, i|
        drawPanel.(panel, Rect(36, (i * height) + 20, v.bounds.width - 136, height - 24), now);
    };
    if(model.isNil) {
        Pen.stringAtPoint("Model inputs appear here when forestPad or the shared model plays.",
            36 @ ((5 * height) + 20), Font.sansSerif(12), Color.gray(0.4));
    };
    Pen.stringAtPoint("last % seconds, one grid line every 5 s".format(span),
        36 @ (v.bounds.height - 20), Font.sansSerif(10), Color.gray(0.45));
};
// 10 frames per second: drawing shares the language with the OSC responders.
view.frameRate = 10;
view.animate = true;
window.onClose = { sender.stop; responders.do(_.free) };
window.front;
)
