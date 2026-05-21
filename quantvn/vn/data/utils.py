from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


class APIKeyNotSetError(ValueError):
    """Raised when API key has not been set."""


class Config:
    """
    Configuration class for managing the API key and providing the API endpoint.

    Attributes:
        _api_key (Optional[str]): The stored API key. Defaults to None.
    """

    _api_key: Optional[str] = None

    @classmethod
    def set_api_key(cls, apikey: str):
        """
        Set the API key without validation.

        Raises:
            ValueError: Empty key.
        """
        if not isinstance(apikey, str) or not apikey.strip():
            raise ValueError("API key must be a non-empty string.")
        cls._api_key = apikey.strip()

    @classmethod
    def get_api_key(cls) -> str:
        """
        Retrieve the currently set API key.

        Raises:
            APIKeyNotSetError: If the API key has not been set.
        """
        if cls._api_key is None:
            env_key = os.getenv("API_KEY")
            if env_key and env_key.strip():
                cls._api_key = env_key.strip()
            else:
                env_key = cls._load_api_key_from_dotenv()
                if env_key:
                    cls._api_key = env_key
        if cls._api_key is None:
            raise APIKeyNotSetError(
                "API key is not set. Use client(apikey=...) to set it."
            )
        return cls._api_key

    @classmethod
    def _load_api_key_from_dotenv(cls) -> Optional[str]:
        current = Path.cwd()
        for directory in [current, *current.parents]:
            env_path = directory / ".env"
            if not env_path.is_file():
                continue
            for line in env_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                if key.strip() != "API_KEY":
                    continue
                value = value.strip().strip('"').strip("'")
                if value:
                    os.environ.setdefault("API_KEY", value)
                    return value
        return None

    @classmethod
    def get_link(cls) -> str:
        """Return the API base URL."""
        return "https://d207hp2u5nyjgn.cloudfront.net"
    
    @classmethod
    def get_link_quantvn_data(cls) -> str:
        """Return the API base URL for stock data."""
        return "https://be-stock.quantvn.com"

def client(apikey: Optional[str] = None):
    """
    Convenience function to set the API key.
    """
    if apikey is None:
        apikey = Config.get_api_key()
    Config.set_api_key(apikey)
