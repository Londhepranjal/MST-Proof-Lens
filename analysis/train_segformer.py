"""Fine-tune SegFormer for pixel-level AI-edited region segmentation."""

from __future__ import annotations

import argparse
from pathlib import Path
import random
from typing import Sequence

import numpy as np
from PIL import Image, ImageChops, ImageFilter, ImageOps
import torch
from torch import nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset
from transformers import AutoImageProcessor, SegformerForSemanticSegmentation

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
ID2LABEL = {0: "authentic", 1: "edited"}
LABEL2ID = {"authentic": 0, "edited": 1}


def compute_pair_edit_mask(
    real_img: Image.Image,
    ai_img: Image.Image,
    diff_threshold: float = 0.08,
) -> np.ndarray | None:
    """Compute a binary edit mask [H, W] from a pixel-aligned (real, ai) pair.

    Returns None if the two images do not appear pixel-aligned (e.g., different aspect/crop).
    """
    rw, rh = real_img.size
    aw, ah = ai_img.size
    aspect_diff = abs((rw / max(1, rh)) - (aw / max(1, ah)))
    if aspect_diff > 0.08:
        return None

    real_resized = real_img.convert("RGB").resize((aw, ah), Image.Resampling.BILINEAR)
    ai_rgb = ai_img.convert("RGB")
    diff_img = ImageChops.difference(real_resized, ai_rgb).filter(ImageFilter.BoxBlur(3))
    diff_arr = np.asarray(diff_img, dtype=np.float32).mean(axis=2) / 255.0

    # If >65% of pixels differ strongly, images are likely unrelated or unaligned crops.
    changed = diff_arr >= diff_threshold
    if float(changed.mean()) > 0.65:
        return None
    return changed.astype(np.uint8)


def _pair_key(path: Path) -> str:
    """Normalize filenames like 'real_rental_01.jpg' / 'ai_rental_01.jpg' -> 'rental_01'."""
    stem = path.stem.lower()
    for prefix in ("real_", "ai_"):
        if stem.startswith(prefix):
            return stem[len(prefix) :]
    return stem


def collect_segmentation_samples(dataset_dir: Path) -> list[tuple[Path, Path | None, Path | None, bool]]:
    """Collect (image_path, explicit_mask_path, paired_real_path, is_ai) tuples."""
    real_dir = dataset_dir / "real"
    ai_dir = dataset_dir / "ai"
    masks_dir = dataset_dir / "masks"

    real_by_key: dict[str, Path] = {}
    samples: list[tuple[Path, Path | None, Path | None, bool]] = []

    if real_dir.exists():
        for path in sorted(real_dir.rglob("*")):
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                real_by_key[_pair_key(path)] = path
                samples.append((path, None, None, False))

    if ai_dir.exists():
        for path in sorted(ai_dir.rglob("*")):
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                explicit_mask = masks_dir / f"{path.stem}.png"
                mask_path = explicit_mask if explicit_mask.exists() else None
                paired_real = real_by_key.get(_pair_key(path))
                samples.append((path, mask_path, paired_real, True))

    return samples


class TamperSegmentationDataset(Dataset):
    """Dataset returning SegFormer pixel_values and [H, W] binary edit masks."""

    def __init__(
        self,
        entries: Sequence[tuple[Path, np.ndarray]],
        processor,
        image_size: int = 512,
        augment: bool = False,
    ) -> None:
        self.entries = list(entries)
        self.processor = processor
        self.image_size = image_size
        self.augment = augment

    def __len__(self) -> int:
        return len(self.entries)

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        img_path, mask_arr = self.entries[idx]
        with Image.open(img_path) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGB")

        mask_img = Image.fromarray(mask_arr.astype("uint8"), mode="L")
        if self.augment and random.random() < 0.5:
            img = ImageOps.mirror(img)
            mask_img = ImageOps.mirror(mask_img)

        img_resized = img.resize((self.image_size, self.image_size), Image.Resampling.BILINEAR)
        mask_resized = mask_img.resize((self.image_size, self.image_size), Image.Resampling.NEAREST)

        encoded = self.processor(images=img_resized, return_tensors="pt")
        pixel_values = encoded["pixel_values"].squeeze(0)
        label_mask = torch.from_numpy((np.asarray(mask_resized) > 0).astype(np.int64))
        return pixel_values, label_mask


