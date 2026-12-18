"""On-chain ProofLensNFT minting and verification service using Web3."""

from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import threading

from app.config import (
    BASE_DIR,
    Settings,
    is_blockchain_configured,
    is_blockchain_read_configured,
)
from app.schemas import BlockchainProofReport, CombinedScoreReport

VERDICT_LABELS = {0: "Not AI Modified", 1: "AI Modified"}
SCORE_BAND_LABELS = {
    0: "0-20% AI",
    1: "20-40% AI",
    2: "40-60% AI",
    3: "60-80% AI",
    4: "80-100% AI",
}

_MINT_LOCK = threading.Lock()


def hash_image(image_bytes: bytes) -> str:
    """Return 0x-prefixed SHA-256 hash of raw file bytes."""
    return "0x" + hashlib.sha256(image_bytes).hexdigest()


def _percent_from_prob(prob: float | None) -> int:
    if prob is None:
        return 0
    return max(0, min(100, int(round(float(prob) * 100.0))))


def _level_from_percent(pct: int) -> int:
    if pct < 40:
        return 0
    if pct < 60:
        return 1
    return 2


def encode_onchain_codes(
    is_ai: bool,
    breakdown: CombinedScoreReport,
) -> dict[str, int | str]:
    """Map detector scores into ProofLensNFT Solidity enum integers (0-based)."""
    verdict_code = 1 if is_ai else 0
    combined_pct = _percent_from_prob(breakdown.combined_ai_probability)
    score_band_code = min(combined_pct // 20, 4)

    comp_map = {c.name: c.ai_probability for c in breakdown.components}
    openai_code = _level_from_percent(_percent_from_prob(comp_map.get("OpenAI Vision")))
    convnext_code = _level_from_percent(_percent_from_prob(comp_map.get("ConvNeXt")))
    segformer_code = _level_from_percent(_percent_from_prob(comp_map.get("SegFormer")))

    return {
        "verdict_code": verdict_code,
        "verdict_label": VERDICT_LABELS[verdict_code],
        "score_band_code": score_band_code,
        "score_band_label": SCORE_BAND_LABELS[score_band_code],
        "openai_level_code": openai_code,
        "convnext_level_code": convnext_code,
        "segformer_level_code": segformer_code,
    }


@lru_cache(maxsize=1)
def _load_contract_abi() -> list[dict]:
    abi_path = BASE_DIR / "blockchain" / "ProofLensNFT.json"
    raw = json.loads(abi_path.read_text(encoding="utf-8"))
    return raw["abi"] if isinstance(raw, dict) and "abi" in raw else raw


@lru_cache(maxsize=1)
def _load_approved_images() -> dict[str, dict[str, str]]:
    images_path = BASE_DIR / "blockchain" / "images.json"
    if not images_path.exists():
        return {}
    raw = json.loads(images_path.read_text(encoding="utf-8"))
    return {str(k).lower(): v for k, v in raw.items()}


def _build_verify_url(explorer: str, contract_address: str, token_id: int) -> str:
    return f"{explorer.rstrip('/')}/token/{contract_address}/instance/{token_id}"


def _build_tx_url(explorer: str, tx_hash: str) -> str:
    normalized = tx_hash if tx_hash.startswith("0x") else f"0x{tx_hash}"
    return f"{explorer.rstrip('/')}/tx/{normalized}"


def _get_web3_contract(settings: Settings):
    from web3 import Web3

    w3 = Web3(Web3.HTTPProvider(settings.prooflens_rpc_url, request_kwargs={"timeout": 20}))
    checksum_addr = Web3.to_checksum_address(settings.prooflens_contract)
    contract = w3.eth.contract(address=checksum_addr, abi=_load_contract_abi())
    return w3, contract, checksum_addr


def _find_mint_tx_hash(contract, token_id: int, deploy_block: int) -> str | None:
    try:
        logs = contract.events.ImageMinted().get_logs(
            from_block=max(0, deploy_block),
            argument_filters={"tokenId": token_id},
        )
        if logs:
            tx_h = logs[0].get("transactionHash")
            return tx_h.hex() if hasattr(tx_h, "hex") else str(tx_h)
    except Exception:
        return None
    return None


def _read_existing_proof(
    contract,
    contract_address: str,
    image_hash: str,
    hash_bytes: bytes,
    approved: bool,
    codes: dict[str, int | str],
    settings: Settings,
) -> BlockchainProofReport | None:
    token_id = int(contract.functions.tokenIdOf(hash_bytes).call())
    if token_id == 0:
        return None

    readable = contract.functions.getReadableResult(token_id).call()
    record = contract.functions.getImage(token_id).call()
    tx_hash = _find_mint_tx_hash(contract, token_id, settings.prooflens_deploy_block)
    if tx_hash and not tx_hash.startswith("0x"):
        tx_hash = f"0x{tx_hash}"

    return BlockchainProofReport(
        status="already_minted",
        image_hash=image_hash,
        approved=approved,
        token_id=str(token_id),
        contract_address=contract_address,
        verdict_code=int(record[1]),
        verdict_label=str(readable[0]),
        score_band_code=int(record[2]),
        score_band_label=str(readable[1]),
        openai_level_code=int(record[3]),
        convnext_level_code=int(record[4]),
        segformer_level_code=int(record[5]),
        tx_hash=tx_hash,
        tx_url=_build_tx_url(settings.prooflens_explorer, tx_hash) if tx_hash else None,
        verify_url=_build_verify_url(settings.prooflens_explorer, contract_address, token_id),
        image_url=str(record[6]),
        message="Existing on-chain ProofLens NFT found for this image.",
    )


def mint_or_get_proof(
    image_bytes: bytes,
    is_ai: bool,
    breakdown: CombinedScoreReport,
    settings: Settings,
) -> BlockchainProofReport:
    """Return existing ProofLens NFT or mint once for approved images."""
    image_hash = hash_image(image_bytes)
    codes = encode_onchain_codes(is_ai, breakdown)
    approved_images = _load_approved_images()
    approved_entry = approved_images.get(image_hash.lower())
    approved = approved_entry is not None
    hash_bytes = bytes.fromhex(image_hash[2:])

    if not is_blockchain_read_configured(settings):
        return BlockchainProofReport(
            status="not_configured",
            image_hash=image_hash,
            approved=approved,
            image_url=approved_entry["url"] if approved_entry else None,
            **codes,
            message="Blockchain RPC URL or contract address is not configured.",
        )

    try:
        w3, contract, contract_address = _get_web3_contract(settings)
        existing = _read_existing_proof(
            contract,
            contract_address,
            image_hash,
            hash_bytes,
            approved,
            codes,
            settings,
        )
        if existing is not None:
            return existing

        if not approved_entry:
            return BlockchainProofReport(
                status="not_approved",
                image_hash=image_hash,
                approved=False,
                contract_address=contract_address,
                **codes,
                message="User-uploaded image is not in the approved ProofLens mint list.",
            )

        if not is_blockchain_configured(settings):
            return BlockchainProofReport(
                status="not_configured",
                image_hash=image_hash,
                approved=True,
                contract_address=contract_address,
                image_url=approved_entry["url"],
                **codes,
                message=(
                    "PROOFLENS_NFT_RECEIVER or valid 64-hex PROOFLENS_PRIVATE_KEY is missing in analysis/.env."
                ),
            )

        with _MINT_LOCK:
            existing_locked = _read_existing_proof(
                contract,
                contract_address,
                image_hash,
                hash_bytes,
                True,
                codes,
                settings,
            )
            if existing_locked is not None:
                return existing_locked

            from web3 import Web3

            account = w3.eth.account.from_key(settings.prooflens_private_key)
            receiver = Web3.to_checksum_address(settings.prooflens_nft_receiver)
            fn_call = contract.functions.mint(
                receiver,
                hash_bytes,
                int(codes["verdict_code"]),
                int(codes["score_band_code"]),
                int(codes["openai_level_code"]),
                int(codes["convnext_level_code"]),
                int(codes["segformer_level_code"]),
                approved_entry["url"],
            )

            tx_params = {
                "from": account.address,
                "chainId": settings.prooflens_chain_id,
                "nonce": w3.eth.get_transaction_count(account.address, "pending"),
                "gasPrice": w3.eth.gas_price,
            }
            try:
                estimated = fn_call.estimate_gas({"from": account.address})
                tx_params["gas"] = max(250_000, int(estimated * 1.25))
            except Exception:
                tx_params["gas"] = 550_000

            tx = fn_call.build_transaction(tx_params)
            signed = account.sign_transaction(tx)
            sent_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
            receipt = w3.eth.wait_for_transaction_receipt(sent_hash, timeout=120)

            tx_hash_hex = sent_hash.hex()
            if not tx_hash_hex.startswith("0x"):
                tx_hash_hex = f"0x{tx_hash_hex}"

            if int(receipt.get("status", 0)) != 1:
                return BlockchainProofReport(
                    status="error",
                    image_hash=image_hash,
                    approved=True,
                    contract_address=contract_address,
                    tx_hash=tx_hash_hex,
                    tx_url=_build_tx_url(settings.prooflens_explorer, tx_hash_hex),
                    image_url=approved_entry["url"],
                    **codes,
                    message="On-chain mint transaction reverted.",
                )

            token_id = int(contract.functions.tokenIdOf(hash_bytes).call())
            return BlockchainProofReport(
                status="minted",
                image_hash=image_hash,
                approved=True,
                token_id=str(token_id) if token_id > 0 else None,
                contract_address=contract_address,
                tx_hash=tx_hash_hex,
                tx_url=_build_tx_url(settings.prooflens_explorer, tx_hash_hex),
                verify_url=(
                    _build_verify_url(settings.prooflens_explorer, contract_address, token_id)
                    if token_id > 0
                    else None
                ),
                image_url=approved_entry["url"],
                **codes,
                message="Minted new ProofLens NFT on MST Blockchain.",
            )
    except Exception as exc:
        return BlockchainProofReport(
            status="error",
            image_hash=image_hash,
            approved=approved,
            contract_address=settings.prooflens_contract or None,
            image_url=approved_entry["url"] if approved_entry else None,
            **codes,
            message=f"Blockchain proof failed: {exc}",
        )
