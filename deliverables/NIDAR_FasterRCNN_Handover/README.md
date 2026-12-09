# NIDAR Faster R-CNN R50 FPN Training Handover

## Run and checkpoint

This handover contains artifacts from the completed run
`fasterrcnn_r50fpn_phase3_final1`. The selected model is
`checkpoint/best.pt`, selected by validation mAP@50–95. It is the checkpoint
from **epoch 34**. Training continued through **epoch 54** and stopped early
after 20 epochs without an improvement in the selection metric. Epoch 54 is
the stopping epoch, not the selected checkpoint epoch.

The run trained `torchvision.models.detection.fasterrcnn_resnet50_fpn` from
scratch, with no pretrained model or backbone weights. The model has
41,352,281 parameters. Class IDs are:

| ID | Class |
|---:|---|
| 0 | background |
| 1 | person |

## Training configuration

Values below are recorded in `run/run_manifest.json`:

- Training image size: **640**
- Batch size: **1**
- Maximum epochs: **100**; early-stopping patience: **20**
- Optimizer: SGD, learning rate **0.005**, momentum **0.9**, weight decay **0.0005**
- Schedule: 3-epoch linear warmup followed by cosine annealing; warmup start
  factor **1/3**, minimum learning rate **0.000005**
- Mixed precision: float16; initial GradScaler scale **8192**
- Gradient clipping norm: **10**; gradient accumulation: **1**
- Horizontal-flip probability: **0.5**
- Seed: **20261103**; deterministic mode enabled
- Training split: **599 images**, **10,153 person instances**
- Validation split: **129 images**, **2,156 person instances**
- Test split: **not accessed**

The manifest records Python 3.12.3, PyTorch 2.11.0+cu128, torchvision
0.26.0+cu128, CUDA runtime 12.8, and an NVIDIA GeForce RTX 3050 6GB Laptop
GPU as the training environment.

## Best-epoch validation results

These are the recorded results for epoch 34, from `run/run_summary.json`.
The operating confidence threshold was **0.25** and the operating IoU
threshold was **0.5**.

| Metric | Value |
|---|---:|
| Precision | 0.16046399226679556 |
| Recall | 0.3079777365491651 |
| mAP@50 | 0.1934616425781917 |
| mAP@50–95 | 0.059916066483648445 |
| Small-person recall | 0.29892367906066536 |
| Small-person ground-truth instances | 2,044 |
| Small-person matched instances | 611 |
| True positives | 664 |
| False positives | 3,474 |
| False negatives | 1,492 |
| Ground-truth instances | 2,156 |

Recorded AP by IoU threshold:

| IoU | AP |
|---:|---:|
| 0.50 | 0.1934616425781917 |
| 0.55 | 0.15401841727838536 |
| 0.60 | 0.12100336751425872 |
| 0.65 | 0.07818957608332784 |
| 0.70 | 0.034416187623522866 |
| 0.75 | 0.015433165142683863 |
| 0.80 | 0.002259279493580058 |
| 0.85 | 0.000298533268070631 |
| 0.90 | 0.00008049585446349514 |
| 0.95 | 0.0 |

`metrics/epoch_metrics.csv` and `metrics/epoch_metrics.jsonl` contain the
per-epoch training losses, validation metrics, and recorded runtime/training
diagnostics. The run summary records 10 skipped AMP optimizer updates.

### Metrics not recorded

No validation loss components, F1 score, confidence-threshold sweep,
confusion matrix, per-image evaluation results, AP by object size, or test-set
metrics are present in this run's supplied artifacts. The available small
person metric is recall only. These values are intentionally not inferred or
filled in here.

## Checkpoint format and loading

The checkpoint is a PyTorch ZIP-serialization checkpoint containing a
`model_state_dict`, rather than a TorchScript file or a serialized full model
object. Its recorded architecture is
`torchvision.models.detection.fasterrcnn_resnet50_fpn`.

The following is the intended reconstruction/loading sequence. **Runtime
loading has not yet been verified** in the current workspace:

```python
import torch
from torchvision.models.detection import fasterrcnn_resnet50_fpn

checkpoint = torch.load(
    "checkpoint/best.pt",
    map_location="cpu",
    weights_only=True,
)
model = fasterrcnn_resnet50_fpn(
    weights=None,
    weights_backbone=None,
    num_classes=2,
)
model.load_state_dict(checkpoint["model_state_dict"])
model.eval()
```

The checkpoint file's recorded size is **165,731,143 bytes** and its SHA-256
is:

`d641bd3ad431ba86a3c3561dfbd877491a500d3ec6994a1e71353da82aedfb21`

The archive passed ZIP CRC inspection and the copied checkpoint hash was
verified against the source. These checks do not substitute for a successful
PyTorch runtime load.

## Missing original training sources

The manifest references these original files, but they were not present in
the inspected workspace and are not recreated or included:

- `training/benchmark_preflight_20261103/protocol.yaml`
- `training/benchmark_preflight_20261103/optimizers.yaml`
- `training/benchmark_preflight_20261103/train_fasterrcnn_r50fpn_phase3.py`

The manifest contains the recorded training configuration and hashes for
those references; it does not replace the missing original files.

## Package contents

- `checkpoint/best.pt`
- `metrics/epoch_metrics.csv`
- `metrics/epoch_metrics.jsonl`
- `run/run_summary.json`
- `run/run_manifest.json`
- `run/prelaunch_audit.json`
- `logs/training_console.log`
- `logs/warnings.json`
- `README.md`

No datasets, raw images, virtual environments, diagnostic thread-stack dump,
or checkpoints from other runs are included.
