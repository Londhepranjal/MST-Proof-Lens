"""Fine-tune ConvNeXt on labeled real and AI images under analysis/dataset/{real,ai}."""

from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path
import random
from typing import Sequence

from PIL import Image, ImageOps
import torch
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import transforms
from transformers import AutoImageProcessor, AutoModelForImageClassification

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
ID2LABEL = {0: "FAKE", 1: "REAL"}
LABEL2ID = {"FAKE": 0, "REAL": 1}


def collect_labeled_samples(dataset_dir: Path) -> list[tuple[Path, int]]:
    """Scan dataset_dir/{ai,real} and return [(path, label_id)] pairs."""
    samples: list[tuple[Path, int]] = []
    for folder_name, label_id in (("ai", LABEL2ID["FAKE"]), ("real", LABEL2ID["REAL"])):
        folder = dataset_dir / folder_name
        if not folder.exists():
            continue
        for path in sorted(folder.rglob("*")):
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                samples.append((path, label_id))
    return samples


def _pair_key(path: Path) -> str:
    """Group twin images like 'real_rental_01.jpg' and 'ai_rental_01.jpg' under 'rental_01'."""
    stem = path.stem.lower()
    for prefix in ("real_", "ai_"):
        if stem.startswith(prefix):
            return stem[len(prefix) :]
    return stem


def stratified_split(
    samples: Sequence[tuple[Path, int]],
    val_ratio: float = 0.2,
    seed: int = 42,
) -> tuple[list[tuple[Path, int]], list[tuple[Path, int]]]:
    """Split samples into train and val while keeping paired scenes in the same split."""
    if val_ratio <= 0 or len(samples) <= 2:
        return list(samples), []

    rng = random.Random(seed)
    groups: dict[str, list[tuple[Path, int]]] = {}
    for item in samples:
        groups.setdefault(_pair_key(item[0]), []).append(item)

    group_list = list(groups.values())
    rng.shuffle(group_list)

    target_val = max(2, int(round(len(samples) * val_ratio)))
    val_items: list[tuple[Path, int]] = []
    train_items: list[tuple[Path, int]] = []

    # Prioritize groups containing both classes so val stays balanced without pair leakage.
    mixed_groups = [g for g in group_list if len({lbl for _, lbl in g}) > 1]
    single_groups = [g for g in group_list if len({lbl for _, lbl in g}) == 1]

    for grp in mixed_groups:
        if len(val_items) < target_val:
            val_items.extend(grp)
        else:
            train_items.extend(grp)

    for grp in single_groups:
        if len(val_items) < target_val:
            val_items.extend(grp)
        else:
            train_items.extend(grp)

    rng.shuffle(train_items)
    rng.shuffle(val_items)
    return train_items, val_items


def random_jpeg_recompress(img: Image.Image, p: float = 0.4) -> Image.Image:
    """Apply random JPEG recompression so training does not overfit to PNG/WebP headers."""
    if random.random() > p:
        return img
    buf = BytesIO()
    quality = random.randint(65, 95)
    img.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    with Image.open(buf) as recomp:
        return recomp.convert("RGB")


class LabeledImageDataset(Dataset):
    """PyTorch Dataset applying ConvNeXt image processor preprocessing."""

    def __init__(
        self,
        samples: Sequence[tuple[Path, int]],
        processor,
        augment: bool = False,
        image_size: int = 224,
    ) -> None:
        self.samples = list(samples)
        self.processor = processor
        self.augment = augment
        self.aug_transform = transforms.Compose(
            [
                transforms.RandomResizedCrop(image_size, scale=(0.45, 0.95)),
                transforms.RandomHorizontalFlip(),
            ]
        )

    def __len__(self) -> int:
        return len(self.samples)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, int]:
        path, label = self.samples[idx]
        with Image.open(path) as raw_img:
            img = ImageOps.exif_transpose(raw_img).convert("RGB")

        if self.augment:
            img = random_jpeg_recompress(img)
            img = self.aug_transform(img)

        encoded = self.processor(images=img, return_tensors="pt")
        pixel_values = encoded["pixel_values"].squeeze(0)
        return pixel_values, label


def _freeze_early_stages(model: nn.Module) -> None:
    """Freeze stem and early ConvNeXt stages so low-level texture filters stay intact."""
    convnext = getattr(model, "convnext", None)
    if convnext is None:
        return
    embeddings = getattr(convnext, "embeddings", None)
    if embeddings is not None:
        for param in embeddings.parameters():
            param.requires_grad = False
    encoder = getattr(convnext, "encoder", None)
    stages = getattr(encoder, "stages", None) if encoder is not None else None
    if stages is not None:
        for stage in list(stages)[:2]:
            for param in stage.parameters():
                param.requires_grad = False


def evaluate_model(
    model: nn.Module,
    loader: DataLoader,
    criterion: nn.Module,
    device: torch.device,
) -> tuple[float, float, int, int]:
    """Compute accuracy and loss over a DataLoader."""
    model.eval()
    correct = 0
    total = 0
    total_loss = 0.0
    with torch.no_grad():
        for pixel_values, labels in loader:
            pixel_values = pixel_values.to(device)
            labels = labels.to(device)
            logits = model(pixel_values=pixel_values).logits
            loss = criterion(logits, labels)
            total_loss += float(loss.item()) * labels.size(0)
            preds = logits.argmax(dim=-1)
            correct += int((preds == labels).sum().item())
            total += labels.size(0)
    return (correct / max(1, total)), (total_loss / max(1, total)), correct, total


