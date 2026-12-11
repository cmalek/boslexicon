"""
Settings management for boslexicon.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    EnvSettingsSource,
    SettingsConfigDict,
    PydanticBaseSettingsSource,
    TomlConfigSettingsSource,
)

from boslexicon.exc import ConfigurationError


class Settings(BaseSettings):
    """
    Application settings with cascading configuration support.

    Note:
        The app_name and app_version fields are readonly (frozen=True) and
        cannot be overridden via configuration files or environment variables.
        Other fields remain configurable as normal.

    """

    model_config = SettingsConfigDict(
        extra="ignore",
        env_prefix="BOSLEXICON_",
    )

    # Application settings (readonly - cannot be overridden via configuration)
    app_name: str = Field(
        default="boslexicon",
        description="Application name",
        frozen=True,
    )
    app_version: str = Field(
        default="0.1.0", description="Application version", frozen=True
    )

    # Write-able settings

    # Output settings
    default_output_format: Literal["table", "json", "text"] = Field(
        default="table", description="Default output format"
    )
    enable_colors: bool = Field(default=True, description="Enable colored output")
    quiet_mode: bool = Field(default=False, description="Enable quiet mode")

    # Logging settings
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", description="Logging level"
    )
    log_file: str | None = Field(default=None, description="Log file path")

    bosworth_toller_user_agent: str = Field(
        default="Mozilla/5.0 (wyrdcraeft research; polite crawl)",
        description="User agent for bosworthtoller.com",
    )
    bosworth_toller_wait_seconds: int = Field(
        default=6, description="Seconds to wait between bosworthtoller.com requests"
    )
    bosworth_toller_cache_dir: str = Field(
        default="reconcile/cache",
        description=(
            "Directory for cached bosworthtoller.com entry pages, relative to the "
            "repository root"
        ),
    )

    #: Bosworth-Toller's list of abbreviations; a relative path is read from
    #: the repository root.
    abbreviations_file: str = Field(
        default="data/bosworth_and_toller_abbreviations.json",
        description=(
            "Bosworth-Toller's list of abbreviations (JSON), relative to the "
            "repository root"
        ),
    )
    #: Overrides of the source-language classifier, ``{"<heading>": "<lang>"}``;
    #: a relative path is read from the repository root.
    abbreviation_languages_file: str = Field(
        default="data/abbreviation_languages.json",
        description=(
            "Overrides of the source language of abbreviation records, as a JSON "
            "object of heading to language, relative to the repository root"
        ),
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """
        Load settings from file with cascading configuration.

        Args:
            settings_cls: Settings class
            init_settings: Initial settings
            env_settings: Environment settings
            dotenv_settings: Dotenv settings
            file_secret_settings: File secret settings
            config_file: Optional path to configuration file

        Returns:
            Loaded settings instance

        """
        # Define configuration file paths in order of precedence
        config_paths = []

        # Global configuration
        if os.name == "nt":  # Windows
            global_config = (
                Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
                / "boslexicon.toml"
            )
        else:  # Unix-like
            global_config = Path("/etc/boslexicon.toml")

        if global_config.exists():
            config_paths.append(global_config)

        # User home configuration
        user_config = Path.home() / ".boslexicon.toml"
        if user_config.exists():
            config_paths.append(user_config)

        # Local configuration
        local_config = Path.cwd() / ".boslexicon.toml"
        if local_config.exists():
            config_paths.append(local_config)

        config_file = os.environ.get("BOSLEXICON_CONFIG_FILE")
        # Explicit configuration file (highest precedence)
        if config_file:
            explicit_config = Path(config_file)
            if explicit_config.exists():
                config_paths.append(explicit_config)

        # Load settings with file configuration
        if config_paths:
            # Use the last (highest precedence) config file
            config_file_path = config_paths[-1]
            return (TomlConfigSettingsSource(settings_cls, config_file_path.resolve()),)

        # Fallback: return the defaults you were passed in, preserving
        # SettingsConfigDict behavior
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            file_secret_settings,
        )

    def get_config_paths(self) -> list[Path]:
        """
        Get list of configuration file paths that were loaded.
        Use this for debugging.

        Returns:
            List of configuration file paths

        """
        paths = []

        # Global configuration
        if os.name == "nt":  # Windows
            global_config = (
                Path(os.environ.get("PROGRAMDATA", "C:/ProgramData"))
                / "boslexicon"
                / "config.toml"
            )
        else:  # Unix-like
            global_config = Path("/etc/boslexicon/config.toml")

        if global_config.exists():
            paths.append(global_config)

        # User home configuration
        user_config = Path.home() / ".boslexicon.toml"
        if user_config.exists():
            paths.append(user_config)

        # Local configuration
        local_config = Path.cwd() / ".boslexicon.toml"
        if local_config.exists():
            paths.append(local_config)

        return paths

    def validate_settings(self) -> None:
        """
        Validate settings and ensure required directories exist.

        Raises:
            ConfigurationError: If settings are invalid

        """
        # Validate output format
        if self.default_output_format not in ["table", "json", "text"]:
            msg = f"Invalid output format: {self.default_output_format}"
            raise ConfigurationError(msg)
