"""YouTube OAuth2 authentication handler"""

import os
import json
import logging
from typing import Optional, Dict, Tuple
from pathlib import Path
from datetime import datetime, timezone

try:
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.exceptions import RefreshError
    import google.auth.transport.requests
except ImportError:
    pass

logger = logging.getLogger(__name__)


class YouTubeOAuthHandler:
    """Handles YouTube OAuth2 flow and token management"""

    def __init__(self, config):
        """Initialize OAuth handler with configuration"""
        self.config = config
        self.credentials = None
        self.tokens = None

        # Paths - expand ~ to user home directory
        self.credentials_file = os.path.expanduser(config.youtube_credentials_file)
        self.tokens_file = Path(os.path.expanduser(config.youtube_tokens_file))
        self.scopes = config.youtube_oauth_scopes

        # Ensure tokens directory exists
        self.tokens_file.parent.mkdir(parents=True, exist_ok=True)

        logger.info(f"OAuth handler initialized with credentials: {self.credentials_file}")

    def get_or_create_credentials(self):
        """Get existing credentials or create new ones via OAuth flow"""
        try:
            # Try to load existing tokens
            existing_tokens = self._load_tokens()
            if existing_tokens:
                logger.info("Loaded existing OAuth tokens from file")
                self.tokens = existing_tokens
                return self._create_credentials_from_tokens(existing_tokens)

            # No existing tokens, run OAuth flow
            logger.info("No existing tokens found, starting OAuth flow")
            return self._run_oauth_flow()

        except Exception as e:
            logger.error(f"Error getting credentials: {e}")
            return None

    def _run_oauth_flow(self) -> Optional[Dict]:
        """Run OAuth2 authorization flow"""
        try:
            # Check if credentials file exists
            if not os.path.exists(self.credentials_file):
                logger.error(f"Credentials file not found: {self.credentials_file}")
                print(f"\n❌ ОШИБКА КОНФИГУРАЦИИ")
                print(f"📁 Файл credentials.json не найден")
                print(f"📋 Ожидается: {self.credentials_file}")
                print(f"\n💡 Решение:")
                print(f"   1. Перейди в Google Cloud Console")
                print(f"   2. Создай OAuth 2.0 Desktop credentials")
                print(f"   3. Скачай credentials.json")
                print(f"   4. Переместить в: {self.credentials_file}")
                return None

            # Create flow
            flow = InstalledAppFlow.from_client_secrets_file(
                self.credentials_file,
                scopes=self.scopes
            )

            try:
                # Run local server for OAuth callback
                print("\n🔐 Открываю браузер для авторизации YouTube...")
                print("📱 Пожалуйста, нажмите 'Разрешить' в браузере")

                credentials = flow.run_local_server(port=0)

                # Save tokens
                self._save_tokens(credentials)
                self.tokens = credentials

                print("\n✅ Авторизация YouTube успешна!")
                logger.info("OAuth flow completed successfully")
                return credentials

            except Exception as flow_error:
                error_str = str(flow_error)

                # User denied authorization
                if "denied" in error_str.lower() or "user" in error_str.lower():
                    logger.warning(f"User denied authorization: {flow_error}")
                    print("\n❌ Вы отклонили разрешение YouTube")
                    print("🔄 Видео не загружено")
                    print("💡 Если передумали, введите /auth-youtube снова")
                    return None

                # Timeout waiting for callback
                elif "timeout" in error_str.lower():
                    logger.warning(f"OAuth timeout: {flow_error}")
                    print("\n⏱️  Время ожидания истекло (10 минут)")
                    print("❌ Авторизация отменена")
                    print("💡 Пожалуйста, введите /auth-youtube снова")
                    return None

                # Browser not available
                elif "browser" in error_str.lower() or "webbrowser" in error_str.lower():
                    logger.warning(f"Browser not available: {flow_error}")
                    print("\n⚠️  Браузер не открылся автоматически")
                    print("📋 Скопируй ссылку и открой в браузере вручную:")
                    auth_url, state = flow.authorization_url(
                        scopes=self.scopes,
                        access_type='offline'
                    )
                    print(f"   {auth_url}")
                    print("\n📝 После разрешения тебе будет показан код:")
                    print("   Код: 4/0AXquAH-ABC123...")

                    try:
                        auth_code = input("\n📌 Введи полученный код: ").strip()
                        if auth_code:
                            credentials = flow.fetch_token(code=auth_code)
                            self._save_tokens(credentials)
                            self.tokens = credentials
                            print("✅ Авторизация успешна!")
                            return credentials
                    except Exception as manual_auth_error:
                        logger.error(f"Manual auth failed: {manual_auth_error}")
                        print("❌ Ошибка при вводе кода")
                        return None

                    return None

                else:
                    logger.error(f"OAuth flow error: {flow_error}")
                    print(f"\n❌ Ошибка авторизации: {flow_error}")
                    return None

        except Exception as e:
            logger.error(f"Fatal error in OAuth flow: {e}")
            print(f"\n❌ Критическая ошибка: {e}")
            return None

    def _create_credentials_from_tokens(self, tokens: Dict):
        """Create credentials object from saved tokens"""
        try:
            from google.oauth2.credentials import Credentials

            credentials = Credentials(
                token=tokens.get('access_token'),
                refresh_token=tokens.get('refresh_token'),
                token_uri='https://oauth2.googleapis.com/token',
                client_id=tokens.get('client_id'),
                client_secret=tokens.get('client_secret'),
                scopes=self.scopes
            )

            # Check if token is expired
            if credentials.expired:
                try:
                    credentials.refresh(google.auth.transport.requests.Request())
                    self._save_tokens({
                        'access_token': credentials.token,
                        'refresh_token': credentials.refresh_token,
                        'token_uri': credentials.token_uri,
                        'client_id': credentials.client_id,
                        'client_secret': credentials.client_secret,
                    })
                except RefreshError as refresh_error:
                    if "invalid_grant" in str(refresh_error):
                        logger.warning("Refresh token expired, need re-authorization")
                        self.clear_tokens()
                        print("\n🔑 Ваше разрешение YouTube больше недействительно")
                        print("📋 Причины:")
                        print("   - Вы отозвали разрешение в настройках Google")
                        print("   - Разрешение истекло")
                        print("   - Вы изменили пароль Google")
                        print("\n🔄 Требуется переавторизация...")
                        return self._run_oauth_flow()
                    else:
                        raise

            self.credentials = credentials
            return credentials

        except Exception as e:
            logger.error(f"Error creating credentials from tokens: {e}")
            return None

    def _load_tokens(self) -> Optional[Dict]:
        """Load tokens from file"""
        try:
            if not self.tokens_file.exists():
                logger.debug(f"Tokens file not found: {self.tokens_file}")
                return None

            with open(self.tokens_file, 'r') as f:
                tokens = json.load(f)
                logger.info("Loaded tokens from file")
                return tokens

        except FileNotFoundError:
            logger.debug("Tokens file does not exist (first run)")
            return None
        except json.JSONDecodeError as e:
            logger.error(f"Invalid tokens file format: {e}")
            return None
        except Exception as e:
            logger.error(f"Error loading tokens: {e}")
            return None

    def _save_tokens(self, credentials):
        """Save tokens to file"""
        try:
            tokens_dict = {
                'access_token': credentials.token if hasattr(credentials, 'token') else credentials.get('access_token'),
                'refresh_token': credentials.refresh_token if hasattr(credentials, 'refresh_token') else credentials.get('refresh_token'),
                'token_expiry': str(datetime.now(timezone.utc)),
            }

            # Remove None values
            tokens_dict = {k: v for k, v in tokens_dict.items() if v is not None}

            self.tokens_file.parent.mkdir(parents=True, exist_ok=True)

            with open(self.tokens_file, 'w') as f:
                json.dump(tokens_dict, f)

            # Security: restrict file permissions (on Unix-like systems)
            if os.name != 'nt':  # Unix/Linux/Mac
                os.chmod(self.tokens_file, 0o600)

            logger.info(f"Saved tokens to {self.tokens_file}")

        except Exception as e:
            logger.error(f"Error saving tokens: {e}")

    def clear_tokens(self):
        """Clear saved tokens (for re-authorization)"""
        try:
            if self.tokens_file.exists():
                self.tokens_file.unlink()
                logger.info("Cleared saved tokens")
                self.tokens = None
        except Exception as e:
            logger.error(f"Error clearing tokens: {e}")

    def get_valid_credentials(self):
        """Get valid credentials, refreshing if necessary"""
        try:
            if self.credentials is None:
                self.credentials = self.get_or_create_credentials()

            # Check and refresh if expired
            if self.credentials and hasattr(self.credentials, 'expired'):
                if self.credentials.expired:
                    try:
                        self.credentials.refresh(google.auth.transport.requests.Request())
                        self._save_tokens(self.credentials)
                    except RefreshError as e:
                        if "invalid_grant" in str(e):
                            logger.warning("Refresh token invalid, need re-authorization")
                            self.clear_tokens()
                            return self.get_or_create_credentials()
                        else:
                            raise

            return self.credentials

        except Exception as e:
            logger.error(f"Error getting valid credentials: {e}")
            return None
