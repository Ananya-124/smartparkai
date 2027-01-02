import logging
import math
from collections.abc import Mapping

from app.services.ai.parking_spaces.types import SpaceStatus
from app.services.ai.parking_spaces.confidence import combined_confidence
from app.services.ai.parking_spaces.checkpoints import ParkingModelError

logger = logging.getLogger(__name__)

CLASS_LABELS = {0: "available", 1: "occupied"}
CLASS_NAMES = ["Empty", "Occupied"]
IMAGE_SIZE = 160
IMAGE_MEAN = (0.485, 0.456, 0.406)
IMAGE_STD = (0.229, 0.224, 0.225)


def classify_occupancy(detection_confidence, visual_label, visual_confidence, quality, vehicles, threshold):
    score = combined_confidence(detection_confidence, visual_confidence, quality)
    if score is None or score < threshold or visual_label not in ("available", "occupied"):
        return SpaceStatus.uncertain, score
    # A moving overlap is ambiguous even when the visual classifier is confident.
    if any(not vehicle.parked for vehicle in vehicles):
        return SpaceStatus.uncertain, score
    if visual_label == "available" and vehicles:
        return SpaceStatus.uncertain, score
    # Visual evidence can identify an occupied bay when a vehicle is occluded.
    return SpaceStatus(visual_label), score


class BayVisualClassifier:
    def __init__(self, config):
        checkpoint_path = config.path(config.classifier_path)
        if not checkpoint_path or not checkpoint_path.is_file():
            raise ParkingModelError("MobileNet occupancy classifier weights are unavailable.")
        try:
            import torch
            from torch import nn
            from torchvision.models import mobilenet_v3_large

            # weights_only avoids executing arbitrary checkpoint code. The
            # supplied artifact is a metadata dictionary plus a state dict.
            checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
            if not isinstance(checkpoint, Mapping):
                raise ValueError("checkpoint must be a dictionary")
            if checkpoint.get("class_names") != CLASS_NAMES:
                raise ValueError("unexpected class_names")
            if checkpoint.get("image_size") != IMAGE_SIZE:
                raise ValueError("unexpected image_size")
            epoch = checkpoint.get("epoch")
            best_f1 = checkpoint.get("best_f1")
            if not isinstance(epoch, int) or isinstance(epoch, bool) or epoch < 0:
                raise ValueError("invalid epoch metadata")
            if not isinstance(best_f1, (int, float)) or not math.isfinite(best_f1) or not 0 <= best_f1 <= 1:
                raise ValueError("invalid best_f1 metadata")
            state_dict = checkpoint.get("model")
            if not isinstance(state_dict, Mapping):
                raise ValueError("checkpoint model state dict is missing")

            model = mobilenet_v3_large(weights=None)
            model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, 2)
            model.load_state_dict(state_dict, strict=True)

            self.torch = torch
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
            self.model = model.to(self.device).eval()
            self.names = dict(CLASS_LABELS)
            self.crop_context = float(getattr(config, "classifier_crop_context", 0.1))
            self.mean = torch.tensor(IMAGE_MEAN, dtype=torch.float32, device=self.device).view(1, 3, 1, 1)
            self.std = torch.tensor(IMAGE_STD, dtype=torch.float32, device=self.device).view(1, 3, 1, 1)
            self._warned_inference = False
        except ParkingModelError:
            raise
        except Exception:
            # Keep local file paths and framework internals out of API errors.
            raise ParkingModelError("MobileNet occupancy classifier checkpoint is incompatible.") from None

    def classify(self, frame, box):
        try:
            import numpy as np
            from PIL import Image, ImageOps
            from app.services.ai.parking_spaces.segmentation import crop_bay

            if not isinstance(frame, np.ndarray) or frame.ndim != 3 or frame.shape[2] != 3:
                raise ValueError("frame must be a BGR image")
            if frame.shape[0] == 0 or frame.shape[1] == 0:
                raise ValueError("frame is empty")

            # Existing crop interface is retained, including its contextual
            # margin. PKLot segmented training crops may not contain this
            # context; configure classifier_crop_context=0 to disable it.
            rgb = Image.fromarray(frame[:, :, ::-1].copy(), mode="RGB")
            crop = crop_bay(rgb, box, context_ratio=self.crop_context)
            padded = ImageOps.pad(
                crop,
                (IMAGE_SIZE, IMAGE_SIZE),
                method=Image.Resampling.BILINEAR,
                color=(128, 128, 128),
                centering=(0.5, 0.5),
            )
            pixels = np.asarray(padded, dtype=np.float32) / 255.0
            tensor = self.torch.from_numpy(pixels.transpose(2, 0, 1).copy()).unsqueeze(0)
            tensor = tensor.to(self.device)
            tensor = (tensor - self.mean) / self.std

            with self.torch.inference_mode():
                logits = self.model(tensor)
                if not isinstance(logits, self.torch.Tensor) or tuple(logits.shape) != (1, 2):
                    raise ValueError("classifier returned invalid logits")
                if not bool(self.torch.isfinite(logits).all().item()):
                    raise ValueError("classifier returned non-finite logits")
                probabilities = self.torch.softmax(logits, dim=1)
                if not bool(self.torch.isfinite(probabilities).all().item()):
                    raise ValueError("classifier returned invalid probabilities")
                index = int(probabilities.argmax(dim=1).item())
                confidence = float(probabilities[0, index].item())
            if index not in CLASS_LABELS or not 0.0 <= confidence <= 1.0:
                raise ValueError("classifier returned an invalid class")
            return CLASS_LABELS[index], confidence
        except Exception:
            if not self._warned_inference:
                logger.warning("MobileNet occupancy inference failed; reporting uncertain.")
                self._warned_inference = True
            return None, None