def _prepare_mask_entries(
    samples: Sequence[tuple[Path, Path | None, Path | None, bool]],
) -> list[tuple[Path, np.ndarray]]:
    """Build concrete binary masks for real images, masked AI images, and aligned pairs."""
    entries: list[tuple[Path, np.ndarray]] = []
    for img_path, mask_path, paired_real, is_ai in samples:
        with Image.open(img_path) as raw:
            ai_or_real_img = ImageOps.exif_transpose(raw).convert("RGB")
        w, h = ai_or_real_img.size

        if not is_ai:
            entries.append((img_path, np.zeros((h, w), dtype=np.uint8)))
            continue

        if mask_path is not None:
            with Image.open(mask_path) as m_raw:
                m_arr = (np.asarray(m_raw.convert("L").resize((w, h), Image.Resampling.NEAREST)) > 127).astype(np.uint8)
            entries.append((img_path, m_arr))
            continue

        if paired_real is not None:
            with Image.open(paired_real) as r_raw:
                real_img = ImageOps.exif_transpose(r_raw).convert("RGB")
            pair_mask = compute_pair_edit_mask(real_img, ai_or_real_img)
            if pair_mask is not None and pair_mask.any():
                entries.append((img_path, pair_mask))
                continue

        # Fallback for full-frame/unpaired AI images: mark full frame as AI-generated/edited.
        entries.append((img_path, np.ones((h, w), dtype=np.uint8)))
    return entries


def _soft_dice_loss(logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
    """Compute foreground Dice loss for edited-region recall without blowing up background."""
    probs = torch.softmax(logits, dim=1)[:, 1]
    targets_f = (targets == 1).float()
    has_fg = targets_f.sum(dim=(1, 2)) > 0
    if not has_fg.any():
        return logits.new_tensor(0.0)
    p_fg = probs[has_fg]
    t_fg = targets_f[has_fg]
    intersection = (p_fg * t_fg).sum(dim=(1, 2))
    union = p_fg.sum(dim=(1, 2)) + t_fg.sum(dim=(1, 2))
    dice = (2.0 * intersection + 1.0) / (union + 1.0)
    return (1.0 - dice).mean()


def train_segformer(
    dataset_dir: Path,
    output_dir: Path,
    base_model: str = "nvidia/segformer-b0-finetuned-ade-512-512",
    epochs: int = 14,
    batch_size: int = 2,
    lr: float = 7e-5,
    image_size: int = 512,
    seed: int = 42,
) -> dict[str, object]:
    """Fine-tune SegFormer for pixel-level edit localization and save checkpoint."""
    torch.manual_seed(seed)
    random.seed(seed)

    raw_samples = collect_segmentation_samples(dataset_dir)
    if not raw_samples:
        raise ValueError(f"No images found under '{dataset_dir}'.")

    entries = _prepare_mask_entries(raw_samples)
    processor = AutoImageProcessor.from_pretrained(base_model)
    model = SegformerForSemanticSegmentation.from_pretrained(
        base_model,
        num_labels=2,
        id2label=ID2LABEL,
        label2id=LABEL2ID,
        ignore_mismatched_sizes=True,
    )

    train_ds = TamperSegmentationDataset(entries, processor, image_size=image_size, augment=True)
    loader = DataLoader(train_ds, batch_size=min(batch_size, len(train_ds)), shuffle=True)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model.to(device)
    class_weights = torch.tensor([1.0, 1.55], dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=class_weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, epochs))

    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Training SegFormer on {device} | samples={len(entries)} | epochs={epochs}")

    final_loss = 0.0
    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        for pixel_values, masks in loader:
            pixel_values = pixel_values.to(device)
            masks = masks.to(device)
            optimizer.zero_grad()
            logits = model(pixel_values=pixel_values).logits
            upsampled = F.interpolate(logits, size=masks.shape[-2:], mode="bilinear", align_corners=False)
            loss = criterion(upsampled, masks) + 0.25 * _soft_dice_loss(upsampled, masks)
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item())

        scheduler.step()
        final_loss = running_loss / max(1, len(loader))
        print(f"Epoch {epoch}/{epochs} | loss={final_loss:.4f}")

    model.save_pretrained(output_dir)
    processor.save_pretrained(output_dir)
    print(f"Saved SegFormer model to {output_dir}")
    return {
        "samples": len(entries),
        "final_loss": round(final_loss, 4),
        "output_dir": str(output_dir),
    }


if __name__ == "__main__":
    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Fine-tune SegFormer on real/ai edit masks.")
    parser.add_argument("--dataset", type=Path, default=base_dir / "dataset")
    parser.add_argument("--output", type=Path, default=base_dir / "models" / "segformer-tampering")
    parser.add_argument("--base-model", type=str, default="nvidia/segformer-b0-finetuned-ade-512-512")
    parser.add_argument("--epochs", type=int, default=14)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--lr", type=float, default=7e-5)
    parser.add_argument("--image-size", type=int, default=512)
    args = parser.parse_args()

    train_segformer(
        dataset_dir=args.dataset,
        output_dir=args.output,
        base_model=args.base_model,
        epochs=args.epochs,
        batch_size=args.batch_size,
        lr=args.lr,
        image_size=args.image_size,
    )
