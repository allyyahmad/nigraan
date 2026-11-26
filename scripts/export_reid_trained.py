"""Export Re-ID-trained OSNet weights (authors' model zoo, MSMT17 combineall) to ONNX."""

# ruff: noqa: S101, S310, UP031 — a measuring script: asserts are its checks, URLs are pinned above.
import hashlib
import importlib.util
import pathlib
import urllib.request

import gdown
import numpy as np
import torch

BASE = "https://raw.githubusercontent.com/KaiyangZhou/deep-person-reid/master/torchreid/models/"
MODELS = {
    "osnet_x0_25": ("osnet.py", "osnet_x0_25", "1Kkx2zW89jq_NETu4u42CFZTMVD5Hwm6e"),
    "osnet_x0_5": ("osnet.py", "osnet_x0_5", "1DHgmb6XV4fwG3n-CnCM0zdL9nMsZ9_RF"),
    "osnet_ain_x1_0": ("osnet_ain.py", "osnet_ain_x1_0", "1SigwBE6mPdqiJMqhuIY4aqC7--5CsMal"),
}
OUT = pathlib.Path("/out")


def arch(filename):
    p = pathlib.Path(filename)
    if not p.exists():
        urllib.request.urlretrieve(BASE + filename, p)
    print("architecture", filename, hashlib.sha256(p.read_bytes()).hexdigest())
    spec = importlib.util.spec_from_file_location(filename[:-3], p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


for name, (filename, fn, drive) in MODELS.items():
    print("=====", name)
    ck = pathlib.Path(f"{name}_msmt17.pth")
    if not ck.exists():
        gdown.download(id=drive, output=str(ck), quiet=True)
    if not ck.exists() or ck.stat().st_size < 100_000:
        print("DOWNLOAD FAILED", name)
        continue
    print(
        "checkpoint", ck.stat().st_size, hashlib.sha256(ck.read_bytes()).hexdigest(), "drive", drive
    )
    # weights_only: a downloaded pickle must not be able to run code on load.
    state = torch.load(ck, map_location="cpu", weights_only=True)
    state = state.get("state_dict", state)
    state = {(k[7:] if k.startswith("module.") else k): v for k, v in state.items()}
    model = getattr(arch(filename), fn)(num_classes=1000, pretrained=False, loss="softmax")
    own = model.state_dict()
    matched, skipped = [], []
    for k, v in state.items():
        if k in own and own[k].size() == v.size():
            own[k] = v
            matched.append(k)
        else:
            skipped.append(k)
    model.load_state_dict(own)
    untrained = sorted(set(own) - set(matched))
    bad = [k for k in untrained if not k.startswith("classifier.")]
    assert not bad, ("UNTRAINED PARAMETERS", bad[:8])
    assert not [k for k in skipped if not k.startswith("classifier.")], skipped[:8]
    print("loaded", len(matched), "parameters; head not loaded:", untrained, "skipped", skipped)
    model.eval()
    dummy = torch.randn(1, 3, 256, 128)
    with torch.no_grad():
        ref = model(dummy)
    target = OUT / f"{name}_msmt17.onnx"
    torch.onnx.export(
        model, dummy, target, input_names=["images"], output_names=["embedding"], opset_version=12
    )  # fixed batch of 1: a dynamic axis made this 2.4x slower
    assert not list(OUT.glob(f"{name}_msmt17.onnx.data")), "external weights"
    import onnxruntime as ort

    got = ort.InferenceSession(str(target), providers=["CPUExecutionProvider"]).run(
        None, {"images": dummy.numpy()}
    )[0]
    print("graph output", got.shape, "max diff from torch", float(np.abs(got - ref.numpy()).max()))
    assert got.shape == (1, 512), got.shape
    assert np.abs(got - ref.numpy()).max() < 1e-3
    print(
        "exported",
        target.name,
        target.stat().st_size,
        hashlib.sha256(target.read_bytes()).hexdigest(),
    )
print("DONE")
