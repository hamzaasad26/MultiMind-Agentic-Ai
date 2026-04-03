"""
config.py — Central configuration for the SWE-bench baseline pipeline.
Loads from environment variables / .env file.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    # Anthropic API
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
    MODEL: str = os.getenv("MODEL", "claude-sonnet-4-20250514")

    # Pipeline behaviour
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    TIMEOUT_SECONDS: int = int(os.getenv("TIMEOUT_SECONDS", "120"))

    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    VERBOSE: bool = os.getenv("VERBOSE", "false").lower() == "true"

    # Paths
    RESULTS_DIR: str = os.getenv("RESULTS_DIR", "results")

    @classmethod
    def validate(cls) -> None:
        """Raise if required config is missing."""
        if not cls.ANTHROPIC_API_KEY:
            raise EnvironmentError(
                "ANTHROPIC_API_KEY is not set.\n"
                "Copy .env.example to .env and add your key."
            )


config = Config()
