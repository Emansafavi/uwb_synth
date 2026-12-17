import importlib.util
import json
import wave
from pathlib import Path

import numpy as np
import pytest

_spec = importlib.util.spec_from_file_location(
    "mk3", Path(__file__).resolve().parents[1] / "scripts" / "make_echo_3ctrl_variant.py")
mk3 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk3)

NAMES = ["x_m", "y_m", "x_normalized", "y_normalized", "speed_m_s"]


def _src(tmp_path):
    src = tmp_path / "src"
    rng = np.random.default_rng(0)
    for i, split in enumerate(["train", "train", "val"]):
        d = src / f"tag1_curve_00{i}"
        (d / "raw").mkdir(parents=True)
        c = rng.random((50, 5)).astype(np.float32)
        c[:, 2] = c[:, 0] / 8
        c[:, 4] *= 2.5
        np.savez(d / "aligned_controls.npz", controls=c,
                 valid_mask=np.ones((50, 5), bool), frame_times_s=np.arange(50) / 100,
                 channel_names=np.array(NAMES), audio_sample_bounds=np.array([0, 24000]))
        with wave.open(str(d / "raw" / "audio.wav"), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
            w.writeframes(np.zeros(24000, np.int16).tobytes())
        m = {"profile": "mono_48k_100hz_v1", "split": split, "audio": {"path": "raw/audio.wav"},
             "channels": [{"name": n, "osc_address": f"/pilot/{n}", "osc_arg_index": j}
                          for j, n in enumerate(NAMES)],
             "validity": {"per_channel": {n: {} for n in NAMES}}}
        (d / "alignment_manifest.json").write_text(json.dumps(m))
    (src / "index.json").write_text("{}")
    return src


def test_ctrl3(tmp_path):
    src = _src(tmp_path)
    dst = mk3.make_variant(src, tmp_path / "dst")
    assert not (dst / "index.json").exists()
    a = np.load(src / "tag1_curve_000" / "aligned_controls.npz")["controls"]
    b = np.load(dst / "tag1_curve_000" / "aligned_controls.npz")["controls"]
    assert b.shape == (50, 3) and b.dtype == np.float32
    np.testing.assert_allclose(b[:, 0], a[:, 2]); np.testing.assert_allclose(b[:, 1], a[:, 3])
    np.testing.assert_allclose(b[:, 2], a[:, 4] / 2.5, rtol=1e-6)
    m = json.loads((dst / "tag1_curve_000" / "alignment_manifest.json").read_text())
    assert [c["name"] for c in m["channels"]] == mk3.KEEP and m["n_channels"] == 3
    assert [c["osc_arg_index"] for c in m["channels"]] == [0, 1, 2]
    assert (dst / "tag1_curve_000" / "raw" / "audio.wav").exists()
    # source untouched
    assert (src / "index.json").read_text() == "{}"


def test_const3_uses_train_mean_everywhere(tmp_path):
    src = _src(tmp_path)
    dst = mk3.make_variant(src, tmp_path / "dst", "const3")
    for n in ("000", "001", "002"):
        c = np.load(dst / f"tag1_curve_{n}" / "aligned_controls.npz")["controls"]
        assert np.ptp(c, axis=0).max() == 0
    c0 = np.load(dst / "tag1_curve_000" / "aligned_controls.npz")["controls"][0]
    c2 = np.load(dst / "tag1_curve_002" / "aligned_controls.npz")["controls"][0]
    np.testing.assert_array_equal(c0, c2)
    train = np.concatenate([
        np.load(src / f"tag1_curve_{n}" / "aligned_controls.npz")["controls"][:, 2:]
        for n in ("000", "001")
    ])
    np.testing.assert_allclose(c0, train.mean(0) / [1, 1, 2.5], rtol=1e-6)


def test_audio_must_stay_inside_take(tmp_path):
    src = _src(tmp_path)
    path = src / "tag1_curve_000" / "alignment_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["audio"]["path"] = "../tag1_curve_001/raw/audio.wav"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="audio path"):
        mk3.make_variant(src, tmp_path / "dst")
    assert not (tmp_path / "dst").exists()


def test_last_take_symlink_escape_rejected_before_copy(tmp_path):
    src = _src(tmp_path)
    take = src / "tag1_curve_002"
    (take / "linked").symlink_to(src / "tag1_curve_000/raw", target_is_directory=True)
    path = take / "alignment_manifest.json"
    m = json.loads(path.read_text())
    m["audio"]["path"] = "linked/audio.wav"
    path.write_text(json.dumps(m))
    with pytest.raises(ValueError, match="audio path"):
        mk3.make_variant(src, tmp_path / "dst")
    assert not (tmp_path / "dst").exists()


@pytest.mark.parametrize("name", ["alignment_manifest.json", "aligned_controls.npz"])
def test_reject_linked_take_inputs(tmp_path, name):
    src = _src(tmp_path)
    path = src / "tag1_curve_002" / name
    outside = tmp_path / name
    path.rename(outside)
    path.symlink_to(outside)
    with pytest.raises(ValueError, match="linked"):
        mk3.make_variant(src, tmp_path / "dst")
    assert not (tmp_path / "dst").exists()


def test_missing_split_not_silently_inferred(tmp_path):
    src = _src(tmp_path)
    path = src / "tag1_curve_002/alignment_manifest.json"
    m = json.loads(path.read_text())
    del m["split"]
    path.write_text(json.dumps(m))
    with pytest.raises(ValueError, match="split"):
        mk3.make_variant(src, tmp_path / "dst", "const3")
    assert not (tmp_path / "dst").exists()


def test_refuses_overwrite(tmp_path):
    src = _src(tmp_path)
    (tmp_path / "dst").mkdir()
    with pytest.raises(FileExistsError):
        mk3.make_variant(src, tmp_path / "dst")
