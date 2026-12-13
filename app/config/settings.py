from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    #embedding.py
    embedding_model: str = "qwen3-embedding:0.6b"

    #chat.py
    llm_model: str = "qwen3:8b"
    llm_provider: str = "ollama"

    #SupaBase Configs
    project_url: str              # from .env PROJECT_URL, e.g. https://<ref>.supabase.co

    anon_public_key: str          # from .env ANON_PUBLIC_KEY
    service_role: str             # from .env SERVICE_ROLE  (secret)

    # Email  (from .env)
    email_address: str            # EMAIL_ADDRESS  (still used for direct-to-me importance signal)
    app_password: str = ""        # APP_PASSWORD  (legacy IMAP path; unused on Gmail API/OAuth)

    gmail_client_secret: str = "client_secret.json"   # OAuth client-ID file (repo root)
    gmail_token: str = "gmail_token.json"             # cached access/refresh token (simplegmail default = underscore)

    # Email fetch / importance knobs
    email_fetch_days: int = 3       # EMAIL_FETCH_DAYS: how far back /seed looks
    email_fetch_limit: int = 50     # EMAIL_FETCH_LIMIT: max mails per seed
    email_links_per_mail: int = 10  # EMAIL_LINKS_PER_MAIL: links kept from each mail
    priority_senders: list[str] = []
    importance_keywords: list[str] = ["invoice", "deadline", "action required", "urgent"]

setting = Settings()

def get_settings() -> Settings:
    return setting
