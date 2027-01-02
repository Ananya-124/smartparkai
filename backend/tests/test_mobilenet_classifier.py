from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from app.services.ai.parking_spaces.checkpoints import ParkingModelError
from app.services.ai.parking_spaces.classification import BayVisualClassifier


@pytest.fixture(scope="module")
def classifier_config(tmp_path_factory):
    torch = pytest.importorskip("torch")
    torchvision = pytest.importorskip("torchvision")
    from torch import nn

    model = torchvision.models.mobilenet_v3_large(weights=None)
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, 2)
    path = tmp_path_factory.mktemp("mobilenet") / "checkpoint.pt"
    torch.save({
        "epoch": 1,
        "model": model.state_dict(),
        "best_f1": 0.9996,
        "class_names": ["Empty", "Occupied"],
        "image_size": 160,
    }, path)
    return SimpleNamespace(path=lambda value: Path(value), classifier_path=path,
                           classifier_crop_context=0.1)


@pytest.fixture(scope="module")
def classifier(classifier_config):
    return BayVisualClassifier(classifier_config)


def test_loads_mobile_checkpoint_strictly_and_exposes_app_labels(classifier):
    assert classifier.names == {0: "available", 1: "occupied"}
    assert not classifier.model.training
    assert classifier.model.classifier[-1].out_features == 2


def test_rgb_padding_size_and_normalization(classifier, monkeypatch):
    torch = pytest.importorskip("torch")
    captured = {}

    class CaptureModel:
        def __call__(self, batch):
            captured["batch"] = batch.detach().cpu()
            return torch.tensor([[0.0, 2.0]], dtype=torch.float32, device=batch.device)

    monkeypatch.setattr(classifier, "model", CaptureModel())
    # OpenCV BGR: blue=10, green=20, red=30. The crop is 2:1, so ImageOps.pad
    # adds neutral bars above and below; its center samples the original RGB.
    frame = np.zeros((20, 40, 3), dtype=np.uint8)
    frame[:, :] = (10, 20, 30)
    label, confidence = classifier.classify(frame, (0, 0, 1, 1))

    tensor = captured["batch"]
    assert tuple(tensor.shape) == (1, 3, 160, 160)
    expected_rgb = torch.tensor([30, 20, 10], dtype=torch.float32) / 255.0
    expected = (expected_rgb - torch.tensor([.485, .456, .406])) / torch.tensor([.229, .224, .225])
    assert torch.allclose(tensor[0, :, 80, 80], expected, atol=1e-5)
    padding_rgb = torch.tensor([128, 128, 128], dtype=torch.float32) / 255.0
    expected_padding = (padding_rgb - torch.tensor([.485, .456, .406])) / torch.tensor([.229, .224, .225])
    assert torch.allclose(tensor[0, :, 5, 80], expected_padding, atol=1e-5)
    assert label == "occupied"
    assert confidence == pytest.approx(float(torch.softmax(torch.tensor([[0.0, 2.0]]), 1)[0, 1]))


def test_empty_maps_to_available(classifier, monkeypatch):
    torch = pytest.importorskip("torch")

    class EmptyModel:
        def __call__(self, batch):
            return torch.tensor([[2.0, 0.0]], device=batch.device)

    monkeypatch.setattr(classifier, "model", EmptyModel())
    label, confidence = classifier.classify(np.zeros((24, 32, 3), dtype=np.uint8), (.1, .1, .9, .9))
    assert label == "available"
    assert confidence == pytest.approx(float(torch.softmax(torch.tensor([[2.0, 0.0]]), 1)[0, 0]))


@pytest.mark.parametrize("output", [
    "nan",
    "wrong_shape",
])
def test_invalid_model_outputs_return_unknown(classifier, monkeypatch, output):
    torch = pytest.importorskip("torch")

    class InvalidModel:
        def __call__(self, batch):
            if output == "nan":
                return torch.tensor([[float("nan"), 0.0]], device=batch.device)
            return torch.tensor([[1.0]], device=batch.device)

    monkeypatch.setattr(classifier, "model", InvalidModel())
    label, confidence = classifier.classify(np.zeros((20, 20, 3), dtype=np.uint8), (.1, .1, .9, .9))
    assert (label, confidence) == (None, None)


def test_invalid_crop_returns_unknown(classifier):
    label, confidence = classifier.classify(np.zeros((20, 20, 3), dtype=np.uint8), (.8, .8, .2, .2))
    assert (label, confidence) == (None, None)


