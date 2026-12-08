from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..models.admin_models import AdminRole

load_dotenv()


class Settings(BaseSettings):
    """Application settings."""

    # Environment
    environment: str = "production"  # anything but development/dev applies production rules

    # API Settings
    api_title: str = "Slurm Usage History API"
    api_version: str = "1.0.0"
    api_prefix: str = "/api"

    admin_secret_key: str | None = None  # no default: see admin_auth.resolve_signing_key

    # SAML-based admin emails (comma-separated: email:role)
    # Example: admin@example.com:superadmin,user@example.com:admin
    admin_emails: str = ""
    superadmin_emails: str = ""  # Comma-separated list of superadmin emails
    # Compare SAML netids as <netid>@<domain>; only for a single institution's own IdP, never a federation hub
    saml_uid_domain: str = ""

    # Data
    data_path: str = "data"
    cluster_config_path: str | None = None  # writable clusters.yaml; default is inside the checkout
    cluster_db_path: str | None = None  # clusters.json; default data/clusters.json inside the checkout
    auto_refresh_interval: int = 600

    # CORS (comma-separated string)
    cors_origins: str = "http://localhost:3100"

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    def get_cors_origins(self) -> list[str]:
        """Parse CORS origins from comma-separated string."""
        if not self.cors_origins:
            return []
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def deployment_admin_lists(self) -> tuple[list[str], list[str]]:
        """(admins, superadmins) from ``ADMIN_EMAILS`` (``email`` or ``email:role``) and ``SUPERADMIN_EMAILS``."""
        admins: list[str] = []
        superadmins = [e.strip().lower() for e in self.superadmin_emails.split(",") if e.strip()]
        for raw_entry in self.admin_emails.split(","):
            email, _, role = raw_entry.strip().partition(":")
            email, role = email.strip().lower(), role.strip().lower() or "admin"
            if not email or role not in ("admin", "superadmin"):
                continue
            (superadmins if role == "superadmin" else admins).append(email)
        return admins, superadmins

    def get_admin_email_roles(self) -> dict[str, AdminRole]:
        """Lowercase email to role, from the environment lists and the admin panel's list together.

        Both sources always count; an address in more than one list gets the higher role
        (docs/user-guide/configuration.md, Roles and access).
        """
        from ..db.clusters import get_cluster_db

        panel_admins, panel_superadmins = get_cluster_db().get_admin_emails()
        deployment_admins, deployment_superadmins = self.deployment_admin_lists()
        email_roles: dict[str, AdminRole] = {}
        for email in [*panel_admins, *deployment_admins]:
            if email and email.strip():
                email_roles[email.strip().lower()] = AdminRole.ADMIN
        for email in [*panel_superadmins, *deployment_superadmins]:
            if email and email.strip():
                email_roles[email.strip().lower()] = AdminRole.SUPERADMIN
        return email_roles

    def is_admin_email(self, email: str) -> bool:
        """Check if an email is in the admin list."""
        if not email:
            return False
        email_roles = self.get_admin_email_roles()
        return email.lower() in email_roles

    def get_email_role(self, email: str) -> AdminRole | None:
        """Get the role for a given email address."""
        if not email:
            return None
        email_roles = self.get_admin_email_roles()
        return email_roles.get(email.lower())

    def is_development(self) -> bool:
        """Check if running in development mode."""
        return self.environment.lower() in ["development", "dev"]

    def production_rules_apply(self) -> bool:
        """Whether production rules apply: for every ENVIRONMENT except development, so a typo fails closed."""
        return not self.is_development()

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Ensure data path is absolute
        if not Path(self.data_path).is_absolute():
            self.data_path = str(Path.cwd() / self.data_path)


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
