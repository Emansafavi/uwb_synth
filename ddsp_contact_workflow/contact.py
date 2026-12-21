"""Contact D development-only paired DDSP baseline. See README before use."""
import argparse
import hashlib
import io
import json
import math
import os
import platform
import random
import sys
import tempfile
import types
import wave
from pathlib import Path

import numpy as np


BATCHES = {
    "UWB_D_20261220T182624Z": "f03014e703407578391007f9fe8414c5eb429e8b9887ed7b8e3c5e2f089b0f39",
    "UWB_D2_20261221T102519Z": "4c083342ba137de572c48304c172765f99f97ed099fde808d0b00d8d69b8258b",
}
MODULES = {
    "synth": "0b78dddd09a5d8b0586c7bc703c866fd5a9d7c6d241aa3c66acfcbf6eb340381",
    "paired_data": "49cccb374a8ff5d9bda30d67bad5334541fc8fa3b608b4006637b6e1bc2949fb",
}
SOURCE = "distance_m smooth_m valid gate pitch_hz close_hold tension armed gong_decay".split()
NAMES = ["proximity", "valid"]
PROFILE = dict(profile="mono_48k_100hz_v1", sample_rate_hz=48000, frame_rate_hz=100,
               block_size_samples=480, frame_sampling_convention="frame_start_zoh",
               n_frames=2000, audio_sample_bounds=[0, 960000], audio_sample_width_bytes=2)
MODEL = dict(channel_names=NAMES, hidden_size=96, oscillators=24, bands=65,
             min_centre_hz=20, max_centre_hz=12000,
             sampling_rate=48000, block_size=480)
SCALES = [4096, 2048, 1024, 512, 256, 128]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked(root, name, checks):
    path = root / name
    require(path.resolve() == path.absolute() and path.is_file(), f"unsafe path: {path}")
    data = path.read_bytes()
    require(digest(data) == checks[name], f"checksum mismatch: {path}")
    return data


def external(path, protected):
    require(path.is_absolute() and path.resolve() == path, "use a canonical absolute path")
    for root in protected:
        require(not path.is_relative_to(root.resolve()), f"protected path: {path}")
    require(not any((p / ".git").exists() for p in path.parents), "path inside Git checkout")


def fresh(path, protected):
    external(path, protected)
    path.mkdir(mode=0o700)


def select(rows, batch, families=None):
    ids = range(1, 31) if batch == 1 else range(31, 55)
    require(len(rows) == len(ids), "wrong take count")
    if families is None:
        families = {}
    selected = []
    for i, row in zip(ids, rows):
        require(row["take"] == f"contactD_curve_{i:03}", "unexpected take/order")
        split = "train"
        if 19 <= i <= 24 or i in (33, 34, 37, 38, 53, 54):
            split = "val"
        elif 25 <= i <= 30:
            split = "test"
        require(row["split"] == split, "split mismatch")
        family = row["family"]
        require(family and families.setdefault(family, split) == split, "family crosses splits")
        if split != "test":
            selected.append(dict(take=row["take"], family=family, split=split))
    return selected


def project(x):
    distance, valid = x[:, 0], x[:, 2]
    require(np.isfinite(distance).all() and np.isin(valid, [0, 1]).all(), "bad sensor")
    require(((valid == 0) | ((distance >= 0) & (distance <= 10))).all(), "bad distance")
    return np.column_stack((np.where(valid, 1 - distance / 10, 0), valid)).astype("float32")


def convert(data):
    require(list(data["channel_names"]) == SOURCE, "unexpected NPZ channels")
    require(np.array_equal(data["audio_sample_bounds"], [0, 960000]), "wrong sample bounds")
    times = data["frame_times_s"]
    require(times.shape == (2000,) and np.allclose(times, np.arange(2000)/100,
                                                   atol=1e-10, rtol=0), "wrong frame clock")
    x, mask = data["controls"], data["valid_mask"]
    require(x.shape == mask.shape == (2000, 9) and mask.dtype == bool
            and mask[:, [0, 2]].all(), "incomplete sensor coverage")
    pair = project(x)
    require(np.array_equal(pair, pair[::5].repeat(5, axis=0)), "expected 20 Hz sample hold")
    return dict(controls=pair, valid_mask=mask[:, [0, 2]], frame_times_s=times,
                channel_names=np.array(NAMES), audio_sample_bounds=data["audio_sample_bounds"])


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def stage_take(root, checks, row, dest):
    take = row["take"]

    def read(name):
        return checked(root, f"ddsp/{take}/{name}", checks)

    manifest = json.loads(read("alignment_manifest.json"))
    require(all(manifest[k] == v for k, v in PROFILE.items())
            and manifest["take_id"] == take and manifest["split"] == row["split"]
            and [ch["name"] for ch in manifest["channels"]] == SOURCE, f"bad manifest: {take}")
    with np.load(io.BytesIO(read("aligned_controls.npz")), allow_pickle=False) as data:
        aligned = convert(data)
    audio = read("audio.wav")
    with wave.open(io.BytesIO(audio), "rb") as wav:
        require(wav.getparams()[:4] == (1, 2, 48000, 960000)
                and len(wav.readframes(960000)) == 1920000, f"bad PCM: {take}")
    folder = dest / take
    folder.mkdir()
    (folder / "audio.wav").write_bytes(audio)
    np.savez(folder / "aligned_controls.npz", **aligned)
    channels = [dict(name=name, osc_address="/contact/" + name, osc_arg_index=0)
                for name in NAMES]
    write(folder / "alignment_manifest.json",
          dict(PROFILE, take_id=take, split=row["split"], channels=channels,
               n_channels=2, audio={"path": "audio.wav"}))


