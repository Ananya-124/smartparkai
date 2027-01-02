# SmartPark overhead vehicle detector

`prepare_frames.py` extracts a deterministic, one-frame-per-second review set from local recordings, skipping byte-identical copies. It does not create labels and must not be treated as a training dataset until every image is annotated or explicitly reviewed as empty.

## Prepare review images

From the repository root:

```powershell
.ackend\venv\Scripts\python.exe backend\training\vehicle_detection\prepare_frames.py
```

Frames and a manifest are written to the git-ignored folder `backend/training_data/vehicle_detection/unlabeled_frames`. Source recordings are not moved or modified. The manifest groups frames by source recording hash so splits can keep each recording together.

## Labeling requirements

Import the images into CVAT (or another box annotation tool) and create exactly these labels in this order: `car`, `motorcycle`, `bus`, `truck`. Draw a tight box around each visible vehicle. Include partially visible vehicles only when the vehicle identity is clear; ignore reflections and ambiguous objects. Review every pre-existing model suggestion manually if using one. Never convert PKLot parking-bay polygons into vehicle boxes.

Export as Ultralytics YOLO Detection, then split the labeled images by source recording/camera/date into `images/{train,val,test}` and matching `labels/{train,val,test}`. Keep all frames from a recording group in one split. Empty label files are valid only after a human has confirmed the frame contains no target vehicles. The dataset must have a nonempty validation and test split before training.

Use `data.yaml.example` as the starting point for `data.yaml`. YOLO detection labels are one row per object:

```text
class_id x_center y_center width height
```

All four geometry values must be normalized to `[0, 1]` against the image dimensions. Class IDs are `0=car`, `1=motorcycle`, `2=bus`, `3=truck`.

## Train and evaluate on a Colab T4

Upload the labeled dataset to Drive and mount it in Colab. Install `ultralytics` and use the pretrained COCO detector as the starting point:

```python
!pip install -q "ultralytics>=8.3,<9"
from ultralytics import YOLO

model = YOLO("yolo11n.pt")
model.train(data="/content/smartpark-vehicles/data.yaml",
            imgsz=960, batch=8, epochs=100, patience=15,
            device=0, project="/content/runs/detect",
            name="smartpark-overhead-vehicles", seed=42)
```

Validate on the held-out test split and preserve the report:

```python
best = YOLO("/content/runs/detect/smartpark-overhead-vehicles/weights/best.pt")
metrics = best.val(data="/content/smartpark-vehicles/data.yaml",
                   split="test", imgsz=960, batch=8, device=0,
                   project="/content/runs/detect",
                   name="smartpark-overhead-vehicles-test")
print(metrics.results_dict)
```

Inspect per-class precision, recall, confusion matrix, and annotated test predictions. Compare false positives and missed vehicles on the same unseen recordings used for the current model. Test tiled inference only after the ordinary held-out evaluation; merge overlapping tile predictions and re-check class errors before using it in SmartPark.

## Current readiness

The repository currently has COCO pretrained weights and unlabeled local recordings, but no verified vehicle bounding-box labels. The PKLot dataset here labels parking bays and occupancy, not vehicle boxes. Local PyTorch is CPU-only. Training therefore must wait until the local frames are manually labeled and a Colab GPU session is available. Do not train against automatic predictions as if they were ground truth.
