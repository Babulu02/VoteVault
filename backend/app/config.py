from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment / .env file."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{(ROOT_DIR / 'data' / 'evoting.db').as_posix()}"
    direct_database_url: str = ""
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Biometrics & AES-GCM Vault
    biometric_enc_key: str = ""
    biometric_debug_save_images: bool = False
    biometric_debug_log_pose: bool = False
    biometric_debug_dir: str = str(ROOT_DIR / "data" / "debug_faces")
    face_landmarker_model_path: str = str(ROOT_DIR / "data" / "models" / "face_landmarker.task")
    face_min_width: int = 640
    face_min_height: int = 480
    face_min_blur_var: float = 45.0
    face_min_brightness: float = 40.0
    face_max_brightness: float = 220.0
    face_center_max_yaw_deg: float = 15.0
    face_turn_min_yaw_deg: float = 20.0
    face_turn_max_yaw_deg: float = 45.0
    face_reject_yaw_deg: float = 60.0
    face_match_threshold: float = 0.45
    face_duplicate_threshold: float = 0.65
    face_embedder_backend: str = "arcface"  # "arcface" | "sface"
    face_sface_model_path: str = str(ROOT_DIR / "data" / "models" / "face_recognition_sface_2021dec.onnx")
    passive_liveness_enabled: bool = False
    silent_face_model_path: str = str(ROOT_DIR / "data" / "models" / "2.7_80x80_MiniFASNetV2.onnx")
    face_challenge_ttl_seconds: int = 90
    face_max_failed_attempts: int = 3

    hardhat_rpc_url: str = "http://127.0.0.1:8545"
    sepolia_rpc_url: str = ""
    etherscan_api_key: str = ""
    chain_id: int = 31337
    paillier_key_bits: int = 1024
    paillier_n: str = ""
    paillier_p: str = ""
    paillier_q: str = ""
    paillier_private_key_file: str = ""
    ea_wallet_address: str = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"
    ea_private_key: str = ""
    authority_signer_key: str = ""
    contract_address: str = ""
    admin_email: str = "ea-admin@votevault.local"
    session_secret: str = ""
    session_ttl_seconds: int = 900
    cookie_samesite: str = "lax"
    cookie_secure: bool | None = None

    # Public-demo protections
    show_prototype_banner: bool = False
    turnstile_enabled: bool = False
    turnstile_secret_key: str = ""
    registration_access_code: str = ""

    # 4-digit PIN & EIP-712 Voucher Authorization
    pin_pepper: str = "dev-pin-pepper-change-in-prod"
    pin_max_failed_attempts: int = 3
    pin_rate_limit_max: int = 10
    pin_rate_limit_window_seconds: int = 300
    voucher_ttl_seconds: int = 120

    # Phase 1+: Feature Flags, Passwords, Aadhaar & Approver Seed
    vote_submission: str = "metamask"  # "metamask" | "relayer"
    pin_enabled: bool = True
    admin_require_otp: bool = True
    store_aadhaar_encrypted: bool = True
    dev_mode: bool = False
    password_pepper: str = "dev-password-pepper-change-in-prod"
    aadhaar_pepper: str = "dev-aadhaar-pepper-change-in-prod"
    aadhaar_enc_key: str = ""
    admin_max_failed_attempts: int = 5
    admin_lockout_minutes: int = 15
    max_election_duration_seconds: int = 30 * 86400
    consent_version: str = "v1.0"
    approver_username: str = "approver_root"
    approver_email: str = "approver@votevault.local"
    approver_initial_password: str = ""

    # OTP Authentication & Delivery
    app_name: str = "VoteVault"
    app_env: str = "development"
    email_provider: str = ""  # "brevo_api" | "smtp" | "console"
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    otp_dev_mock: bool = True
    otp_expiry_seconds: int = 300
    otp_fallback_expiry_seconds: int = 180
    otp_max_attempts: int = 3
    otp_fallback_max_attempts: int = 2
    otp_required_channels: str = "either"  # "both" | "either" | "email" | "sms"
    otp_rate_limit_max: int = 5
    otp_rate_limit_window_seconds: int = 300
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""


settings = Settings()
