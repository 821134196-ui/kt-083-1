"""加密工具 - 用于令牌等敏感数据的加密存储."""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet

from ..config import get_config


class EncryptionManager:
    """加密管理器，基于 Fernet (AES-128-CBC + HMAC-SHA256)."""

    def __init__(self, key_file: Optional[str] = None) -> None:
        config = get_config()
        self._key_file = Path(key_file or config.encryption.key_file)
        self._fernet: Optional[Fernet] = None

    def _ensure_key(self) -> bytes:
        """确保加密密钥存在，不存在则生成."""
        if self._key_file.exists():
            with open(self._key_file, "rb") as f:
                return f.read()

        self._key_file.parent.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        with open(self._key_file, "wb") as f:
            f.write(key)

        try:
            os.chmod(self._key_file, 0o600)
        except OSError:
            pass

        return key

    @property
    def fernet(self) -> Fernet:
        if self._fernet is None:
            key = self._ensure_key()
            self._fernet = Fernet(key)
        return self._fernet

    def encrypt(self, plaintext: str) -> str:
        """加密字符串."""
        if not plaintext:
            return ""
        token = self.fernet.encrypt(plaintext.encode("utf-8"))
        return token.decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """解密字符串."""
        if not ciphertext:
            return ""
        try:
            data = self.fernet.decrypt(ciphertext.encode("utf-8"))
            return data.decode("utf-8")
        except Exception:
            return ""

    def hash(self, value: str) -> str:
        """生成不可逆哈希（用于校验，不用于存储）."""
        return hashlib.sha256(value.encode("utf-8")).hexdigest()


_global_encryption_manager: Optional[EncryptionManager] = None


def get_encryption_manager() -> EncryptionManager:
    """获取全局加密管理器（单例）."""
    global _global_encryption_manager
    if _global_encryption_manager is None:
        _global_encryption_manager = EncryptionManager()
    return _global_encryption_manager
