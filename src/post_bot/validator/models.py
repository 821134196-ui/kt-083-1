"""内容校验结果."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class ValidationIssue:
    """单个校验问题."""
    level: str
    category: str
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    position: int | None = None
    word: str | None = None


@dataclass
class ValidationResult:
    """内容校验结果."""
    is_valid: bool
    issues: List[ValidationIssue] = field(default_factory=list)
    replaced_content: str | None = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def has_errors(self) -> bool:
        return any(i.level == "error" for i in self.issues)

    @property
    def has_warnings(self) -> bool:
        return any(i.level == "warning" for i in self.issues)

    @property
    def errors(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> List[ValidationIssue]:
        return [i for i in self.issues if i.level == "warning"]

    def add_issue(
        self,
        level: str,
        category: str,
        message: str,
        **kwargs: Any,
    ) -> None:
        self.issues.append(
            ValidationIssue(level=level, category=category, message=message, **kwargs)
        )
        if level == "error":
            self.is_valid = False
