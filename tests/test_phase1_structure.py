"""Phase 1 smoke tests verifying project structure, configuration, and module imports."""

from importlib import import_module
from pathlib import Path

import pytest

from src.config import get_config

REQUIRED_PACKAGES = [
    "src.telemetry",
    "src.video",
    "src.vision",
    "src.events",
    "src.context",
    "src.alerts",
    "src.database",
    "src.indexing",
    "src.agent",
    "src.summarization",
    "src.dashboard",
]


@pytest.mark.parametrize("package_name", REQUIRED_PACKAGES)
def test_module_imports(package_name: str) -> None:
    """Every planned subsystem package should import cleanly."""
    module = import_module(package_name)
    assert module is not None


def test_config_defaults() -> None:
    """Configuration should load with sensible Phase 1 defaults."""
    config = get_config()
    assert config.app_name == "SkyGuard AI"
    assert config.frame_sample_fps > 0
    assert config.max_frames_per_patrol > 0


def test_required_project_files_exist() -> None:
    """Core Phase 1 documentation and configuration files must exist."""
    root = Path(__file__).resolve().parent.parent
    expected = [
        "app.py",
        "requirements.txt",
        ".gitignore",
        ".env.example",
        "README.md",
        "docs/architecture.md",
        "docs/feature_spec.md",
    ]
    for rel_path in expected:
        assert (root / rel_path).is_file(), f"Missing required file: {rel_path}"
