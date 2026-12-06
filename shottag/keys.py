"""API keys, kept in Windows Credential Manager (never in settings.json or in the journal)."""
import keyring

SERVICE = "ShotTag"


def get(provider):
    try:
        return keyring.get_password(SERVICE, provider) or ""
    except keyring.errors.KeyringError:
        return ""


def set(provider, key):
    if key:
        keyring.set_password(SERVICE, provider, key.strip())
    else:
        try:
            keyring.delete_password(SERVICE, provider)
        except keyring.errors.PasswordDeleteError:
            pass


def backend_name():
    return type(keyring.get_keyring()).__name__