def test_missing_or_incompatible_checkpoint_is_rejected(classifier_config, tmp_path):
    missing = SimpleNamespace(path=lambda value: Path(value), classifier_path=tmp_path / "missing.pt")
    with pytest.raises(ParkingModelError, match="unavailable"):
        BayVisualClassifier(missing)

    torch = pytest.importorskip("torch")
    broken_path = tmp_path / "wrong-classes.pt"
    torch.save({"model": {}, "class_names": ["car", "truck"], "image_size": 160}, broken_path)
    broken = SimpleNamespace(path=lambda value: Path(value), classifier_path=broken_path)
    with pytest.raises(ParkingModelError, match="incompatible"):
        BayVisualClassifier(broken)


def test_crop_context_is_configurable_without_changing_old_callers():
    from PIL import Image
    from app.services.ai.parking_spaces.segmentation import crop_bay

    image = Image.new("RGB", (100, 100), "white")
    old_style = crop_bay(image, (.2, .2, .4, .4))
    no_context = crop_bay(image, (.2, .2, .4, .4), context_ratio=0)
    assert old_style.size == (24, 24)
    assert no_context.size == (20, 20)


def test_classifier_checkpoint_configuration_defaults_to_mobile_net():
    from app.services.ai.parking_spaces.config import SpaceSettings

    settings = SpaceSettings()
    assert settings.classifier_path == "models/mobilenetv3_pklot_best.pt"
    assert settings.classifier_crop_context == .1


def test_cpu_inference_is_supported(classifier_config, monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    cpu_classifier = BayVisualClassifier(classifier_config)
    assert cpu_classifier.device.type == "cpu"
    label, confidence = cpu_classifier.classify(np.zeros((32, 32, 3), dtype=np.uint8), (.1, .1, .9, .9))
    assert label in ("available", "occupied")
    assert 0 <= confidence <= 1


def test_live_and_recorded_factories_use_the_shared_classifier(monkeypatch):
    from app.services.ai.parking_spaces import pipeline as pipeline_module
    from app.services import recorded_video

    settings = SimpleNamespace(classifier_path="models/mobilenetv3_pklot_best.pt", model_path="segment.pt",
                               match_iou=.55, stable_samples=1, occupancy_threshold=.75,
                               association_coverage=.25, classifier_crop_context=.1,
                               path=lambda value: Path(value))
    classifier_marker = object()
    detector_marker = SimpleNamespace(detect=lambda frame: [])
    monkeypatch.setattr(pipeline_module, "space_settings", lambda: settings)
    monkeypatch.setattr(pipeline_module, "ParkingSpaceDetector", lambda _: detector_marker)
    monkeypatch.setattr(pipeline_module, "BayVisualClassifier", lambda _: classifier_marker)
    live_pipeline = pipeline_module.create_pipeline()
    assert live_pipeline.classifier is classifier_marker

    monkeypatch.setattr(recorded_video, "space_settings", lambda: settings)
    monkeypatch.setattr(recorded_video, "ParkingSpaceDetector", lambda _: detector_marker)
    monkeypatch.setattr(recorded_video, "BayVisualClassifier", lambda _: classifier_marker)
    pool = recorded_video.ModelPool()
    recorded_pipeline = pool.pipeline()
    assert recorded_pipeline.classifier is classifier_marker


def test_real_production_checkpoint_loads_when_present():
    path = Path(__file__).resolve().parents[1] / "models" / "mobilenetv3_pklot_best.pt"
    if not path.is_file():
        pytest.skip("Production checkpoint is not included in this checkout")
    config = SimpleNamespace(path=lambda value: Path(value), classifier_path=path,
                             classifier_crop_context=0.1)
    model = BayVisualClassifier(config)
    assert model.names == {0: "available", 1: "occupied"}
    label, confidence = model.classify(np.zeros((32, 48, 3), dtype=np.uint8), (.1, .1, .9, .9))
    assert label in ("available", "occupied")
    assert 0 <= confidence <= 1


def test_reference_summary_is_independent_of_classifier_loading(monkeypatch):
    from app.services import pklot_demo_reference
    from app.services.ai.parking_spaces import classification

    def fail(_):
        raise AssertionError("Ground-truth reference must not load an AI classifier")

    monkeypatch.setattr(classification, "BayVisualClassifier", fail)
    assert pklot_demo_reference.demo_summary()["frame_count"] == 10
