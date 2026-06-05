"""集成测试 - 验证核心模块协同工作."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _setup_test_env(monkeypatch):
    """为测试设置临时数据目录."""
    tmpdir = tempfile.mkdtemp()
    monkeypatch.setenv("POST_BOT_DATA_DIR", tmpdir)
    monkeypatch.setenv(
        "POST_BOT_DATABASE__URL",
        f"sqlite:///{tmpdir}/test.db",
    )
    monkeypatch.setenv("POST_BOT_ENCRYPTION__KEY_FILE", f"{tmpdir}/.encryption_key")
    monkeypatch.setenv("POST_BOT_LOGGING__FILE", "")
    yield


class TestConfig:
    def test_load_default_config(self):
        from post_bot.config import get_config
        from post_bot.config.loader import reload_config

        reload_config()
        config = get_config()
        assert config.scheduler.max_concurrent_publishes >= 1
        assert config.retry.max_attempts >= 1
        assert config.database.url.startswith("sqlite")

    def test_env_override(self, monkeypatch):
        from post_bot.config.loader import reload_config
        from post_bot.config import get_config

        monkeypatch.setenv("POST_BOT_SCHEDULER__MAX_CONCURRENT_PUBLISHES", "5")
        reload_config()
        config = get_config()
        assert config.scheduler.max_concurrent_publishes == 5


class TestDatabase:
    def test_init_db(self):
        from post_bot.models.database import init_db, reset_db, get_session
        from post_bot.models.entities import Content

        reset_db()
        init_db()

        with get_session() as session:
            content = Content(title="test", content="test content")
            session.add(content)
            session.flush()
            assert content.id is not None


class TestContentService:
    def test_create_and_get_content(self):
        from post_bot.models.database import reset_db
        from post_bot.content.service import ContentService
        from post_bot.content.dto import ContentCreate

        reset_db()
        service = ContentService()

        data = ContentCreate(
            title="测试标题",
            content="这是测试内容，包含一些文字。",
            summary="摘要",
            tags=["标签1", "标签2"],
        )
        created = service.create_content(data)
        assert created.id > 0
        assert created.title == "测试标题"
        assert created.status == "draft"
        assert len(created.tags) == 2

        fetched = service.get_content(created.id)
        assert fetched is not None
        assert fetched.title == created.title

    def test_list_and_update_content(self):
        from post_bot.models.database import reset_db
        from post_bot.content.service import ContentService
        from post_bot.content.dto import ContentCreate, ContentUpdate

        reset_db()
        service = ContentService()

        for i in range(3):
            service.create_content(
                ContentCreate(title=f"标题{i}", content=f"内容{i}")
            )

        contents = service.list_contents(limit=10)
        assert len(contents) == 3

        updated = service.update_content(
            contents[0].id,
            ContentUpdate(title="新标题", status="ready"),
        )
        assert updated is not None
        assert updated.title == "新标题"
        assert updated.status == "ready"

    def test_delete_content(self):
        from post_bot.models.database import reset_db
        from post_bot.content.service import ContentService
        from post_bot.content.dto import ContentCreate

        reset_db()
        service = ContentService()
        created = service.create_content(ContentCreate(title="t", content="c"))

        assert service.delete_content(created.id) is True
        assert service.get_content(created.id) is None


class TestPlatformRegistry:
    def test_registered_platforms(self):
        from post_bot.platforms import get_global_registry

        registry = get_global_registry()
        platforms = registry.list_platforms()
        assert "weibo" in platforms
        assert "wechat" in platforms
        assert "xiaohongshu" in platforms
        assert "x" in platforms

    def test_get_adapter(self):
        from post_bot.platforms import get_global_registry

        registry = get_global_registry()
        adapter = registry.get("weibo")
        assert adapter is not None
        info = adapter.get_platform_info()
        assert info.name == "weibo"
        assert info.max_content_length > 0


class TestAdapterContentAdaptation:
    def test_weibo_adaptation(self):
        from post_bot.platforms import get_global_registry

        registry = get_global_registry()
        adapter = registry.get("weibo")

        result = adapter.adapt_content(
            title="不需要的标题",
            content="这是一条微博内容",
            tags=["话题1", "话题2"],
        )
        assert "#话题1#" in result.content
        assert "#话题2#" in result.content
        assert result.title is None

    def test_x_adaptation_short(self):
        from post_bot.platforms import get_global_registry

        registry = get_global_registry()
        adapter = registry.get("x")

        result = adapter.adapt_content(
            title="",
            content="Hello Twitter",
            tags=["test"],
        )
        assert len(result.content) <= adapter.get_platform_info().max_content_length
        assert "#test" in result.content

    def test_content_validation(self):
        from post_bot.platforms import get_global_registry
        from post_bot.platforms.models import PlatformContent

        registry = get_global_registry()
        adapter = registry.get("x")

        valid = PlatformContent(content="short", tags=[])
        ok, _ = adapter.validate_content(valid)
        assert ok is True


class TestBackoffStrategy:
    def test_exponential_backoff(self):
        from post_bot.publisher.backoff import BackoffStrategy
        from post_bot.config.models import RetryConfig

        config = RetryConfig(
            max_attempts=5,
            initial_delay_seconds=1.0,
            max_delay_seconds=60.0,
            backoff_multiplier=2.0,
            jitter=False,
        )
        strategy = BackoffStrategy(config)

        r0 = strategy.calculate(0)
        assert r0.should_retry is True
        assert abs(r0.delay_seconds - 1.0) < 0.1

        r1 = strategy.calculate(1)
        assert abs(r1.delay_seconds - 2.0) < 0.1

        r3 = strategy.calculate(3)
        assert abs(r3.delay_seconds - 8.0) < 0.1

        r_final = strategy.calculate(5)
        assert r_final.should_retry is False


class TestContentValidator:
    def test_sensitive_words(self):
        from post_bot.validator.service import ContentValidator

        validator = ContentValidator()
        validator.invalidate_cache()
        validator.add_sensitive_word("测试敏感词", category="test", severity=2)

        matches = validator.check_sensitive_words("这里有测试敏感词出现")
        assert len(matches) == 1
        assert matches[0][0] == "测试敏感词"

    def test_placeholders(self):
        from post_bot.validator.service import ContentValidator

        validator = ContentValidator()
        missing, values = validator.check_placeholders(
            "Hello {{name}}, your score is {{score}}",
            {"name": "Alice"},
        )
        assert missing == ["score"]
        assert values == {"name": "Alice"}

        replaced = validator.replace_placeholders(
            "Hello {{name}}",
            {"name": "World"},
        )
        assert replaced == "Hello World"

    def test_full_validation(self):
        from post_bot.validator.service import ContentValidator

        validator = ContentValidator()
        validator.add_sensitive_word("违禁内容", severity=3)

        result = validator.validate_content(
            content="正常内容",
            title="正常标题",
            platform="wechat",
            placeholders={},
        )
        assert result.is_valid is True

        bad_result = validator.validate_content(
            content="包含违禁内容的文字",
            title="",
        )
        assert bad_result.is_valid is False
        assert any(i.category == "sensitive_word" for i in bad_result.issues)


class TestTokenService:
    def test_store_and_get_token(self):
        from post_bot.models.database import reset_db
        from post_bot.auth.token_service import TokenService

        reset_db()
        service = TokenService()

        expires = datetime.now() + timedelta(hours=1)
        service.store_token(
            platform="weibo",
            account_id="test_account",
            access_token="secret_token_123",
            refresh_token="refresh_token_456",
            expires_at=expires,
            account_name="测试账号",
        )

        token = service.get_access_token("weibo", "test_account")
        assert token == "secret_token_123"

        tokens = service.list_tokens(platform="weibo")
        assert len(tokens) == 1
        assert tokens[0]["account_name"] == "测试账号"

    def test_revoke_token(self):
        from post_bot.models.database import reset_db
        from post_bot.auth.token_service import TokenService

        reset_db()
        service = TokenService()
        service.store_token(
            platform="x",
            account_id="acc",
            access_token="tok",
        )
        assert service.revoke_token("x", "acc") is True
        assert service.get_access_token("x", "acc") is None


class TestAnalyticsService:
    def test_best_time_analysis_structure(self):
        from post_bot.analytics.service import AnalyticsService

        service = AnalyticsService()
        result = service.get_best_time_analysis(days=7)
        assert "analysis_period_days" in result
        assert "platforms" in result
