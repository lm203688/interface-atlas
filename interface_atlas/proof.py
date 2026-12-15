"""Proof-carrying output：让每个结论可离线验证，而不是「相信服务器」.

动机
----
MCP / REST 返回的 JSON 目前只能证明「服务器当时这么算」，不能证明「这份结果
没有被篡改、对应的是哪一版内核与哪一版证据库」。Agent 生态最缺的不是更多
工具，而是**可验证的工具输出**。

本模块提供最小可用的证明层：
  * 规范化 JSON（RFC 8785 风格的排序键 + 紧凑分隔符）；
  * 内容哈希：payload / inputs / 证据库指纹；
  * 签名：默认 HMAC-SHA256（零依赖）；若安装 `cryptography` 且配置
    `INTERFACE_ATLAS_ED25519_SEED`（64 hex），自动升级为 Ed25519；
  * 离线 `verify()`：只依赖标准库（Ed25519 验证需 cryptography）。

边界：这不是 PKI、不是时间戳服务、不是法律证据；它只保证「同一 payload +
同一密钥 → 同一签名」，以及「payload 未被改动」。生产环境请自行托管密钥
并轮换。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import os
from datetime import datetime, timezone

DEFAULT_DEV_KEY = "dev-insecure-key-change-me"
ENV_HMAC_KEY = "INTERFACE_ATLAS_PROOF_KEY"
ENV_ED25519_SEED = "INTERFACE_ATLAS_ED25519_SEED"

BOUNDARY = (
    "内容哈希 + 可选签名，证明输出未被篡改并绑定内核/证据版本；"
    "不构成时间戳、法律证据或第三方审计。"
)


def _normalize_numbers(obj):
    """把 JSON 语义等价的数值归一：1.0 → 1、-0.0 → 0。

    证明要跨语言成立：JavaScript 等 JSON 解析器不区分 `1` 与 `1.0`，
    往返后会改变 Python 的 float 表示。JSON 本身也不区分二者，因此哈希
    不应区分，否则浏览器/其他客户端验签会误报「内容已被修改」。
    """
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return str(obj)
        if obj == 0.0:
            return 0
        if obj.is_integer():
            return int(obj)
        return obj
    if isinstance(obj, dict):
        return {str(k): _normalize_numbers(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_normalize_numbers(v) for v in obj]
    return obj


def canonical_json(obj) -> str:
    """确定性 JSON：排序键、紧凑分隔、UTF-8 原样、数值归一。"""
    return json.dumps(_normalize_numbers(obj), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), default=str)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_obj(obj) -> str:
    return sha256_text(canonical_json(obj))


def build_proof(
    payload,
    *,
    inputs=None,
    created_utc: str | None = None,
    parent_sha256: str | None = None,
    evidence_fingerprint: str | None = None,
) -> dict:
    """构造未签名的证明体（可先构造后签名）。"""
    from . import __version__

    return {
        "type": "interface-atlas-proof/v1",
        "alg": "sha256",
        "payload_sha256": sha256_obj(payload),
        "inputs_sha256": sha256_obj(inputs) if inputs is not None else None,
        "evidence_fingerprint": evidence_fingerprint,
        "library_version": __version__,
        "created_utc": created_utc or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "parent_sha256": parent_sha256,
        "boundary": BOUNDARY,
    }


def _hmac_key() -> str:
    return os.environ.get(ENV_HMAC_KEY, DEFAULT_DEV_KEY)


def _ed25519_seed() -> bytes | None:
    raw = os.environ.get(ENV_ED25519_SEED)
    if not raw:
        return None
    raw = raw.strip()
    if len(raw) != 64:
        raise ValueError(f"{ENV_ED25519_SEED} 须为 64 位 hex（32 字节种子）")
    try:
        return bytes.fromhex(raw)
    except ValueError as exc:
        raise ValueError(f"{ENV_ED25519_SEED} 不是合法 hex：{exc}") from exc


def sign(proof: dict) -> dict:
    """签名证明体。优先 Ed25519；否则 HMAC-SHA256。"""
    body = {k: v for k, v in proof.items() if k != "signature"}
    message = canonical_json(body).encode("utf-8")
    seed = _ed25519_seed()
    if seed is not None:
        try:
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        except ImportError as exc:  # pragma: no cover - 环境相关
            raise RuntimeError("配置了 Ed25519 种子但未安装 cryptography") from exc
        key = Ed25519PrivateKey.from_private_bytes(seed)
        sig = key.sign(message)
        pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        return {**body, "signature": {
            "alg": "ed25519", "value": sig.hex(), "public_key": pub.hex(),
            "secure": True,
        }}

    secret = _hmac_key().encode("utf-8")
    sig = hmac.new(secret, message, hashlib.sha256).hexdigest()
    return {**body, "signature": {
        "alg": "hmac-sha256",
        "value": sig,
        "key_id": sha256_bytes(secret)[:16],
        "secure": _hmac_key() != DEFAULT_DEV_KEY,
    }}


def verify(payload, proof: dict, *, check_payload: bool = True) -> dict:
    """离线验证证明体与 payload 是否匹配。

    返回 {ok, reason, payload_sha256, signed, secure}；不抛异常。
    """
    if not isinstance(proof, dict):
        return {"ok": False, "reason": "proof 必须为对象", "signed": False, "secure": False}
    sig = proof.get("signature")
    if not isinstance(sig, dict) or not sig.get("value"):
        return {"ok": False, "reason": "缺少签名", "signed": False, "secure": False}

    body = {k: v for k, v in proof.items() if k != "signature"}
    message = canonical_json(body).encode("utf-8")
    alg = sig.get("alg")
    try:
        if alg == "ed25519":
            from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
            pub = Ed25519PublicKey.from_public_bytes(bytes.fromhex(sig["public_key"]))
            pub.verify(bytes.fromhex(sig["value"]), message)
        elif alg == "hmac-sha256":
            secret = _hmac_key().encode("utf-8")
            expected = hmac.new(secret, message, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, sig["value"]):
                return {"ok": False, "reason": "HMAC 签名不匹配", "signed": True,
                        "secure": bool(sig.get("secure"))}
        else:
            return {"ok": False, "reason": f"未知签名算法 {alg}", "signed": True,
                    "secure": False}
    except Exception as exc:
        return {"ok": False, "reason": f"验签失败：{type(exc).__name__}: {exc}",
                "signed": True, "secure": False}

    if check_payload:
        actual = sha256_obj(payload)
        if actual != proof.get("payload_sha256"):
            return {"ok": False, "reason": "payload 哈希不匹配（内容已被修改）",
                    "payload_sha256": actual, "signed": True, "secure": bool(sig.get("secure"))}
    return {
        "ok": True,
        "reason": "签名与 payload 哈希均匹配",
        "payload_sha256": proof.get("payload_sha256"),
        "signed": True,
        "secure": bool(sig.get("secure")),
    }


def prove(payload, *, inputs=None, sign_output: bool = True) -> dict:
    """一步生成带证明与签名的输出。"""
    proof = build_proof(payload, inputs=inputs)
    return sign(proof) if sign_output else proof


def render(result: dict) -> str:
    if result.get("ok"):
        return (f"✓ 证明有效（{result.get('payload_sha256', '')[:16]}…，"
                f"secure={result.get('secure')}）")
    return f"✗ 证明无效：{result.get('reason')}"
