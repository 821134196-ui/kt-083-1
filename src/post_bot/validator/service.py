"""内容校验服务 - 敏感词、平台规则、素材校验、占位符处理."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..models.database import get_session
from ..models.entities import SensitiveWord, ValidationRule
from ..models.enums import MaterialType
from ..platforms.registry import get_global_registry
from .models import ValidationResult


class ContentValidator:
    """内容校验服务."""

    PLACEHOLDER_PATTERN = re.compile(r"\{\{(\w+)\}\}")

    DEFAULT_SENSITIVE_WORDS = [
        ("违禁词1", "illegal", 3),
        ("违禁词2", "illegal", 3),
        ("广告", "promotion", 1),
    ]

    DEFAULT_IMAGE_MAX_SIZE = (5000, 5000)
    DEFAULT_IMAGE_MIN_SIZE = (100, 100)
    DEFAULT_VIDEO_MAX_DURATION = 300
    DEFAULT_VIDEO_MAX_SIZE_MB = 500

    def __init__(self) -> None:
        self._sensitive_words_cache: Optional[List[Tuple[str, str, int]]] = None
        self._rules_cache: Optional[Dict[str, List[Dict[str, Any]]]] = None

    def _load_sensitive_words(self) -> List[Tuple[str, str, int]]:
        if self._sensitive_words_cache is not None:
            return self._sensitive_words_cache

        with get_session() as session:
            rows = (
                session.query(SensitiveWord)
                .filter(SensitiveWord.enabled == True)
                .all()
            )
            if rows:
                self._sensitive_words_cache = [
                    (w.word, w.category, w.severity) for w in rows
                ]
            else:
                self._sensitive_words_cache = list(self.DEFAULT_SENSITIVE_WORDS)

        return self._sensitive_words_cache

    def _load_platform_rules(self, platform: str) -> List[Dict[str, Any]]:
        if self._rules_cache is None:
            self._rules_cache = {}
        if platform in self._rules_cache:
            return self._rules_cache[platform]

        with get_session() as session:
            rows = (
                session.query(ValidationRule)
                .filter(
                    ValidationRule.platform == platform,
                    ValidationRule.enabled == True,
                )
                .all()
            )
            self._rules_cache[platform] = [
                {
                    "rule_type": r.rule_type,
                    "rule_config": r.rule_config,
                    "description": r.description,
                }
                for r in rows
            ]
        return self._rules_cache[platform]

    def check_sensitive_words(self, text: str) -> List[Tuple[str, str, int, int]]:
        """检查敏感词.

        Returns:
            List of (word, category, severity, position)
        """
        if not text:
            return []
        results = []
        for word, category, severity in self._load_sensitive_words():
            pos = 0
            while True:
                idx = text.find(word, pos)
                if idx == -1:
                    break
                results.append((word, category, severity, idx))
                pos = idx + len(word)
        return results

    def check_placeholders(
        self, text: str, available_vars: Optional[Dict[str, Any]] = None
    ) -> Tuple[List[str], Dict[str, str]]:
        """检查占位符.

        Returns:
            (missing_placeholders, found_placeholders_with_values)
        """
        if not text:
            return [], {}
        found = self.PLACEHOLDER_PATTERN.findall(text)
        available_vars = available_vars or {}
        missing = [p for p in found if p not in available_vars]
        values = {p: str(available_vars[p]) for p in found if p in available_vars}
        return missing, values

    def replace_placeholders(
        self, text: str, variables: Dict[str, Any]
    ) -> str:
        """替换文本中的占位符."""
        if not text:
            return text

        def _replace(match: re.Match) -> str:
            key = match.group(1)
            return str(variables.get(key, match.group(0)))

        return self.PLACEHOLDER_PATTERN.sub(_replace, text)

    def check_media_file(
        self,
        file_path: str,
        material_type: str,
        platform: Optional[str] = None,
    ) -> ValidationResult:
        """校验媒体文件."""
        result = ValidationResult(is_valid=True)
        path = Path(file_path)

        if not path.exists():
            result.add_issue(
                level="error",
                category="media",
                message=f"文件不存在: {file_path}",
            )
            return result

        file_size_mb = path.stat().st_size / (1024 * 1024)

        if material_type == MaterialType.IMAGE.value:
            try:
                from PIL import Image
                with Image.open(path) as img:
                    width, height = img.size
                    max_w, max_h = self.DEFAULT_IMAGE_MAX_SIZE
                    min_w, min_h = self.DEFAULT_IMAGE_MIN_SIZE
                    if width > max_w or height > max_h:
                        result.add_issue(
                            level="warning",
                            category="media",
                            message=f"图片尺寸过大: {width}x{height}，建议不超过 {max_w}x{max_h}",
                        )
                    if width < min_w or height < min_h:
                        result.add_issue(
                            level="warning",
                            category="media",
                            message=f"图片尺寸过小: {width}x{height}，建议不低于 {min_w}x{min_h}",
                        )
            except ImportError:
                pass
            except Exception as e:
                result.add_issue(
                    level="warning",
                    category="media",
                    message=f"无法读取图片信息: {e}",
                )

            if file_size_mb > 20:
                result.add_issue(
                    level="warning",
                    category="media",
                    message=f"图片文件过大: {file_size_mb:.1f}MB，建议不超过 20MB",
                )

        elif material_type == MaterialType.VIDEO.value:
            if file_size_mb > self.DEFAULT_VIDEO_MAX_SIZE_MB:
                result.add_issue(
                    level="warning",
                    category="media",
                    message=f"视频文件过大: {file_size_mb:.1f}MB，建议不超过 {self.DEFAULT_VIDEO_MAX_SIZE_MB}MB",
                )

        return result

    def validate_content(
        self,
        content: str,
        title: Optional[str] = None,
        platform: Optional[str] = None,
        placeholders: Optional[Dict[str, Any]] = None,
        media_files: Optional[List[Dict[str, Any]]] = None,
        auto_fix: bool = False,
    ) -> ValidationResult:
        """综合校验内容.

        Args:
            content: 正文内容
            title: 标题（可选）
            platform: 目标平台（可选，用于平台特定规则）
            placeholders: 可用占位符变量
            media_files: 媒体文件列表 [{path, type}]
            auto_fix: 是否自动修复（如替换占位符、敏感词替换为 ***）

        Returns:
            ValidationResult
        """
        result = ValidationResult(is_valid=True)

        full_text = f"{title or ''}\n{content}"

        sensitive_matches = self.check_sensitive_words(full_text)
        for word, category, severity, pos in sensitive_matches:
            level = "error" if severity >= 2 else "warning"
            result.add_issue(
                level=level,
                category="sensitive_word",
                message=f"检测到敏感词: '{word}'（分类: {category}, 严重度: {severity}）",
                position=pos,
                word=word,
                details={"category": category, "severity": severity},
            )

        missing_placeholders, _ = self.check_placeholders(full_text, placeholders)
        for ph in missing_placeholders:
            result.add_issue(
                level="warning",
                category="placeholder",
                message=f"占位符未提供值: '{{{{{ph}}}}}'",
                word=ph,
            )

        if platform:
            registry = get_global_registry()
            adapter = registry.get(platform)
            if adapter:
                info = adapter.get_platform_info()
                if len(content) > info.max_content_length:
                    result.add_issue(
                        level="error",
                        category="platform_rule",
                        message=f"内容长度 {len(content)} 超过平台 {platform} 限制 {info.max_content_length}",
                        details={
                            "actual": len(content),
                            "limit": info.max_content_length,
                        },
                    )
                if title and len(title) > info.max_title_length:
                    result.add_issue(
                        level="error",
                        category="platform_rule",
                        message=f"标题长度 {len(title)} 超过平台 {platform} 限制 {info.max_title_length}",
                        details={
                            "actual": len(title),
                            "limit": info.max_title_length,
                        },
                    )

            platform_rules = self._load_platform_rules(platform)
            for rule in platform_rules:
                if rule["rule_type"] == "regex":
                    pattern = rule["rule_config"].get("pattern", "")
                    should_match = rule["rule_config"].get("should_match", True)
                    try:
                        regex = re.compile(pattern)
                        matches = bool(regex.search(full_text))
                        if matches != should_match:
                            result.add_issue(
                                level=rule["rule_config"].get("level", "warning"),
                                category="platform_rule",
                                message=rule.get("description") or f"不符合平台规则: {pattern}",
                                details={"rule": rule},
                            )
                    except re.error:
                        pass

        if media_files:
            for mf in media_files:
                media_result = self.check_media_file(
                    mf.get("path", ""),
                    mf.get("type", "file"),
                    platform=platform,
                )
                for issue in media_result.issues:
                    result.issues.append(issue)
                    if issue.level == "error":
                        result.is_valid = False

        if auto_fix:
            fixed_content = content
            fixed_title = title

            if placeholders:
                fixed_content = self.replace_placeholders(fixed_content, placeholders)
                if fixed_title:
                    fixed_title = self.replace_placeholders(fixed_title, placeholders)

            for word, _, severity, _ in sensitive_matches:
                if severity >= 1:
                    replacement = "*" * len(word)
                    fixed_content = fixed_content.replace(word, replacement)
                    if fixed_title:
                        fixed_title = fixed_title.replace(word, replacement)

            if fixed_title:
                result.replaced_content = f"{fixed_title}\n{fixed_content}"
            else:
                result.replaced_content = fixed_content

        return result

    def add_sensitive_word(
        self, word: str, category: str = "general", severity: int = 1
    ) -> None:
        """添加敏感词."""
        with get_session() as session:
            existing = (
                session.query(SensitiveWord)
                .filter(SensitiveWord.word == word)
                .first()
            )
            if existing:
                existing.category = category
                existing.severity = severity
                existing.enabled = True
            else:
                session.add(
                    SensitiveWord(
                        word=word, category=category, severity=severity, enabled=True
                    )
                )
        self._sensitive_words_cache = None

    def invalidate_cache(self) -> None:
        """清除缓存."""
        self._sensitive_words_cache = None
        self._rules_cache = None
