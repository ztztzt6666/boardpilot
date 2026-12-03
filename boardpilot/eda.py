"""Thin wrapper around the JLCEDA Pro (lceda-pro) command-line client."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


class EdaError(RuntimeError):
    """Raised when the CLI returns ok=false or an unparsable response."""


class LcedaCLI:
    """Locate and drive the desktop client's built-in CLI."""

    def __init__(self, executable: str | None = None, timeout: float = 120.0) -> None:
        self.executable = executable or self._find_executable()
        self.timeout = timeout

    @staticmethod
    def _find_executable() -> str:
        env = os.environ.get("LCEDA_PRO_EXE")
        if env and Path(env).exists():
            return env

        names = ["lceda-pro", "lceda-pro.exe", "easyeda-pro", "easyeda-pro.exe"]
        for name in names:
            found = shutil.which(name)
            if found:
                return found

        candidates = [
            Path(r"C:\Program Files\lceda-pro\lceda-pro.exe"),
            Path(r"C:\Program Files\EasyEDA-Pro\easyeda-pro.exe"),
            Path(r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe"),
            Path(r"E:\XZ\lceda-pro\lceda-pro.exe"),
        ]
        for path in candidates:
            if path.exists():
                return str(path)

        raise EdaError(
            "未找到嘉立创EDA专业版 CLI。请安装 v4.1.70+ 桌面客户端，"
            "或设置环境变量 LCEDA_PRO_EXE 指向 lceda-pro.exe。"
        )

    # ------------------------------------------------------------------ process
    def _run(self, *args: str, timeout: float | None = None) -> dict[str, Any]:
        cmd = [self.executable, *args]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout or self.timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise EdaError(f"CLI 超时: {' '.join(cmd)}") from exc

        raw = (proc.stdout or "").strip()
        payload = self._extract_json(raw)
        if payload is None:
            detail = raw or (proc.stderr or "").strip()
            raise EdaError(f"CLI 返回无法解析的 JSON: {detail[:500]}")
        if not payload.get("ok"):
            error = payload.get("error") or {}
            raise EdaError(f"{error.get('code', 'ERROR')}: {error.get('message', '')}")
        return payload

    @staticmethod
    def _extract_json(text: str) -> dict[str, Any] | None:
        start = text.find("{")
        if start < 0:
            return None
        decoder = json.JSONDecoder()
        try:
            value, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError:
            return None
        return value if isinstance(value, dict) else None

    # ------------------------------------------------------------------ commands
    def doctor(self) -> dict[str, Any]:
        return self._run("doctor")["value"]

    def version(self) -> str:
        proc = subprocess.run(
            [self.executable, "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
        first = (proc.stdout or "").strip().splitlines()
        return first[0].strip() if first else "unknown"

    def open(self, project: str | None = None, headless: bool = True) -> str:
        args = ["open"]
        if project:
            args += ["--path", project]
        if headless:
            args += ["--headless", "true"]
        value = self._run(*args)["value"]
        session = value.get("sessionId")
        if not session:
            raise EdaError(f"open 未返回 sessionId: {value}")
        return session

    def invoke(
        self,
        session: str,
        code: str,
        args: dict[str, Any] | None = None,
        timeout_ms: int = 180_000,
    ) -> Any:
        cmd = [
            "invoke",
            "--session",
            session,
            "--ext-uuid",
            "eda",
            "--timeout",
            str(timeout_ms),
            "--code",
            code,
        ]
        if args is not None:
            cmd += ["--args", json.dumps(args, ensure_ascii=False)]
        return self._run(*cmd, timeout=max(self.timeout, timeout_ms / 1000 + 30))["value"]

    def close(self, session: str) -> None:
        try:
            self._run("session", "close", "--session", session, "--destroy")
        except EdaError:
            # A failed close must not hide the original pipeline result.
            pass

    # ------------------------------------------------------------------ helpers
    def wait_for_bridge(self, timeout: float = 30.0) -> dict[str, Any]:
        deadline = time.time() + timeout
        last: dict[str, Any] = {}
        while time.time() < deadline:
            last = self.doctor()
            if last.get("connected"):
                return last
            time.sleep(1.0)
        return last
