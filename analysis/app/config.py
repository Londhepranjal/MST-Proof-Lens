"""Configuration settings loaded from environment variables."""

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _parse_bool(value: str | None, default: bool) -> bool:
    """Parse boolean environment variable flags safely."""
    if value is None or not value.strip():
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    """Application runtime configuration."""

    openai_api_key: str
    openai_model: str
    max_file_size_bytes: int
    allowed_origins: list[str]
    allowed_origin_regex: str | None = None
    enable_convnext: bool = True
    convnext_model: str = "mmanikanta/ConvNeXT_AI_image_detector"
    enable_segformer: bool = True
    segformer_model: str = ""
    segformer_threshold: float = 0.58
    prooflens_rpc_url: str = ""
    prooflens_chain_id: int = 4646
    prooflens_contract: str = ""
    prooflens_deploy_block: int = 0
    prooflens_explorer: str = "https://mstscan.com"
    prooflens_nft_receiver: str = ""
    prooflens_private_key: str = ""
    supported_mime_types: tuple[str, ...] = (
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/gif",
    )


def is_openai_configured(settings: Settings) -> bool:
    """Return True when a non-placeholder OpenAI API key is set."""
    key = settings.openai_api_key.strip()
    return bool(key and not key.lower().startswith("sk-your-"))


def is_blockchain_read_configured(settings: Settings) -> bool:
    """Return True when RPC URL and contract address are configured for on-chain reads."""
    return bool(settings.prooflens_rpc_url.strip() and settings.prooflens_contract.strip())


def is_valid_private_key(value: str) -> bool:
    """Return True when value is a 64-hex-char EVM private key (with optional 0x prefix)."""
    cleaned = value.strip()
    if cleaned.startswith(("0x", "0X")):
        cleaned = cleaned[2:]
    return len(cleaned) == 64 and all(c in "0123456789abcdefABCDEF" for c in cleaned)


def is_blockchain_configured(settings: Settings) -> bool:
    """Return True when all ProofLensNFT minting environment variables are valid."""
    return bool(
        is_blockchain_read_configured(settings)
        and settings.prooflens_nft_receiver.strip()
        and is_valid_private_key(settings.prooflens_private_key)
    )


def get_settings() -> Settings:
    """Read current settings from environment variables."""
    load_dotenv(BASE_DIR / ".env", override=True)
    max_mb = int(os.getenv("MAX_FILE_SIZE_MB", "10"))
    raw_origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:3000")
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    origin_regex = os.getenv("ALLOWED_ORIGIN_REGEX", "").strip() or None
    threshold = float(os.getenv("SEGFORMER_THRESHOLD", "0.58"))
    return Settings(
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o").strip() or "gpt-4o",
        max_file_size_bytes=max_mb * 1024 * 1024,
        allowed_origins=origins or ["http://localhost:3000"],
        allowed_origin_regex=origin_regex,
        enable_convnext=_parse_bool(os.getenv("ENABLE_CONVNEXT"), default=True),
        convnext_model=os.getenv("CONVNEXT_MODEL", "mmanikanta/ConvNeXT_AI_image_detector").strip()
        or "mmanikanta/ConvNeXT_AI_image_detector",
        enable_segformer=_parse_bool(os.getenv("ENABLE_SEGFORMER"), default=True),
        segformer_model=os.getenv("SEGFORMER_MODEL", "").strip(),
        segformer_threshold=max(0.05, min(0.95, threshold)),
        prooflens_rpc_url=os.getenv("PROOFLENS_RPC_URL", "").strip(),
        prooflens_chain_id=int(os.getenv("PROOFLENS_CHAIN_ID", "4646") or "4646"),
        prooflens_contract=os.getenv("PROOFLENS_CONTRACT", "").strip(),
        prooflens_deploy_block=int(os.getenv("PROOFLENS_DEPLOY_BLOCK", "0") or "0"),
        prooflens_explorer=(
            os.getenv("PROOFLENS_EXPLORER", "https://mstscan.com").strip().rstrip("/")
            or "https://mstscan.com"
        ),
        prooflens_nft_receiver=os.getenv("PROOFLENS_NFT_RECEIVER", "").strip(),
        prooflens_private_key=os.getenv("PROOFLENS_PRIVATE_KEY", "").strip(),
    )
