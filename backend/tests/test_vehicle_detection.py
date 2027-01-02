import sys
from types import SimpleNamespace

from app.services.ai.config import AISettings
from app.services.ai.detector import VehicleDetector


class Tensor:
    def __init__(self, values):
        self.values = values

    def cpu(self):
        return self

    def tolist(self):
        return self.values


class Boxes:
    def __init__(self, coords=(), scores=(), classes=(), ids=None):
        self.xyxy = Tensor(list(coords))
        self.conf = Tensor(list(scores))
        self.cls = Tensor(list(classes))
        self.id = None if ids is None else Tensor(list(ids))

    def __len__(self):
        return len(self.xyxy.values)


def test_vehicle_detector_filters_to_requested_coco_classes(tmp_path, monkeypatch):
    weights = tmp_path / "yolo11n.pt"
    weights.touch()
    calls = []
    boxes = Boxes([(1, 2, 30, 40), (5, 6, 20, 25)], [.91, .82], [2, 5], [7, 8])

    class Model:
        names = {0: "person", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

        def track(self, frame, **kwargs):
            calls.append(kwargs)
            return [SimpleNamespace(boxes=boxes)]

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda path: Model()))
    detector = VehicleDetector(AISettings(model_path=str(weights)))
    found = detector.track(object())

    assert detector.classes == [2, 3, 5, 7]
    assert calls[0]["classes"] == [2, 3, 5, 7]
    assert [item.vehicle_class for item in found] == ["car", "bus"]
    assert found[0].confidence == .91 and found[0].box == (1, 2, 30, 40)


def test_vehicle_detector_returns_empty_result_without_fabrication(tmp_path, monkeypatch):
    weights = tmp_path / "yolo11n.pt"
    weights.touch()

    class Model:
        names = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

        def track(self, frame, **kwargs):
            return [SimpleNamespace(boxes=Boxes())]

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda path: Model()))
    detector = VehicleDetector(AISettings(model_path=str(weights)))

    assert detector.track(object()) == []


def test_recording_detector_can_use_an_isolated_confidence(tmp_path, monkeypatch):
    weights = tmp_path / "yolo11n.pt"
    weights.touch()

    class Model:
        names = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}

        def track(self, frame, **kwargs):
            assert kwargs["conf"] == .05
            return [SimpleNamespace(boxes=Boxes())]

    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=lambda path: Model()))
    detector = VehicleDetector(AISettings(model_path=str(weights)), confidence=.05)

    assert detector.confidence == .05
    assert detector.track(object()) == []
