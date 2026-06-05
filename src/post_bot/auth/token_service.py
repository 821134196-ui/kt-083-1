"""令牌管理服务 - 存储、获取、刷新平台访问令牌."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from ..models.database import get_session
from ..models.entities import PlatformToken
from ..models.enums import TokenStatus
from ..platforms.registry import get_global_registry
from .encryption import get_encryption_manager


class TokenService:
    """令牌管理服务."""

    def __init__(self) -> None:
        self._encryption = get_encryption_manager()

    def store_token(
        self,
        platform: str,
        account_id: str,
        access_token: str,
        refresh_token: Optional[str] = None,
        expires_at: Optional[datetime] = None,
        account_name: Optional[str] = None,
        scopes: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> PlatformToken:
        """存储或更新平台令牌.

        若该平台 + 账号已存在，则更新；否则创建新记录.
        """
        encrypted_access = self._encryption.encrypt(access_token)
        encrypted_refresh = (
            self._encryption.encrypt(refresh_token) if refresh_token else None
        )

        with get_session() as session:
            existing = (
                session.query(PlatformToken)
                .filter(
                    PlatformToken.platform == platform,
                    PlatformToken.account_id == account_id,
                )
                .first()
            )

            if existing:
                existing.access_token_encrypted = encrypted_access
                existing.refresh_token_encrypted = encrypted_refresh
                existing.expires_at = expires_at
                existing.account_name = account_name or existing.account_name
                existing.scopes = scopes or existing.scopes
                existing.extra_data = metadata or existing.extra_data
                existing.status = TokenStatus.ACTIVE
                existing.last_refreshed_at = datetime.now()
                token = existing
            else:
                token = PlatformToken(
                    platform=platform,
                    account_id=account_id,
                    account_name=account_name,
                    access_token_encrypted=encrypted_access,
                    refresh_token_encrypted=encrypted_refresh,
                    status=TokenStatus.ACTIVE,
                    expires_at=expires_at,
                    scopes=scopes or [],
                    extra_data=metadata or {},
                    last_refreshed_at=datetime.now(),
                )
                session.add(token)

            session.flush()
            session.refresh(token)
            return token

    def get_access_token(self, platform: str, account_id: str) -> Optional[str]:
        """获取解密后的访问令牌.

        若令牌过期且有刷新令牌，会尝试自动刷新.
        """
        with get_session() as session:
            token = (
                session.query(PlatformToken)
                .filter(
                    PlatformToken.platform == platform,
                    PlatformToken.account_id == account_id,
                )
                .first()
            )

        if not token:
            return None

        if token.status in (TokenStatus.REVOKED, TokenStatus.EXPIRED):
            if self._try_refresh_token(token):
                return self.get_access_token(platform, account_id)
            return None

        decrypted = self._encryption.decrypt(token.access_token_encrypted)

        if token.expires_at and token.expires_at < datetime.now():
            if self._try_refresh_token(token):
                return self.get_access_token(platform, account_id)
            with get_session() as session:
                t = session.get(PlatformToken, token.id)
                if t:
                    t.status = TokenStatus.EXPIRED
            return None

        return decrypted or None

    def _try_refresh_token(self, token: PlatformToken) -> bool:
        """尝试刷新令牌."""
        if not token.refresh_token_encrypted:
            return False

        refresh_token = self._encryption.decrypt(token.refresh_token_encrypted)
        if not refresh_token:
            return False

        registry = get_global_registry()
        adapter = registry.get(token.platform)
        if not adapter:
            return False

        result = adapter.refresh_token(refresh_token)
        if not result:
            return False

        new_access = result.get("access_token")
        new_refresh = result.get("refresh_token", refresh_token)
        expires_in = result.get("expires_in")
        expires_at = None
        if expires_in:
            expires_at = datetime.now() + timedelta(seconds=int(expires_in))
        elif result.get("expires_at"):
            expires_at = result["expires_at"]

        if new_access:
            self.store_token(
                platform=token.platform,
                account_id=token.account_id,
                access_token=new_access,
                refresh_token=new_refresh,
                expires_at=expires_at,
                account_name=token.account_name,
                scopes=token.scopes,
                metadata=token.extra_data,
            )
            return True

        return False

    def list_tokens(
        self, platform: Optional[str] = None, include_revoked: bool = False
    ) -> List[Dict[str, Any]]:
        """列出所有令牌（不含敏感内容）."""
        with get_session() as session:
            query = session.query(PlatformToken)
            if platform:
                query = query.filter(PlatformToken.platform == platform)
            if not include_revoked:
                query = query.filter(PlatformToken.status != TokenStatus.REVOKED)
            tokens = query.all()

        return [
            {
                "id": t.id,
                "platform": t.platform,
                "account_id": t.account_id,
                "account_name": t.account_name,
                "status": t.status.value,
                "expires_at": t.expires_at,
                "scopes": t.scopes,
                "created_at": t.created_at,
                "last_refreshed_at": t.last_refreshed_at,
            }
            for t in tokens
        ]

    def revoke_token(self, platform: str, account_id: str) -> bool:
        """吊销令牌."""
        with get_session() as session:
            token = (
                session.query(PlatformToken)
                .filter(
                    PlatformToken.platform == platform,
                    PlatformToken.account_id == account_id,
                )
                .first()
            )
            if not token:
                return False
            token.status = TokenStatus.REVOKED
            return True

    def delete_token(self, platform: str, account_id: str) -> bool:
        """删除令牌."""
        with get_session() as session:
            token = (
                session.query(PlatformToken)
                .filter(
                    PlatformToken.platform == platform,
                    PlatformToken.account_id == account_id,
                )
                .first()
            )
            if not token:
                return False
            session.delete(token)
            return True

    def check_token_validity(self, platform: str, account_id: str) -> bool:
        """检查令牌是否有效（不解密）."""
        with get_session() as session:
            token = (
                session.query(PlatformToken)
                .filter(
                    PlatformToken.platform == platform,
                    PlatformToken.account_id == account_id,
                )
                .first()
            )

        if not token:
            return False
        if token.status != TokenStatus.ACTIVE:
            return False
        if token.expires_at and token.expires_at < datetime.now():
            return False
        return True
