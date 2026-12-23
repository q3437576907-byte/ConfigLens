"""Local-only patterns that return locations and labels, never secret values."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

from configlens.plugins.api import PluginContext, PluginFeature


@dataclass(frozen=True)
class Finding:
    line: int
    rule: str
    value: str = "<redacted>"


_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS access key", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("Private key header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("Bearer token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]{12,}")),
    (
        "Credential assignment",
        re.compile(
            r"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)"
            r"\s*[:=]\s*(['\"]?)([^\s,;#'\"]{8,})"
        ),
    ),
)


def scan_text(text: str) -> list[Finding]:
    """Find likely secret locations; returned values are always the redaction marker."""
    findings: list[Finding] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        for rule, pattern in _PATTERNS:
            if pattern.search(line):
                findings.append(Finding(line=line_number, rule=rule))
    return findings


class SecretScannerPlugin:
    """Find likely secret locations without returning matched text."""

    def __init__(self, manifest: Mapping[str, Any]) -> None:
        self._manifest = dict(manifest)

    def initialize(self, context: PluginContext) -> None:
        self._context = context

    def info(self) -> Mapping[str, Any]:
        return dict(self._manifest)

    def register_features(self) -> list[PluginFeature]:
        return [
            PluginFeature(
                "scan",
                "Scan current configuration",
                "Find likely credential assignments and return line numbers only.",
                "config.read",
                {
                    "type": "object",
                    "properties": {"text": {"type": "string"}},
                    "required": ["text"],
                    "additionalProperties": False,
                },
            )
        ]

    def execute(self, feature_id: str, arguments: Mapping[str, Any], context: PluginContext) -> dict[str, Any]:
        context.require("config.read")
        if feature_id != "scan":
            raise ValueError("Unknown Secret Scanner feature")
        findings = scan_text(arguments["text"])
        return {
            "findings": [{"line": finding.line, "rule": finding.rule, "value": "<redacted>"} for finding in findings]
        }


def create_plugin(manifest: Mapping[str, Any]) -> SecretScannerPlugin:
    """Worker factory called by the trusted runner in the child process."""
    return SecretScannerPlugin(manifest)
