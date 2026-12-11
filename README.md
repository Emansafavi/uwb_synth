# UWB Dance

Copy `positions.py`, `room.json` and `dance.scd` to the Ubuntu folder containing your working receiver. The two Pi range senders and the receiver stay running. The position module reads the receiver's JSON endpoint and sends OSC to SuperCollider on the same host.

## Listen to the demo

1. On Ubuntu, open `dance.scd` in the SuperCollider IDE. Put the cursor inside the outer parentheses and evaluate the block with Ctrl+Enter. After boot, the control window opens. Test bell and Test gong check the audio.
2. In your prototype directory run `python3 positions.py --demo`. Two simulated tags cross the four zones and approach one another. Ctrl+C stops the demo and the voices fade. Run either the demo or the live process at a time.

## Walk the room

1. Define one room corner as `(0, 0)`. Measure the usable room width along X and depth along Y. Measure the horizontal coordinates and height of each anchor from that frame, in meters. Fill in `room.json` with those measurements and the expected height at which people hold the tags. The supplied geometry is an example. Use the actual labels from the receiver even if your anchors occupy different corners. Keep the anchors fixed.
2. Run `python3 positions.py`. Check the reported XY positions against a few known floor points before walking together. A position fades if any of its three inputs is stale, too far apart in receive time, or inconsistent with the room geometry. If the receiver shows all six ranges and a tag still has no position, compare each anchor's range with a measured distance and check the room coordinates. Use the position terminal alongside your existing range dashboard.
3. By default X and Y split the room into four zones. Low X and low Y select **Reed**, high X and low Y select **Pad**, low X and high Y select **Pulse**, and high X and high Y select **Glass**. Near a boundary the voices crossfade. The sounds share a C minor palette. The defaults start bells within 1.8 m of the other tag and strike the gong when crossing inside 0.75 m. Move back outside the respective threshold plus its hysteresis margin to reset it. These values and the zone blend width are in `room.json`.

## Route the audio

Use the default stereo room mix first. The panel adjusts master, room mix, both tag levels, bell/gong level, brightness and space. Test buttons play the shared strikes.

For discrete headphones, connect both to **Ubuntu** and use a JACK or PipeWire JACK graph with six SuperCollider output ports. Quit the SuperCollider audio server, evaluate `~danceSplit = true;` in the IDE, and re-evaluate the patch. Connect ports 1–2 to the room output, 3–4 to tag 0's headset and 5–6 to tag 1's headset. The headset signals contain their own zone voice plus the shared strikes. Check each pair in the routing graph before turning up the volumes. To return to stereo, quit the audio server and evaluate `~danceSplit = false;` before loading the patch again.

## Position and audio data

`/uwb/tag` carries tag ID, X, Y, four zone gains and a live gate. `/uwb/pair` carries the proximity tier and inter-tag distance. `/uwb/strike` carries bell or gong events. All are sent on localhost to the SuperCollider language's OSC port (default 57120). If the SuperCollider post window reports a different port, pass it via `python3 positions.py --osc-port PORT`.

The patch uses separate buses for each tag voice and the shared strikes. That gives recording a direct place to capture the digital stems on one audio clock. Session recording and synchronized control logs are the next step for DDSP.
