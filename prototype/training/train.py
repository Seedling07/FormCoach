"""Fine-tune YOLO26-pose on a FormCoach dataset.

This is the offline training entry point. Run it on a GPU machine; the mobile
app only consumes the exported model.

Example:
  python -m prototype.training.train \
    --data datasets/form-coach/data.yaml \
    --model yolo26n-pose.pt \
    --epochs 100 --imgsz 640 --batch 32 \
    --project runs/form-coach --name n-pose-v1
"""

from __future__ import annotations

import argparse


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--model", default="yolo26n-pose.pt")
    ap.add_argument("--epochs", type=int, default=100)
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--freeze", type=int, default=10)
    ap.add_argument("--project", default="runs/form-coach")
    ap.add_argument("--name", default="n-pose-v1")
    ap.add_argument("--device", default="")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--export", default="", help="optional: onnx / coreml / litert")
    args = ap.parse_args()

    from ultralytics import YOLO

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        freeze=args.freeze,
        project=args.project,
        name=args.name,
        device=args.device or None,
        workers=args.workers,
        pretrained=True,
        optimizer="MuSGD",
        patience=30,
        close_mosaic=10,
        seed=0,
    )
    if args.export:
        best = f"{args.project}/{args.name}/weights/best.pt"
        YOLO(best).export(format=args.export, imgsz=args.imgsz)
        print(f"exported {args.export} from {best}")


if __name__ == "__main__":
    main()
