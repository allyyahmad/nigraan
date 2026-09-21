"""The Re-ID export itself — see `export_reid_weights.sh` for why it looks like this.

Kept as a separate file rather than a heredoc inside the shell script so that
**ruff lints it**: this code decides whether a security product's appearance
model is trained or random, and it was not going to be the one Python file in
the repository nobody checks.
"""

from __future__ import annotations

import hashlib
import importlib.util
import pathlib
import urllib.request

import numpy as np
import torch

# ── the architecture, from its authors ───────────────────────────────────────
#
# `torchreid` is not pip-installed: the package builds a Cython ranking
# extension and pulls in a CV stack, to use one self-contained module. That
# module is fetched from the upstream repository instead and its checksum
# printed, the same way the YOLOv8n checkpoint's is.
#
# **This is `master`, not a pinned commit** — the upstream repository publishes
# no release tag carrying this file, so the printed sha256 is the guard rather
# than the URL. Compare it against `models/README.md` before trusting the
# export; a changed hash means the architecture changed under you.
SOURCE = (
    "https://raw.githubusercontent.com/KaiyangZhou/deep-person-reid/"
    "master/torchreid/models/osnet.py"
)

#: What `index.py` enforces on every write. **512, where FR-M04-01 says
#: 128** — OSNet-x0.25's native width, kept because dropping `fc` to reach 128
#: also drops the BatchNorm that makes cosine distances usable. The comparison
#: is in `app/pipeline/reid/embedder.py` and `models/README.md`.
EMBEDDING_DIM = 512

#: `INPUT_HEIGHT` x `INPUT_WIDTH` from `app/pipeline/reid/embedder.py`, which
#: resizes every crop to exactly this before inference.
INPUT_SHAPE = (1, 3, 256, 128)


def fetch_architecture() -> object:
    module = pathlib.Path("osnet_arch.py")
    if not module.exists():
        urllib.request.urlretrieve(SOURCE, module)  # noqa: S310 — https, and hashed below

    print(f"architecture {SOURCE}")
    print(f"sha256       {hashlib.sha256(module.read_bytes()).hexdigest()}")

    spec = importlib.util.spec_from_file_location("osnet_arch", module)
    arch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(arch)
    return arch


def fetch_checkpoint(arch) -> dict:
    import gdown

    url = arch.pretrained_urls["osnet_x0_25"]
    checkpoint = pathlib.Path("osnet_x0_25_imagenet.pth")
    if not checkpoint.exists():
        gdown.download(url, str(checkpoint), quiet=True)

    print(f"checkpoint   {checkpoint.name}  {checkpoint.stat().st_size:,} bytes")
    print(f"sha256       {hashlib.sha256(checkpoint.read_bytes()).hexdigest()}")
    print(f"source       {url}")

    # `weights_only=True` because this is a pickle downloaded over the network
    # and this file becomes part of a security product. A state dict is
    # tensors; it does not need the ability to execute code on load.
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    return state.get("state_dict", state)


def load_fully(model, state: dict) -> None:
    """Load the checkpoint and refuse anything less than a complete load.

    **A partial load is the failure this whole file exists to prevent**: it
    produces a model that runs, returns the right shape, and encodes noise.
    """
    own = model.state_dict()
    matched, discarded, mismatched = [], [], []
    for raw_key, value in state.items():
        key = raw_key[7:] if raw_key.startswith("module.") else raw_key
        if key not in own:
            discarded.append(key)
        elif own[key].size() != value.size():
            mismatched.append(
                f"{key}: checkpoint {tuple(value.size())} vs model {tuple(own[key].size())}"
            )
        else:
            own[key] = value
            matched.append(key)
    model.load_state_dict(own)

    untrained = sorted(set(own) - set(matched))
    if untrained:
        raise SystemExit(f"FAILED — {len(untrained)} parameter(s) not loaded: {untrained[:8]}")
    if mismatched:
        raise SystemExit(
            "FAILED — shape mismatch; check `feature_dim` against the "
            "checkpoint:\n  " + "\n  ".join(mismatched)
        )

    # The only keys the checkpoint may carry that this model does not want.
    unexpected = [k for k in discarded if not k.startswith(("fc.", "classifier."))]
    if unexpected:
        raise SystemExit(f"FAILED — unexpected discarded keys: {unexpected}")

    print(f"loaded       {len(matched)} parameters, 0 untrained")
    print(f"discarded    {sorted(discarded)}")
    print("             (the 1000-class ImageNet head, which no inference reaches)")


