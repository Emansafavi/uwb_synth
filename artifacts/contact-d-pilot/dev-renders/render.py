import hashlib
import importlib.util
import json
import platform
import shutil
import sys
import wave
from pathlib import Path

import numpy as np
import scipy
from scipy.io import wavfile
import torch

root = Path(__file__).resolve().parent.parent
out = Path(__file__).resolve().parent
workflow = Path.home() / "worktrees/uwb-synth-contact-d-ddsp/integration/ddsp_contact_workflow/contact.py"
ddsp = Path.home() / "Documents/Bamberg/interactive_ddsp"
spec = importlib.util.spec_from_file_location("contact", workflow)
contact = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contact)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()

contract = json.loads((root / "contract.json").read_text())
assert sha(workflow) == contract["workflow"]
assert contract["modules"] == contact.MODULES and contract["model"] == contact.MODEL
assert (platform.python_version(), np.__version__, str(torch.__version__), platform.machine()) == (
    contract["python"], contract["numpy"], contract["torch"], contract["hardware"])
assert contract["device"] == "cpu"
torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)
api = contact.upstream(ddsp)
checkpoint = torch.load(root / "best.pt", map_location="cpu", weights_only=True)
assert checkpoint["contract"] == contract
model = contact.pilot(api.synth)
model.load_state_dict(checkpoint["model_state_dict"], strict=True)
model.eval()
rows = [x for x in json.loads((root / "splits.json").read_text()) if x["split"] == "val"]
assert [int(x["take"][-3:]) for x in rows] == [19, 20, 21, 22, 23, 24, 33, 34, 37, 38, 53, 54]
ds = api.paired_data.PairedTakeDataset(str(root / "paired"), "val", chunk_s=20, train=False)
assert len(ds) == len(rows) == 12
assert [x["curve"] for x in ds.files] == [x["take"][-3:] for x in rows]
selected = {19, 22, 33, 37, 53}

def pass_once(save):
    results = []
    with torch.no_grad(), torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(2026)
        for i, row in enumerate(rows):
            item = ds[i]
            assert item["curve"] == row["take"][-3:]
            pred = model(torch.from_numpy(item["controls"]).unsqueeze(0))
            target = torch.from_numpy(item["audio"]).unsqueeze(0)
            assert pred.shape == target.shape == (1, 960000)
            score = contact.loss(api, pred, target).item()
            assert score == checkpoint["per_val_take"][i], (row["take"], score, checkpoint["per_val_take"][i])
            if int(row["take"][-3:]) not in selected:
                continue
            data = pred.squeeze(0).numpy()
            assert np.isfinite(data).all()
            digest = hashlib.sha256(data.tobytes()).hexdigest()
            results.append((row["take"], digest))
            if not save:
                continue
            source = root / "paired" / row["take"] / "audio.wav"
            target_file = out / (row["take"] + "_target.wav")
            synth_file = out / (row["take"] + "_synth.wav")
            with source.open("rb") as src, target_file.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            with synth_file.open("xb") as dst:
                wavfile.write(dst, 48000, data.astype("<f4"))
            with wave.open(str(target_file), "rb") as wav:
                assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate(), wav.getnframes()) == (1, 2, 48000, 960000)
            rate, reread = wavfile.read(synth_file)
            assert rate == 48000 and reread.shape == (960000,) and np.array_equal(data, reread)
            records.append(dict(take=row["take"], family=row["family"], batch=row["batch"],
                                target=target_file.name, synthesized=synth_file.name,
                                target_sha256=sha(target_file), synthesized_sha256=sha(synth_file),
                                synthesized_peak=float(np.max(np.abs(data))),
                                target_peak=float(np.max(np.abs(item["audio"]))),
                                validation_loss=score, float_sample_sha256=digest))
    return results

records = []
first = pass_once(True)
second = pass_once(False)
assert first == second
report = dict(checkpoint=str(root / "best.pt"), checkpoint_sha256=sha(root / "best.pt"),
              workflow=str(workflow), workflow_sha256=sha(workflow), runtime=contract,
              scipy=scipy.__version__, sample_rate=48000, samples=960000, duration_s=20,
              target_format="mono PCM16; unchanged staged WAV",
              synthesized_format="mono IEEE float32 WAV; unnormalized, unclipped",
              validation_seed=2026, noise_order=[x["take"] for x in rows],
              reproducibility="two complete validation passes, exact saved losses and identical selected float sample hashes",
              playback_warning="Float peaks may exceed 1.0; lower playback gain before listening.",
              examples=records)
with (out / "manifest.json").open("x") as f:
    json.dump(report, f, indent=2, allow_nan=False)
    f.write("\n")
print(json.dumps(report, indent=2))
