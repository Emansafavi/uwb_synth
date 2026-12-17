import importlib.util
import json
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


rp = _load("render_echo_pilot")


def test_write_wav_roundtrip_and_clip(tmp_path):
    x = np.array([0.0, 0.5, -0.5, 1.5], dtype=np.float32)
    n = rp.write_wav(tmp_path / "a.wav", x)
    assert n == 1
    with wave.open(str(tmp_path / "a.wav")) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 48000)
        pcm = np.frombuffer(w.readframes(4), "<i2")
    assert pcm[3] == 32767 and abs(pcm[1] - 16384) <= 1
    with pytest.raises(FileExistsError):
        rp.write_wav(tmp_path / "a.wav", x)
    with pytest.raises(ValueError):
        rp.write_wav(tmp_path / "bad.wav", [np.nan])


@pytest.fixture
def indexed(tmp_path):
    if not Path(rp.DEFAULT_DDSP, "engine_ddsp").exists():
        pytest.skip("ddsp worktree missing")
    pytest.importorskip("torch")
    mk3 = _load("make_echo_3ctrl_variant")
    src = tmp_path / "src"
    for i, split in enumerate(["train", "val"]):
        d = src / f"tag1_curve_00{i}"
        (d / "raw").mkdir(parents=True)
        c = np.random.default_rng(i).random((450, 5)).astype(np.float32)
        nm = ["x_m", "y_m", "x_normalized", "y_normalized", "speed_m_s"]
        np.savez(d / "aligned_controls.npz", controls=c, valid_mask=np.ones((450, 5), bool),
                 frame_times_s=np.arange(450) / 100, channel_names=np.array(nm),
                 audio_sample_bounds=np.array([0, 216000]))
        with wave.open(str(d / "raw" / "audio.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
            w.writeframes((np.random.default_rng(5).standard_normal(216000) * 300).astype("<i2").tobytes())
        (d / "alignment_manifest.json").write_text(json.dumps({
            "profile": "mono_48k_100hz_v1", "split": split, "audio": {"path": "raw/audio.wav"},
            "audio_sample_bounds": [0, 216000],
            "channels": [{"name": n, "osc_address": f"/pilot/{n}", "osc_arg_index": j} for j, n in enumerate(nm)],
            "validity": {"per_channel": {n: {} for n in nm}}}))
    data = mk3.make_variant(src, tmp_path / "data")
    _, DS, _ = rp._import_ddsp(rp.DEFAULT_DDSP)
    DS(str(data), "val", chunk_s=4., train=False)
    return data


def test_index_alias_cannot_redirect_relative_audio(indexed, tmp_path):
    _, DS, _ = rp._import_ddsp(rp.DEFAULT_DDSP)
    take = indexed / "tag1_curve_001"
    alias = tmp_path / "alias"
    (alias / "raw").mkdir(parents=True)
    rp.write_wav(alias / "raw/audio.wav", np.zeros(216000))
    cache = indexed / "index.json"
    idx = json.loads(cache.read_text())
    entry = idx["files"][1]
    for key in ("manifest_path", "path"):
        link = alias / Path(entry[key]).name
        link.symlink_to(entry[key])
        entry[key] = str(link)
    cache.write_text(json.dumps(idx))
    before = cache.read_bytes()

    # The unguarded loader resolves raw/audio.wav against the alias directory.
    assert not DS(str(indexed), "val", chunk_s=4., train=False).loaded[0]["audio"].any()
    ds = rp.indexed_dataset(DS, str(indexed), "val")
    with wave.open(str(take / "raw/audio.wav")) as wav:
        expected = np.frombuffer(wav.readframes(216000), "<i2") / 32768
    np.testing.assert_array_equal(ds.loaded[0]["audio"], expected)
    assert Path(ds.files[0]["path"]) == take / "aligned_controls.npz"
    assert Path(ds.files[0]["manifest_path"]) == take / "alignment_manifest.json"
    assert cache.read_bytes() == before


@pytest.mark.parametrize("file", ["index.json", "tag1_curve_001/alignment_manifest.json"])
def test_missing_split_rejected(indexed, file):
    path = indexed / file
    data = json.loads(path.read_text())
    entry = data["files"][1] if file == "index.json" else data
    del entry["split"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="split"):
        rp.validated_index(indexed)


@pytest.mark.parametrize("cmd", ["render", "b2"])
@pytest.mark.parametrize("fault", ["split", "path", "channels", "bounds", "audio_sample_bounds",
                                   "frame_times_s", "profile", "width", "short", "truncated"])
def test_reject_bad_dataset_before_checkpoint(indexed, tmp_path, cmd, fault):
    take = indexed / "tag1_curve_001"
    if fault in ("split", "path", "channels"):
        path = indexed / "index.json"
        idx = json.loads(path.read_text())
        if fault == "channels":
            idx["channels"].reverse()
        else:
            idx["files"][1][fault] = idx["files"][0][fault]
        path.write_text(json.dumps(idx))
    elif fault in ("profile", "bounds"):
        path = take / "alignment_manifest.json"
        m = json.loads(path.read_text())
        if fault == "profile":
            m["profile"] = "other"
        else:
            m["audio_sample_bounds"][0] = 1
        path.write_text(json.dumps(m))
    elif fault in ("audio_sample_bounds", "frame_times_s"):
        path = take / "aligned_controls.npz"
        with np.load(path) as a:
            fields = dict(a)
        fields[fault][-1] += 1
        np.savez(path, **fields)
    else:
        path = take / "raw/audio.wav"
        if fault == "truncated":
            path.write_bytes(path.read_bytes()[:-2])
        else:
            with wave.open(str(path), "wb") as w:
                w.setparams((1, 1 if fault == "width" else 2, 48000, 0, "NONE", ""))
                w.writeframes(bytes(216000 if fault == "width" else 431998))
    before = (indexed / "index.json").read_bytes()
    out = tmp_path / "result"
    with pytest.raises(ValueError):
        rp.main([cmd, "--ckpt", "unused", "--data_root", str(indexed), "--out", str(out)])
    assert not out.exists() and (indexed / "index.json").read_bytes() == before


@pytest.mark.parametrize("cmd", ["render", "b2"])
def test_no_output_inside_data(tmp_path, cmd):
    root = tmp_path / "data"
    root.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(root, target_is_directory=True)
    for parent in (root, alias):
        with pytest.raises(ValueError, match="outside"):
            rp.main([cmd, "--data_root", str(root), "--out", str(parent / "out"), "--ckpt", "unused"])
    assert not list(root.iterdir())


def test_render_end_to_end_deterministic(tmp_path, indexed):
    torch = pytest.importorskip("torch")
    GenericControlDDSP, _, _ = rp._import_ddsp(rp.DEFAULT_DDSP)
    data = indexed
    src = tmp_path / "src"
    names = _load("make_echo_3ctrl_variant").KEEP
    cfg = {"model": dict(n_sounds=1, hidden_size=8, n_harmonic=4, n_bands=8, sampling_rate=48000,
                         block_size=480, sound_emb_dim=2)}
    model = GenericControlDDSP(n_controls=3, channel_names=names, **cfg["model"])
    ck = tmp_path / "m.pt"
    torch.save({"model_state_dict": model.state_dict(), "step": 7, "best_val_loss": 1.0, "config": cfg}, ck)
    for o in ("o1", "o2"):
        assert rp.main(["render", "--ckpt", str(ck), "--data_root", str(data), "--out", str(tmp_path / o)]) == 0
    a = (tmp_path / "o1" / "tag1_curve_001_pred.wav").read_bytes()
    b = (tmp_path / "o2" / "tag1_curve_001_pred.wav").read_bytes()
    assert a == b  # fixed seed -> identical
    assert (tmp_path / "o1" / "tag1_curve_001_target.wav").read_bytes() == (
        src / "tag1_curve_001/raw/audio.wav").read_bytes()
    with wave.open(str(tmp_path / "o1/tag1_curve_001_pred.wav")) as w:
        assert w.getnframes() == 216000
    m = json.loads((tmp_path / "o1" / "render_manifest.json").read_text())
    assert m["takes"][0]["finite"] and m["ckpt_step"] == 7
    with pytest.raises(FileExistsError):
        rp.main(["render", "--ckpt", str(ck), "--data_root", str(data), "--out", str(tmp_path / "o1")])
    out = tmp_path / "b2.json"
    args = ["b2", "--ckpt", str(ck), "--data_root", str(data), "--out", str(out), "--noise_seeds", "2"]
    assert rp.main(args) == 0
    scores = json.loads(out.read_text())[str(ck)]
    meta = json.loads((tmp_path / "b2.json.meta.json").read_text())
    assert meta["device"] == "cpu" and meta["noise_seeds"] == [0, 1]
    assert meta["shuffle_seed"] == 123 and meta["donor_curve"] == "000"
    assert meta["chunks"] == 1 and meta["checkpoints"][str(ck)]["step"] == 7
    assert scores["silence"]["n"] == 1
    for key in ("normal", "train_take_controls", "time_shuffled"):
        assert scores[key]["n"] == 2 and np.isfinite(scores[key]["mean"])
    with pytest.raises(FileExistsError):
        rp.main(args)
    other = tmp_path / "other.json"
    (tmp_path / "other.json.meta.json").write_text("reserved")
    with pytest.raises(FileExistsError):
        rp.main(["b2", "--ckpt", "unused", "--data_root", str(data), "--out", str(other)])
    assert not other.exists()


def test_b2_paired_noise_and_whole_row_shuffle():
    torch = pytest.importorskip("torch")
    from types import SimpleNamespace
    seen = []

    def model(c, sid):
        seen.append((c.clone(), torch.rand(1)))
        return c[:, :, :1]

    trainer = SimpleNamespace(spectral_loss=lambda p, a, *_: (p-a).abs().mean(),
                              silence_loss_fn=lambda a, *_: a.abs().mean())
    controls = np.arange(2400).reshape(800, 3)
    batch = [dict(controls=c, audio=c[:, 0], sound_id=0) for c in np.split(controls, 2)]
    train = SimpleNamespace(loaded=[dict(controls=controls + 7)])
    result = rp.eval_variants(model, batch, train, [], .75, [0], trainer)
    assert result["normal"] == [0] and result["train_take_controls"] == [7]
    assert result["time_shuffled"][0] > 0
    for src, shuf in zip(seen[0][0], seen[1][0]):
        assert torch.equal(src, shuf[shuf[:, 0].argsort()])
    assert seen[0][1] == seen[1][1] == seen[2][1]
