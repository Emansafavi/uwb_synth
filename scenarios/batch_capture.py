#!/usr/bin/env python3
"""Legacy realtime capture. Use python -m scenarios.contact_capture for the contact duet."""
import argparse
import datetime as dt
import json
import os
import signal
import socket
import subprocess
import time
import wave
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from positions import osc_message, PERIOD_S
from generate_unique import write_many

ROOT = Path(__file__).resolve().parents[1]

def stamp():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d-%H%M%S')

def stop(proc):
    if proc.poll() is None:
        os.killpg(proc.pid, signal.SIGTERM)
        try: proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL); proc.wait()

def validate(path, expected):
    errors = []
    try:
        ticks = [json.loads(x) for x in (path/'ticks.jsonl').read_text().splitlines()]
        if len(ticks) != expected: errors.append(f'{len(ticks)} ticks, expected {expected}')
        tags = {str(tag) for tag in json.loads((ROOT/'room.json').read_text()).get('tag_ids',[0,1])}
        if any(set(t['tracking']) != tags or t.get('receiver_error') or t.get('send_error') for t in ticks):
            errors.append('missing tag or controller error')
        if any(t['tracking'][tag]['state'] != 'tracked' for t in ticks[1:] for tag in tags):
            errors.append('untracked tag after initial acquisition')
    except Exception as exc: errors.append(f'ticks: {exc}'); ticks = []
    audio = {}
    try:
        with wave.open(str(path/'stems.wav'),'rb') as wav:
            audio = dict(channels=wav.getnchannels(), sample_rate=wav.getframerate(),
                         sample_width=wav.getsampwidth(), frames=wav.getnframes(),
                         duration_s=wav.getnframes()/wav.getframerate())
            audio['nonzero_bytes'] = sum(x != 0 for x in wav.readframes(wav.getnframes()))
        if audio['channels'] != 6 or audio['sample_width'] != 3 or audio['sample_rate'] < 44100:
            errors.append('wrong WAV format')
        if not expected*PERIOD_S-.5 <= audio['duration_s'] <= expected*PERIOD_S+3:
            errors.append('wrong WAV duration')
        if audio['nonzero_bytes'] < 1000: errors.append('silent WAV')
    except Exception as exc: errors.append(f'WAV: {exc}')
    try:
        with wave.open(str(path/'preview.wav'),'rb') as preview:
            if preview.getnchannels()!=2 or preview.getnframes()<expected*PERIOD_S*preview.getframerate()*.97:
                errors.append('invalid stereo preview')
            elif sum(x!=0 for x in preview.readframes(preview.getnframes()))<1000:
                errors.append('silent stereo preview')
    except Exception as exc: errors.append(f'preview: {exc}')
    try:
        markers = len((path/'stems.wav.sync.csv').read_text().splitlines())-1
        if markers < 50: errors.append('too few sync markers')
    except Exception as exc: errors.append(f'sync: {exc}'); markers = 0
    return dict(ok=not errors, errors=errors, ticks=len(ticks), audio=audio, sync_markers=markers)