def stage(parent, out):
    dest = out / "paired"
    dest.mkdir()
    inventory = []
    families = {}
    plans = []
    for batch, (name, sha) in enumerate(BATCHES.items(), 1):
        root = parent / name
        sums = checked(root, "SHA256SUMS", {"SHA256SUMS": sha})
        checks = {path: h for h, path in (line.split(None, 1) for line in sums.decode().splitlines())}
        rows = select(json.loads(checked(root, "manifest.json", checks)), batch, families)
        plans.append((root, checks, rows))
    # Check all families (including sealed metadata) before opening any payload.
    for root, checks, rows in plans:
        for row in rows:
            stage_take(root, checks, row, dest)
            inventory.append(dict(row, batch=root.name))
    write(out / "splits.json", inventory)
    return inventory


def upstream(repo):
    # Execute only pinned bytes, avoiding broken engine_ddsp/__init__ and stale bytecode.
    package = types.ModuleType("_contact_ddsp")
    package.__path__ = []
    sys.modules[package.__name__] = package
    for name, sha in MODULES.items():
        file = f"engine_ddsp/{name}.py"
        source = checked(repo, file, {file: sha})
        module = types.ModuleType(package.__name__ + "." + name)
        module.__package__ = package.__name__
        sys.modules[module.__name__] = module
        exec(compile(source, str(repo / file), "exec"), module.__dict__)
        setattr(package, name, module)
    return package


def load(api, dest, inventory):
    require(not (dest / "index.json").exists(), "unexpected cached index")
    datasets = {}
    for split in ("train", "val"):
        ds = api.paired_data.PairedTakeDataset(str(dest), split, chunk_s=20, train=False)
        rows = [r for r in inventory if r["split"] == split]
        require(len(ds) == len(ds.files) == len(rows) and ds.sound_ids == {"contactD": 0}
                and ds.index["source_dir"] == str(dest) and ds.index["n_files"] == 48,
                "unexpected dataset index")
        for i, (row, entry) in enumerate(zip(rows, ds.files)):
            folder = dest / row["take"]
            item = ds[i]
            require(entry["path"] == str(folder / "aligned_controls.npz")
                    and entry["manifest_path"] == str(folder / "alignment_manifest.json")
                    and item["curve"] == row["take"][-3:] and item["sound_id"] == 0
                    and item["channel_names"] == NAMES and item["controls"].shape == (2000, 2)
                    and item["valid_mask"].all() and item["audio"].shape == (960000,),
                    f"loader mismatch: {folder}")
        datasets[split] = ds
    return datasets