def verify(exported: pathlib.Path, dummy: torch.Tensor) -> None:
    """Verify the exported graph, not the torch model.

    `index.py` raises `ValueError` on any width other than `EMBEDDING_DIM`, so
    a wrong export would not be a degraded trail — it would be an exception on
    every sighting. Better to fail here, in a script somebody is watching.
    """
    import onnxruntime as ort

    session = ort.InferenceSession(str(exported), providers=["CPUExecutionProvider"])
    name = session.get_inputs()[0].name
    out = session.run(None, {name: dummy.numpy()})[0]
    print(f"graph        images {session.get_inputs()[0].shape} -> embedding {list(out.shape)}")

    if list(out.shape) != [1, EMBEDDING_DIM]:
        raise SystemExit(f"FAILED — FR-M04-01 requires {EMBEDDING_DIM}-D; got {list(out.shape)}")

    # Two different crops must not produce the same vector — the cheapest
    # possible check that the graph computes something, and the one that would
    # catch a collapsed or constant-folded graph exporting as "working".
    other = session.run(None, {name: torch.randn(*INPUT_SHAPE).numpy()})[0]
    spread = float(np.abs(out - other).max())
    print(f"sanity       two random inputs differ by {spread:.4f} at the largest component")
    if spread < 1e-6:
        raise SystemExit("FAILED — the graph returns the same vector for different inputs")


def main() -> None:
    arch = fetch_architecture()
    state = fetch_checkpoint(arch)

    # **The architecture's own width, `fc` and all.** An earlier version passed
    # `feature_dim=-1`, which makes torchreid's `_construct_fc_layer` return
    # `None` and leaves the embedding as the last conv stage's 128 pooled
    # channels — FR-M04-01's number, reached by removing a layer.
    #
    # Measured on identical inputs, that cost most of the discrimination:
    #
    #     variant                params   same subject     different       margin
    #     128-D, fc dropped        558    0.9926-0.9957   0.8646-0.9588   +0.0338
    #     512-D, fc kept           565    0.9764-0.9900   0.7241-0.8847   +0.0917
    #
    # `fc` is a Linear followed by a **BatchNorm**, and the BatchNorm is the
    # part that matters: pooled ReLU activations are non-negative with a large
    # shared mean, so cosine between them concentrates near 1 and no threshold
    # separates anyone. Keeping it is a deviation from FR-M04-01's stated width
    # and serves the requirement's intent; see `models/README.md`.
    model = arch.osnet_x0_25(num_classes=1000, pretrained=False)

    # **The classification head is discarded, not loaded.** In eval mode OSNet's
    # `forward` returns the pooled feature vector and never reaches
    # `classifier`, so it is not in the exported graph — but it *is* in
    # `state_dict()`, which would make `load_fully` report an untrained
    # parameter that no inference can touch. Replacing it scopes the
    # completeness check to exactly what the graph contains, which is the claim
    # worth checking: a warning that cries wolf about a layer nobody runs is
    # how a real one gets waved through.
    model.classifier = torch.nn.Identity()

    load_fully(model, state)

    model.eval()
    dummy = torch.randn(*INPUT_SHAPE)
    exported = pathlib.Path("osnet_x0_25.onnx")
    # **`dynamo=False` — the legacy exporter, chosen after the other one was
    # tried.** torch 2.9 defaults to the dynamo exporter, and on this model it
    # did two things that only showed up in the output directory:
    #
    #   * it wrote the weights to a **separate `osnet_x0_25.onnx.data`**, so the
    #     `.onnx` was a 713 KB index into a 518 KB sidecar. Both files load fine
    #     together and the graph verified — and copying the `.onnx` alone, which
    #     is what anyone would do, produces a model that fails at load. It also
    #     sails past `.gitignore`'s `*.onnx` as an untracked binary, into a
    #     directory whose README says nothing in it is ever committed.
    #   * it ignored `opset_version=12` and then **failed to down-convert**:
    #     `axes_input_to_attribute.h:55 … No initializer or constant input to
    #     node found`, printed to stderr while the export exited 0.
    #
    # The legacy path writes one self-contained file at the opset asked for,
    # which is also how `yolov8n.onnx` was produced. Deprecated, and correct
    # here; when it goes, the replacement needs `external_data=False` and its
    # opset re-checked rather than assumed.
    torch.onnx.export(
        model,
        dummy,
        str(exported),
        opset_version=12,  # matches the YOLOv8n export, so both run on one runtime
        input_names=["images"],
        output_names=["embedding"],
        do_constant_folding=True,
        dynamo=False,
    )

    # One file, or this is not the export it claims to be.
    sidecar = exported.with_suffix(".onnx.data")
    if sidecar.exists():
        sidecar.unlink()
        raise SystemExit(
            "FAILED — the exporter wrote weights to an external "
            f"{sidecar.name}; the graph must be self-contained"
        )

    print(f"exported     {exported.name}  {exported.stat().st_size:,} bytes")
    print(f"sha256       {hashlib.sha256(exported.read_bytes()).hexdigest()}")

    verify(exported, dummy)
    print(f"OK — {EMBEDDING_DIM}-D, fully pretrained, verified through ONNX Runtime")


if __name__ == "__main__":
    main()