def capture_one(scenario_path, path):
    scenario = json.loads(scenario_path.read_text())
    tag_ids = json.loads((ROOT/"room.json").read_text()).get("tag_ids", [0, 1])
    if len(tag_ids) != 2 or not all(type(tag) is int for tag in tag_ids):
        raise ValueError("invalid tag IDs")
    expected = round(scenario['duration_seconds']/PERIOD_S)
    path.mkdir()
    scd = path/'headless.scd'
    scd.write_text('''(
Server.default = Server(\\batchCapture, NetAddr("127.0.0.1", 57910));
~danceGUI = false; ~danceSplit = true; ~danceContact = false; ~danceTagIDs = ''' + json.dumps(tag_ids) + ''';
~danceCapturePath = "''' + str(path/'stems.wav') + '''";
"''' + str(ROOT/'dance.scd') + '''".load;
OSCdef(\\batchStop, { ~danceStopCapture.value; SystemClock.sched(3, { Server.default.quit; 0.exit; nil }); }, '/batch/stop');
SystemClock.sched(45, { ~danceStopCapture.value; SystemClock.sched(3, { Server.default.quit; 0.exit; nil }); nil });
)
''')
    record = dict(scenario_file=str(scenario_path), scenario_name=scenario['scenario_name'],
                  duration_s=scenario['duration_seconds'], tag_ids=tag_ids,
                  family=scenario.get('family'), variant=scenario.get('variant'),
                  seed=scenario.get('seed'), trajectory_sha256=scenario.get('trajectory_sha256'),
                  replay=scenario.get('timebase', 'ordered'),
                  started_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                  git_dirty=bool(subprocess.check_output(['git','status','--porcelain'],cwd=ROOT)), source_points={k:len(v) for k,v in scenario['tags'].items()})
    sc_log = (path/'sclang.log').open('w'); ctl_log = (path/'controller.log').open('w')
    sc = None
    try:
        sc = subprocess.Popen(['pw-jack','sclang','-D',str(scd)],cwd=ROOT,
                              stdout=sc_log,stderr=subprocess.STDOUT,start_new_session=True,
                              env={**os.environ,'QT_QPA_PLATFORM':'offscreen'})
        deadline = time.monotonic()+30
        while time.monotonic()<deadline:
            if sc.poll() is not None: raise RuntimeError(f'SuperCollider exited {sc.returncode}')
            if 'Recording '+str(path/'stems.wav') in (path/'sclang.log').read_text(errors='replace'): break
            time.sleep(.25)
        else: raise RuntimeError('SuperCollider recorder not ready in 30 seconds')
        cmd = [str(ROOT/'.venv/bin/python'),str(ROOT/'positions.py'),'--scenario',str(scenario_path),
               '--ticks',str(expected),'--capture-dir',str(path)]
        result = subprocess.run(cmd,cwd=ROOT,stdout=ctl_log,stderr=subprocess.STDOUT,
                                timeout=expected*PERIOD_S+15)
        if result.returncode: raise RuntimeError(f'controller exit {result.returncode}')
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sender:
            sender.sendto(osc_message('/batch/stop'),('127.0.0.1',57120))
        sc.wait(timeout=12)
        if 'Finalized '+str(path/'stems.wav') not in (path/'sclang.log').read_text(errors='replace'):
            raise RuntimeError('WAV finalization not confirmed')
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(path/'stems.wav'),
                        '-af','pan=stereo|c0=0.5*c0+0.5*c2+0.6*c4|c1=0.5*c1+0.5*c3+0.6*c5',
                        '-c:a','pcm_s24le',str(path/'preview.wav')],check=True,
                       stdout=subprocess.DEVNULL,stderr=ctl_log)
        record['validation'] = validate(path,expected)
    except Exception as exc:
        record['validation'] = dict(ok=False,errors=[str(exc)])
    finally:
        if sc is not None: stop(sc)
        sc_log.close(); ctl_log.close()
    record['ended_utc'] = dt.datetime.now(dt.timezone.utc).isoformat()
    (path/'run_metadata.json').write_text(json.dumps(record,indent=2)+'\n')
    return record

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--count',type=int,default=30)
    parser.add_argument('--scenario',type=Path)
    parser.add_argument('--generate-unique',action='store_true',
                        help='Generate 30 distinct 20-second interaction paths in this archive')
    args=parser.parse_args()
    if os.getenv("UWB_CONTACT_DUET")=="1":
        parser.error("Use python -m scenarios.contact_capture --mode contact for this sound")
    if args.generate_unique and args.scenario:
        parser.error('--scenario and --generate-unique cannot be combined')
    archive=ROOT/'recordings'/('simulation_batch_'+stamp())
    archive.mkdir()
    scenarios=(write_many(archive/'scenario_sources') if args.generate_unique else
               ([args.scenario.resolve()] if args.scenario else sorted((ROOT/'scenarios').glob('*.json'))))
    manifest=[]
    print(f'ARCHIVE={archive}',flush=True)
    for number in range(args.count):
        scenario=scenarios[number%len(scenarios)]
        path=archive/f'{number+1:02d}_{scenario.stem}_{stamp()}'
        item=capture_one(scenario,path)
        manifest.append(dict(number=number+1,directory=str(path),**item))
        (archive/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        print(f'{number+1}/{args.count} {scenario.stem}: {"OK" if item["validation"]["ok"] else "FAILED"}',flush=True)
        if not item['validation']['ok']:
            print('ERRORS='+str(item['validation']['errors']),flush=True)
            break
    successes=[item for item in manifest if item['validation']['ok']]
    audio_seconds=sum(item['validation']['audio']['duration_s'] for item in successes)
    report=[f'# Simulation batch {archive.name}','',f'Archive: `{archive}`',
            f'Successful sessions: {len(successes)}/{args.count}',
            f'Usable WAV duration: {audio_seconds:.1f} seconds',
            'Audio: six-channel 24-bit PCM stems.wav plus two-channel preview.wav for listening.',
            f'Playback: file-order interpolation over each declared duration ({20 if args.generate_unique else 15} seconds per scenario).',
            f'Unique generated trajectories: {len(scenarios) if args.generate_unique else 0}.',
            'These are simulation captures pending listening review.','','## Sessions','']
    report += [f'- {item["number"]:02d} {item["scenario_name"]}: {"OK" if item["validation"]["ok"] else "FAILED"} — `{item["directory"]}`' for item in manifest]
    if len(successes)!=args.count:
        report += ['','## Failure','',str(manifest[-1]['validation']['errors'])]
    (archive/'REPORT.md').write_text('\n'.join(report)+'\n')
    print(f'REPORT={archive/"REPORT.md"}',flush=True)
    return 0 if len(successes)==args.count else 1

if __name__=='__main__':
    raise SystemExit(main())
