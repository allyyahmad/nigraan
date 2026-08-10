#!/usr/bin/env python3
"""Two-stage Nigraan gatekeeper runner.

Stage 1: MOG2 motion gate at 640x360 with frame skipping.
Stage 2: YOLOv8n person detector on frames that pass Stage 1.

Input may be a video file, an RTSP URL, or a folder of image frames. Output is
JSON Lines, one record for each input frame, so downstream backend work can
consume the same contract during milestone 2.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass(frozen=True)
class GatekeeperConfig:
    width: int = 640
    height: int = 360
    frame_skip: int = 3
    motion_min_ratio: float = 0.02
    motion_max_ratio: float = 0.60
    person_conf_threshold: float = 0.25


def motion_ratio(changed_pixels: int, total_pixels: int) -> float:
    """Return changed pixel ratio, guarded for empty masks."""
    if total_pixels <= 0:
        return 0.0
    return max(0.0, min(1.0, changed_pixels / total_pixels))


def classify_motion(ratio: float, config: GatekeeperConfig) -> str:
    """Classify Bouncer-1 result using the locked 2-60 percent motion band."""
    if ratio < config.motion_min_ratio:
        return "NO_MOTION"
    if ratio > config.motion_max_ratio:
        return "TOO_MUCH_MOTION"
    return "MOTION"


def should_process_frame(frame_idx: int, frame_skip: int) -> bool:
    """Return True for frames selected by the configured frame skip."""
    if frame_skip <= 1:
        return True
    return frame_idx % frame_skip == 0


def person_decision(confidences: Sequence[float], threshold: float) -> tuple[bool, float]:
    """Return whether any person confidence meets threshold and the max conf."""
    max_conf = max(confidences, default=0.0)
    return max_conf >= threshold, max_conf


class MotionGate:
    """OpenCV-backed MOG2 motion gate."""

    def __init__(self, config: GatekeeperConfig) -> None:
        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "OpenCV and NumPy are required. Install nigraan-ai/requirements.txt."
            ) from exc

        self._cv2 = cv2
        self._np = np
        self._config = config
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=250,
            varThreshold=16,
            detectShadows=True,
        )
        self._kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

    def evaluate(self, frame: Any) -> tuple[str, float]:
        cv2 = self._cv2
        resized = cv2.resize(frame, (self._config.width, self._config.height))
        mask = self._subtractor.apply(resized)
        _, binary = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)
        cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, self._kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_DILATE, self._kernel)

        changed = int(self._np.count_nonzero(cleaned))
        ratio = motion_ratio(changed, self._config.width * self._config.height)
        return classify_motion(ratio, self._config), ratio


class YoloPersonDetector:
    """Ultralytics YOLOv8n wrapper for class 0 person detections."""

    def __init__(self, model_path: str, config: GatekeeperConfig, device: str) -> None:
        try:
            from ultralytics import YOLO  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "Ultralytics is required for Bouncer-2. "
                "Install nigraan-ai/requirements.txt."
            ) from exc

        self._model = YOLO(model_path)
        self._config = config
        self._device = device

    def evaluate(self, frame: Any) -> tuple[bool, float]:
        results = self._model.predict(
            frame,
            conf=self._config.person_conf_threshold,
            classes=[0],
            device=self._device,
            verbose=False,
        )
        confidences: list[float] = []
        for result in results:
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            conf_values = getattr(boxes, "conf", None)
            if conf_values is None:
                continue
            for value in conf_values:
                confidences.append(float(value))
        return person_decision(confidences, self._config.person_conf_threshold)

    def export_onnx(self, output_dir: Path) -> Path:
        output_dir.mkdir(parents=True, exist_ok=True)
        exported = self._model.export(format="onnx")
        exported_path = Path(exported)
        target = output_dir / "yolov8n.onnx"
        if exported_path.resolve() != target.resolve():
            target.write_bytes(exported_path.read_bytes())
        return target


class DisabledPersonDetector:
    """Explicit Bouncer-2 bypass for dependency-light smoke runs."""

    def evaluate(self, frame: Any) -> tuple[bool, float]:
        return False, 0.0


def iter_image_folder(input_dir: Path) -> Iterator[tuple[int, Any]]:
    try:
        import cv2  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV is required to read image folders. Install requirements.txt."
        ) from exc

    paths = sorted(
        p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    )
    for idx, path in enumerate(paths):
        frame = cv2.imread(str(path))
        if frame is not None:
            yield idx, frame


def iter_video(input_uri: str) -> Iterator[tuple[int, Any]]:
    try:
        import cv2  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV is required to read video/RTSP inputs. Install requirements.txt."
        ) from exc

    capture = cv2.VideoCapture(input_uri)
    if not capture.isOpened():
        raise RuntimeError(f"Could not open input: {input_uri}")

    frame_idx = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            yield frame_idx, frame
            frame_idx += 1
    finally:
        capture.release()


def iter_frames(input_path: str) -> Iterator[tuple[int, Any]]:
    path = Path(input_path)
    if path.exists() and path.is_dir():
        yield from iter_image_folder(path)
        return
    yield from iter_video(input_path)


def build_record(
    frame_idx: int,
    b1_decision: str,
    ratio: float,
    person_present: bool,
    person_conf: float,
    config: GatekeeperConfig,
) -> dict[str, Any]:
    return {
        "frame_idx": frame_idx,
        "b1_decision": b1_decision,
        "motion_ratio": round(ratio, 6),
        "b2_person_present": person_present,
        "b2_max_conf": round(person_conf, 6),
        "final_decision": "PASS" if b1_decision == "MOTION" and person_present else "FILTER",
        "config": asdict(config),
    }


def run(args: argparse.Namespace) -> int:
    config = GatekeeperConfig(
        width=args.width,
        height=args.height,
        frame_skip=args.frame_skip,
        motion_min_ratio=args.motion_min_ratio,
        motion_max_ratio=args.motion_max_ratio,
        person_conf_threshold=args.person_conf,
    )

    motion_gate = MotionGate(config)
    person_detector: Any
    if args.disable_b2:
        person_detector = DisabledPersonDetector()
    else:
        person_detector = YoloPersonDetector(args.yolo_model, config, args.device)
        if args.export_onnx:
            target = person_detector.export_onnx(Path(args.weights_dir))
            print(f"Exported ONNX: {target}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with out_path.open("w", encoding="utf-8") as fh:
        for frame_idx, frame in iter_frames(args.input):
            if not should_process_frame(frame_idx, config.frame_skip):
                record = build_record(
                    frame_idx,
                    "FRAME_SKIPPED",
                    0.0,
                    False,
                    0.0,
                    config,
                )
                fh.write(json.dumps(record, separators=(",", ":")) + "\n")
                continue

            b1_decision, ratio = motion_gate.evaluate(frame)
            person_present = False
            person_conf = 0.0
            if b1_decision == "MOTION":
                person_present, person_conf = person_detector.evaluate(frame)

            record = build_record(
                frame_idx,
                b1_decision,
                ratio,
                person_present,
                person_conf,
                config,
            )
            fh.write(json.dumps(record, separators=(",", ":")) + "\n")

    return 0


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Nigraan MOG2 + YOLOv8n gatekeeper and emit JSONL."
    )
    parser.add_argument("--input", required=True, help="Video path, RTSP URL, or frame folder.")
    parser.add_argument("--out", required=True, help="Output JSON Lines file.")
    parser.add_argument("--yolo-model", default="yolov8n.pt", help="YOLOv8n .pt path/name.")
    parser.add_argument("--device", default="cpu", help="Ultralytics device, default cpu.")
    parser.add_argument("--weights-dir", default="weights", help="ONNX export directory.")
    parser.add_argument("--export-onnx", action="store_true", help="Export YOLOv8n ONNX.")
    parser.add_argument(
        "--disable-b2",
        action="store_true",
        help="Bypass YOLO for dependency-light B1 smoke runs.",
    )
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--frame-skip", type=int, default=3)
    parser.add_argument("--motion-min-ratio", type=float, default=0.02)
    parser.add_argument("--motion-max-ratio", type=float, default=0.60)
    parser.add_argument("--person-conf", type=float, default=0.25)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    return run(parse_args(argv))


if __name__ == "__main__":
    raise SystemExit(main())
