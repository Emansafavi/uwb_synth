// Play the Contact D model live from /uwb/pair (UDP 57120, the sclang default port).
//   OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 sclang live.scd
// In the IDE: open the saved file and evaluate the block. See README.md.
// The model is ../dance-models/shared.ts, or ~contactModel, or CONTACT_D_MODEL.
// Do not run it next to dance.scd or dance_ddsp.scd: both need port 57120.
// ~contactNode.set(\t_reset, 1) starts a new take; ~contactNode.set(\gain, 0.5).
(
var lib = "contact_d.scd".resolveRelative.load;
var path = ~contactModel ?? { "CONTACT_D_MODEL".getenv }
    ?? { thisProcess.nowExecutingPath.dirname +/+ "../dance-models/shared.ts" };
var bufferSize = ("CONTACT_D_BUFFER".getenv ? "512").asInteger;
var s = Server.default;
path = path.standardizePath.absolutePath;
if(File.exists(path).not) { Error("No model file: " ++ path).throw };
// Takes effect only if the server is not running yet.
"OMP_NUM_THREADS".setenv("1");
"MKL_NUM_THREADS".setenv("1");
if(NetAddr.langPort != 57120) {
    "sclang listens on port %, not 57120: /uwb/pair will not arrive".format(NetAddr.langPort).warn;
};
s.options.sampleRate = 48000;
s.options.numInputBusChannels = 0;
s.waitForBoot {
    lib[\load].(s, path);
    lib[\liveDef].(bufferSize).add;
    s.sync;
    ~contactNode = Synth(\contactDLive);
    lib[\listen].(~contactNode, { "gong".postln });
    CmdPeriod.doOnce { OSCdef(\contactDPair).free };
    "Contact D is running, buffer %".format(bufferSize).postln;
};
)