def train_convnext(
    dataset_dir: Path,
    output_dir: Path,
    base_model: str = "mmanikanta/ConvNeXT_AI_image_detector",
    epochs: int = 12,
    batch_size: int = 4,
    lr: float = 6e-5,
    val_ratio: float = 0.2,
    seed: int = 42,
) -> dict[str, object]:
    """Fine-tune ConvNeXt on labeled real/ai images and save the best checkpoint."""
    torch.manual_seed(seed)
    samples = collect_labeled_samples(dataset_dir)
    ai_count = sum(1 for _, y in samples if y == LABEL2ID["FAKE"])
    real_count = sum(1 for _, y in samples if y == LABEL2ID["REAL"])

    if ai_count == 0 or real_count == 0:
        raise ValueError(
            f"Both 'ai' and 'real' folders need images under '{dataset_dir}' "
            f"(found ai={ai_count}, real={real_count})."
        )

    train_samples, val_samples = stratified_split(samples, val_ratio=val_ratio, seed=seed)
    if not val_samples:
        val_samples = list(train_samples)

    processor = AutoImageProcessor.from_pretrained(base_model)
    model = AutoModelForImageClassification.from_pretrained(
        base_model,
        num_labels=2,
        id2label=ID2LABEL,
        label2id=LABEL2ID,
        ignore_mismatched_sizes=True,
    )
    _freeze_early_stages(model)

    image_size = getattr(model.config, "image_size", 224) or 224
    train_ds = LabeledImageDataset(train_samples, processor, augment=True, image_size=image_size)
    val_ds = LabeledImageDataset(val_samples, processor, augment=False, image_size=image_size)

    train_loader = DataLoader(train_ds, batch_size=min(batch_size, len(train_ds)), shuffle=True)
    val_loader = DataLoader(val_ds, batch_size=min(batch_size, len(val_ds)))

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)

    train_ai = max(1, sum(1 for _, y in train_samples if y == LABEL2ID["FAKE"]))
    train_real = max(1, sum(1 for _, y in train_samples if y == LABEL2ID["REAL"]))
    total_train = train_ai + train_real
    class_weights = torch.tensor(
        [total_train / (2.0 * train_ai), total_train / (2.0 * train_real)],
        dtype=torch.float32,
        device=device,
    )
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable_params, lr=lr, weight_decay=0.05)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs))

    best_score: tuple[float, float] = (-1.0, float("-inf"))
    best_val_acc = 0.0
    warmup_epochs = min(3, epochs)
    output_dir.mkdir(parents=True, exist_ok=True)

    print(
        f"Training ConvNeXt on {device} | total={len(samples)} "
        f"(ai={ai_count}, real={real_count}) | train={len(train_samples)}, val={len(val_samples)}"
    )

    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        for pixel_values, labels in train_loader:
            pixel_values = pixel_values.to(device)
            labels = labels.to(device)
            optimizer.zero_grad()
            logits = model(pixel_values=pixel_values).logits
            loss = criterion(logits, labels)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item())

        scheduler.step()
        val_acc, val_loss, val_correct, val_total = evaluate_model(model, val_loader, criterion, device)
        avg_loss = running_loss / max(1, len(train_loader))
        print(
            f"Epoch {epoch}/{epochs} | loss={avg_loss:.4f} | "
            f"val_loss={val_loss:.4f} | val_acc={val_acc:.2%} ({val_correct}/{val_total})"
        )

        # Save after warmup so Epoch 1 does not lock in an undertrained checkpoint.
        candidate_score = (val_acc, -val_loss)
        if epoch >= warmup_epochs and candidate_score >= best_score:
            best_score = candidate_score
            best_val_acc = val_acc
            model.save_pretrained(output_dir)
            processor.save_pretrained(output_dir)

    print(f"Saved best ConvNeXt model (val_acc={best_val_acc:.2%}) to {output_dir}")
    return {
        "total_samples": len(samples),
        "ai_samples": ai_count,
        "real_samples": real_count,
        "train_samples": len(train_samples),
        "val_samples": len(val_samples),
        "best_val_acc": round(best_val_acc, 4),
        "output_dir": str(output_dir),
    }


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Fine-tune ConvNeXt on labeled real/ai images.")
    parser.add_argument("--dataset", type=Path, default=base_dir / "dataset")
    parser.add_argument("--output", type=Path, default=base_dir / "models" / "convnext-custom")
    parser.add_argument("--base-model", type=str, default="mmanikanta/ConvNeXT_AI_image_detector")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--lr", type=float, default=6e-5)
    parser.add_argument("--val-ratio", type=float, default=0.2)
    args = parser.parse_args()

    train_convnext(
        dataset_dir=args.dataset,
        output_dir=args.output,
        base_model=args.base_model,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        val_ratio=args.val_ratio,
    )
