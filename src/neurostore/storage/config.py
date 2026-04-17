"""Storage configuration for Delta Lake tables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class StorageConfig:
    """Immutable storage configuration."""

    base_path: str

    def table_path(self, table_name: str) -> str:
        """Get the filesystem path for a specific table."""
        return os.path.join(self.base_path, table_name)

    @classmethod
    def from_env(cls, env_var: str = "NEUROSTORE_DATA_DIR") -> "StorageConfig":
        """Create config from environment variable.

        Raises:
            ValueError: If environment variable is not set.
        """
        base_path = os.environ.get(env_var)
        if base_path is None:
            raise ValueError(
                f"Environment variable '{env_var}' is not set. "
                f"Set it to the root directory for neurostore data."
            )
        return cls(base_path=base_path)

    @classmethod
    def default(cls, base_path: str = "./neurostore_data") -> "StorageConfig":
        """Create config with default path."""
        return cls(base_path=os.path.abspath(base_path))
