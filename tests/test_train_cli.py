"""The segmentation entry point writes weights and metrics to the requested directories."""
import json

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("segmentation_models_pytorch")

from src.segmentation import train_eval  # noqa: E402


def test_checkpoint_and_output_dirs(tmp_path):
    ckpt = tmp_path / "ckpt"
    outd = tmp_path / "out"
    res = train_eval.run("unet", epochs=1, n_train=2, n_val=2, device="cpu",
                         checkpoint_dir=str(ckpt), output_dir=str(outd))
    assert (ckpt / "synthetic_unet.pt").is_file()
    data = json.loads((outd / "seg_synthetic_unet.json").read_text())
    assert data["model"] == "unet" and res["checkpoint"].startswith(str(ckpt))


def test_cli_flags_exist():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-m", "src.segmentation.train_eval", "--help"],
                       capture_output=True, text=True)
    assert "--checkpoint-dir" in r.stdout and "--output-dir" in r.stdout


def test_segformer_variants_differ():
    pytest.importorskip("transformers")
    from src.segmentation.models import build_segformer
    n0 = sum(p.numel() for p in build_segformer(variant="b0").parameters())
    n2 = sum(p.numel() for p in build_segformer(variant="b2").parameters())
    assert n2 > 5 * n0
    with pytest.raises(ValueError):
        build_segformer(variant="b9")