def causal_fir(bands):
    """Keep the two halves adjacent, with zero lag delayed to the centre tap."""
    import torch
    length = 2 * (bands.size(-1) - 1)
    centred = torch.fft.irfft(bands, n=length).roll(length // 2, dims=-1)
    return centred * torch.hann_window(length, device=bands.device, dtype=bands.dtype)


def fraction(x, size):
    import torch
    return torch.arange(size, device=x.device, dtype=x.dtype) / size


def ramp(level, size):
    import torch
    previous = torch.nn.functional.pad(level[:, :-1], (0, 0, 1, 0))
    return torch.lerp(previous.unsqueeze(2), level.unsqueeze(2), fraction(level, size)[:, None])


def filtered_noise(synth, bands, white):
    """Overlap input blocks, then crossfade two linear FIR outputs per block."""
    import torch
    pad = torch.nn.functional.pad
    taps = causal_fir(bands)
    size, history = white.size(-1), taps.size(-1) - 1
    stream = pad(white.flatten(1), (history, 0))
    windows = stream.unfold(1, history + size, size).contiguous()
    previous = torch.cat((taps[:, :1], taps[:, :-1]), dim=1)

    def apply(kernel):
        response = synth.fft_convolve(windows, pad(kernel, (0, size - 1)))
        return response[..., history:]

    return torch.lerp(apply(previous), apply(taps), fraction(white, size))


def oscillator_phase(hz, size):
    """Phase in cycles; retain the derivative through all earlier frequency frames."""
    import torch
    cycles = hz.double() * (size / MODEL["sampling_rate"])
    # CPU scan also avoids nondeterministic CUDA floating-point cumsum.
    prefix = cycles[:, :-1].cpu().cumsum(1).to(hz.device)
    start = torch.nn.functional.pad(prefix, (0, 0, 1, 0))
    return (start.remainder(1).float().unsqueeze(2)
            + cycles.float().unsqueeze(2) * fraction(hz, size)[:, None])


def pilot(synth):
    """Free sinusoids in overlapping log-frequency ranges plus block-filtered noise."""
    import torch
    from torch import nn
    hidden, size = MODEL["hidden_size"], MODEL["block_size"]
    count, bands = MODEL["oscillators"], MODEL["bands"]

    class ContactPilot(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = nn.Sequential(nn.Linear(2, hidden), nn.SiLU())
            self.gru = nn.GRU(hidden, hidden, batch_first=True)
            self.head = nn.Linear(hidden, 2 * count + bands)
            self.register_buffer("centres", torch.logspace(
                math.log10(MODEL["min_centre_hz"]), math.log10(MODEL["max_centre_hz"]), count))

        def forward(self, pair):
            features, _ = self.gru(self.encoder(pair))
            tune, level, noise = self.head(features).split([count, count, bands], dim=-1)
            hz = self.centres * torch.exp(.24 * tune.tanh())
            phase = oscillator_phase(hz, size)
            tones = ((phase * math.tau).sin() * ramp((level - 5).sigmoid(), size)).sum(-1)
            white = torch.rand(tones.shape, device="cpu").to(tones) * 2 - 1
            return (tones + filtered_noise(synth, (noise - 5).sigmoid(), white)).flatten(1)

    return ContactPilot()


def loss(api, pred, target):
    synth = api.synth
    a, b = [synth.multiscale_fft(x, SCALES, .75) for x in (pred, target)]
    return sum((p-t).abs().mean() + (synth.safe_log(p)-synth.safe_log(t)).abs().mean()
               for p, t in zip(a, b))


def forward(api, model, item, device):
    import torch
    pair = torch.from_numpy(item["controls"]).unsqueeze(0).to(device)
    target = torch.from_numpy(item["audio"]).unsqueeze(0).to(device)
    pred = model(pair)
    require(pred.shape == target.shape == (1, 960000), "model output shape mismatch")
    value = loss(api, pred, target)
    require(math.isfinite(value.item()), "nonfinite loss")
    return value


def verify(report, contract, protected=()):
    external(report, protected)
    require(report.name == "proof.json" and report.is_file()
            and report.stat().st_nlink == 1 and report.stat().st_size <= 65536,
            "expected a small regular proof.json with one link")
    proof = json.loads(report.read_text())
    scores = proof.get("per_val_take", [])
    require(proof.get("passed") is True and proof.get("contract") == contract
            and len(scores) == 12 and all(math.isfinite(x) for x in scores)
            and math.isfinite(proof.get("initial_loss", math.nan)),
            "missing or incompatible proof")


def ablate(pair, mode):
    if mode == "constant":
        result = pair.copy()
        result[:, 0] = .5 * pair[:, 1]
        return result
    if mode == "shift":
        return np.roll(pair, len(pair) // 2, axis=0)
    require(mode == "aligned", "unknown diagnostic")
    return pair


def validate(api, model, ds, device, mode="aligned"):
    import torch
    model.eval()
    with torch.no_grad(), torch.random.fork_rng(devices=[]):
        # Pilot draws noise on CPU even on CUDA.
        torch.random.default_generator.manual_seed(2026)
        scores = []
        for i in range(len(ds)):
            item = ds[i]
            sample = dict(item, controls=ablate(item["controls"], mode))
            scores.append(forward(api, model, sample, device).item())
        return scores


def save_checkpoint(checkpoint, path):
    import torch
    fd, name = tempfile.mkstemp(dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            torch.save(checkpoint, stream)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def rescore(api, path, contract, val, device):
    import torch
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    require(checkpoint["contract"] == contract, "checkpoint contract mismatch")
    model = pilot(api.synth)
    model.load_state_dict(checkpoint["model_state_dict"], strict=True)
    model.to(device)
    scores = {"epoch": checkpoint["epoch"]}
    for mode in ("aligned", "constant", "shift"):
        scores[mode] = validate(api, model, val, device, mode)
    require(scores["aligned"] == checkpoint["per_val_take"], "checkpoint replay differs")
    return scores


def gradient_stats(model, gradients=None, *, clip=False):
    """Measure raw L2 norms; optionally cap each disjoint parameter group."""
    import torch
    if gradients is None:
        gradients = [p.grad for p in model.parameters()]
    names = (name for name, _ in model.named_parameters())
    by_name = dict(zip(names, gradients, strict=True))
    count = MODEL["oscillators"]
    groups = {"shared": [g for k, g in by_name.items() if not k.startswith("head.")]}
    for i, name in enumerate(("tuning", "amplitude", "noise")):
        rows = slice(i * count, (i + 1) * count if i < 2 else None)
        groups[name] = [by_name[k][rows] for k in ("head.weight", "head.bias")]
    with torch.no_grad():
        norms = {name: math.hypot(*(g.norm().item() for g in tensors))
                 for name, tensors in groups.items()}
        total = math.hypot(*norms.values())
        require(math.isfinite(total), "nonfinite gradient norm")
        if clip:
            for name, tensors in groups.items():
                if norms[name] > 5:
                    for g in tensors:
                        g.mul_(5 / norms[name])
    return dict(total=total, **norms)


def train(api, model, datasets, device, out, contract):
    import torch
    optimizer = torch.optim.Adam(model.parameters(), lr=.001)
    best = math.inf
    indices = list(range(len(datasets["train"])))
    with ((out / "metrics.jsonl").open("x") as log,
          (out / "gradients.jsonl").open("x") as gradient_log):
        for epoch in range(1, contract["epochs"] + 1):
            random.shuffle(indices)
            model.train()
            values = []
            for i in indices:
                optimizer.zero_grad(set_to_none=True)
                value = forward(api, model, datasets["train"][i], device)
                value.backward()
                norms = gradient_stats(model, clip=True)
                print(json.dumps(dict(epoch=epoch, train_index=i, preclip=norms),
                                 allow_nan=False), file=gradient_log, flush=True)
                optimizer.step()
                values.append(value.item())
            scores = validate(api, model, datasets["val"], device)
            val = sum(scores)/len(scores)
            stats = dict(epoch=epoch, train=sum(values)/len(values), val=val, per_val_take=scores)
            print(json.dumps(stats, allow_nan=False), file=log, flush=True)
            if val < best or epoch == contract["epochs"]:
                checkpoint = dict(model_state_dict=model.state_dict(), contract=contract, **stats)
                if val < best:
                    best = val
                    save_checkpoint(checkpoint, out / "best.pt")
                if epoch == contract["epochs"]:
                    save_checkpoint(checkpoint, out / "final.pt")
    write(out / "diagnostics.json", {
        name: rescore(api, out / f"{name}.pt", contract, datasets["val"], device)
        for name in ("best", "final")
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["proof", "train"])
    parser.add_argument("--recordings", type=Path, required=True)
    parser.add_argument("--ddsp", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--epochs", type=int, required=True)
    parser.add_argument("--proof", type=Path)
    parser.add_argument("--reviewed", action="store_true")
    args = parser.parse_args()
    require(args.epochs > 0, "epochs must be positive")
    if args.mode == "train":
        require(args.reviewed and args.proof, "independent review and proof required")
    import torch
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    device = args.device
    hardware = torch.cuda.get_device_name() if device == "cuda" else platform.machine()
    contract = dict(workflow=digest(Path(__file__).read_bytes()), modules=MODULES, batches=BATCHES,
                    model=MODEL, scales=SCALES, epochs=args.epochs, seed=0, device=device,
                    hardware=hardware, python=platform.python_version(), numpy=np.__version__,
                    torch=str(torch.__version__), cuda=torch.version.cuda)
    repo, parent = args.ddsp.resolve(), args.recordings.resolve()
    protected = [repo, parent, Path(__file__).resolve().parents[1]]
    if args.mode == "train":
        verify(args.proof, contract, protected)
    api = upstream(repo)
    fresh(args.out, protected)
    write(args.out / "contract.json", contract)
    inventory = stage(parent, args.out)
    datasets = load(api, args.out / "paired", inventory)
    random.seed(0)
    np.random.seed(0)
    torch.manual_seed(0)
    model = pilot(api.synth).to(device)
    if args.mode == "proof":
        value = forward(api, model, datasets["train"][0], device)
        gradients = torch.autograd.grad(value, tuple(model.parameters()))
        require(all(torch.isfinite(g).all().item() for g in gradients), "nonfinite gradient")
        norms = gradient_stats(model, gradients)
        scores = validate(api, model, datasets["val"], device)
        require(scores == validate(api, model, datasets["val"], device), "validation replay differs")
        write(args.out / "proof.json", dict(contract=contract, passed=True, preclip=norms,
                                            initial_loss=value.item(), per_val_take=scores))
    else:
        train(api, model, datasets, device, args.out, contract)


if __name__ == "__main__":
    main()
