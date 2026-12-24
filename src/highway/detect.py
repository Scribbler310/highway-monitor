"""D-FINE detector (Apache 2.0), limited to the classes that matter on a road."""

import numpy as np
import supervision as sv
import torch
from transformers import AutoModelForObjectDetection

KEEP = {"person", "bicycle", "car", "motorcycle", "motorbike", "bus", "truck", "dog", "horse", "cow"}


class Detector:
    def __init__(self, path: str = "models/dfine-small-coco", threshold: float = 0.35, size: int = 640):
        self.dev = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.float16 if self.dev == "cuda" else torch.float32
        self.model = AutoModelForObjectDetection.from_pretrained(path, dtype=self.dtype).to(self.dev).eval()
        self.names = self.model.config.id2label
        self.keep = torch.tensor([i for i, n in self.names.items() if n in KEEP], device=self.dev)
        self.threshold, self.size = threshold, size

    @torch.inference_mode()
    def __call__(self, images: list[np.ndarray]) -> list[sv.Detections]:
        batch = [
            torch.nn.functional.interpolate(
                torch.from_numpy(i).to(self.dev).permute(2, 0, 1)[None].to(self.dtype) / 255,
                size=(self.size, self.size),
                mode="bilinear",
                align_corners=False,
            )
            for i in images
        ]
        out = self.model(pixel_values=torch.cat(batch))
        # Best road class per query, so one vehicle cannot come back as both car and truck.
        score, idx = out.logits.float().sigmoid()[..., self.keep].max(-1)
        result = []
        for img, s, k, box in zip(images, score, idx, out.pred_boxes.float(), strict=True):
            m = s > self.threshold
            h, w = img.shape[:2]
            cx, cy, bw, bh = box[m].unbind(-1)
            xyxy = torch.stack([(cx - bw / 2) * w, (cy - bh / 2) * h, (cx + bw / 2) * w, (cy + bh / 2) * h], -1)
            result.append(
                sv.Detections(
                    xyxy=xyxy.cpu().numpy(), confidence=s[m].cpu().numpy(), class_id=self.keep[k[m]].cpu().numpy()
                )
            )
        return result
