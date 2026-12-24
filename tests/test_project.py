import importlib
import importlib.metadata
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from ccly.cli import run

APP_NAME = "cclysampleapp"


def _install_app(app_dir: Path, app_name: str) -> None:
    """Expose the generated package and its distribution metadata on sys.path.

    This is the same information ``pip install -e`` publishes: an importable
    package plus a dist-info directory whose Name is the PyPI name.
    """
    src = app_dir / "src"
    dist_info = src / f"{app_name}-0.1.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        "Metadata-Version: 2.1\n" f"Name: {app_name}\n" "Version: 0.1.0\n",
        encoding="utf-8",
    )
    (dist_info / "top_level.txt").write_text(f"{app_name}\n", encoding="utf-8")
    sys.path.insert(0, str(src))
    importlib.invalidate_caches()


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    work = tmp_path_factory.mktemp("ccly-site")
    app_parent = work / "package"
    app_parent.mkdir()
    site_dir = work / "site"
    site_dir.mkdir()
    previous = Path.cwd()
    previous_env = {
        key: os.environ[key]
        for key in os.environ
        if key.startswith("CCLY_") or key == "DJANGO_SETTINGS_MODULE"
    }
    for key in previous_env:
        del os.environ[key]
    try:
        os.chdir(app_parent)
        assert run(["create", APP_NAME]) == 0
        settings_module = (
            app_parent / APP_NAME / "src" / APP_NAME / "ccly_settings.py"
        )
        existing = settings_module.read_text(encoding="utf-8")
        if not existing.endswith("\n"):
            existing += "\n"
        settings_module.write_text(
            existing + 'EXTERNAL_API_URL = "https://api.example.com"\n',
            encoding="utf-8",
        )
        urls_module = app_parent / APP_NAME / "src" / APP_NAME / "urls.py"
        urls_module.write_text(
            urls_module.read_text(encoding="utf-8")
            + "\nfrom django.http import HttpResponse\n"
            + "urlpatterns.append("
            + 'path("ready/", lambda request: HttpResponse("ready"))'
            + ")\n",
            encoding="utf-8",
        )
        _install_app(app_parent / APP_NAME, APP_NAME)
        os.chdir(site_dir)
        assert run(["init", APP_NAME]) == 0
        # The login copy below is the English admin string. Init may have
        # copied this machine's language, so the site under test stays en-us.
        env_file = site_dir / ".env"
        env_text = re.sub(
            r"^CCLY_LANGUAGE_CODE=.*$",
            "CCLY_LANGUAGE_CODE=en-us",
            env_file.read_text(encoding="utf-8"),
            count=1,
            flags=re.M,
        )
        env_file.write_text(
            re.sub(r"^CCLY_2FA=.*$", "CCLY_2FA=false", env_text, count=1, flags=re.M),
            encoding="utf-8",
        )
        os.environ["DJANGO_SETTINGS_MODULE"] = "ccly.project.settings"
        import django
        from django.contrib.auth import get_user_model
        from django.core.management import call_command
        from django.test import Client

        django.setup()
        call_command("migrate", verbosity=0)
        call_command("check")
        user = get_user_model().objects.create_superuser(
            "admin",
            "admin@example.com",
            "s3cret-pass",
        )
        anonymous = Client()
        anonymous.defaults["HTTP_HOST"] = "localhost"
        staff = Client()
        staff.defaults["HTTP_HOST"] = "localhost"
        staff.force_login(user)
        yield {"app_name": APP_NAME, "anonymous": anonymous, "staff": staff}
    finally:
        os.chdir(previous)
        for key in list(os.environ):
            if key.startswith("CCLY_") or key == "DJANGO_SETTINGS_MODULE":
                del os.environ[key]
        os.environ.update(previous_env)


def test_app_settings_are_added_to_the_project(site):
    from django.conf import settings

    assert settings.EXTERNAL_API_URL == "https://api.example.com"


def test_installed_distribution_name_matches_the_package(site):
    mapping = importlib.metadata.packages_distributions()
    assert site["app_name"] in mapping.get(site["app_name"], [])
    from django.conf import settings
    from django.contrib import admin

    assert settings.CCLY_SITE_TITLE == site["app_name"]
    assert admin.site.site_header == site["app_name"]
    assert admin.site.site_title == site["app_name"]


def test_site_uses_its_own_cookies_and_local_production_defaults(site):
    from django.conf import settings

    name = settings.SESSION_COOKIE_NAME
    token = re.fullmatch(r"ccly_([0-9a-f]{8})_session", name)
    assert token
    site_id = token.group(1)
    assert settings.CSRF_COOKIE_NAME == f"ccly_{site_id}_csrf"
    assert settings.LANGUAGE_COOKIE_NAME == f"ccly_{site_id}_language"
    assert settings.CACHES["default"]["KEY_PREFIX"] == f"ccly_{site_id}"
    assert settings.SESSION_COOKIE_SECURE is False
    assert settings.CSRF_COOKIE_SECURE is False
    assert settings.SECURE_SSL_REDIRECT is False
    assert settings.SECURE_HSTS_SECONDS == 0
    assert settings.CSRF_TRUSTED_ORIGINS == []
    assert settings.DATABASES["default"]["CONN_MAX_AGE"] == 0
    assert settings.STATIC_URL == "/static/"
    assert Path(settings.STATIC_ROOT) == Path.cwd() / "staticfiles"
    assert settings.CCLY_ADMIN_IDLE_SECONDS == 1800
    assert settings.SESSION_COOKIE_AGE == 1800
    assert settings.SESSION_SAVE_EVERY_REQUEST is True
    assert settings.SESSION_EXPIRE_AT_BROWSER_CLOSE is True

    response = site["anonymous"].get(f"/{site['app_name']}/m/login/")
    assert settings.CSRF_COOKIE_NAME in response.cookies


def test_static_root_follows_the_env(tmp_path):
    site = tmp_path / "site"
    site.mkdir()
    (site / ".env").write_text(
        "CCLY_SECRET_KEY=test-secret\nCCLY_STATIC_ROOT=var/static\n",
        encoding="utf-8",
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("CCLY_") and key != "DJANGO_SETTINGS_MODULE"
    }
    env["DJANGO_SETTINGS_MODULE"] = "ccly.project.settings"
    relative = subprocess.run(
        [
            sys.executable,
            "-c",
            "from django.conf import settings; print(settings.STATIC_ROOT)",
        ],
        cwd=site,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert Path(relative.stdout.strip()) == site / "var" / "static"

    absolute = tmp_path / "collected"
    env["CCLY_STATIC_ROOT"] = str(absolute)
    rooted = subprocess.run(
        [
            sys.executable,
            "-c",
            "from django.conf import settings; print(settings.STATIC_ROOT)",
        ],
        cwd=site,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert Path(rooted.stdout.strip()) == absolute


def _two_factor_site(tmp_path, values: dict[str, str] | None = None) -> tuple:
    site = tmp_path / "site"
    site.mkdir()
    app_root = tmp_path / "apps"
    package = app_root / "cclysite"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    env_values = {
        "CCLY_SECRET_KEY": "test-secret",
        "CCLY_APPS": "cclysite",
        "CCLY_DEBUG": "true",
    }
    if values:
        env_values.update(values)
    (site / ".env").write_text(
        "".join(f"{key}={value}\n" for key, value in env_values.items()),
        encoding="utf-8",
    )
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("CCLY_") and key != "DJANGO_SETTINGS_MODULE"
    }
    env["DJANGO_SETTINGS_MODULE"] = "ccly.project.settings"
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(app_root) + (os.pathsep + pythonpath if pythonpath else "")
    return site, env


def test_two_factor_is_on_by_default(tmp_path):
    site, env = _two_factor_site(tmp_path)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from django.conf import settings; "
            "print(settings.CCLY_2FA); print(settings.LOGIN_URL)",
        ],
        cwd=site,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    lines = result.stdout.strip().splitlines()
    assert lines == ["True", "/cclysite/m/login/"]


def test_two_factor_can_be_disabled_only_in_debug(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_2FA": "false"})
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from django.conf import settings; print(settings.CCLY_2FA)",
        ],
        cwd=site,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "False"


def test_two_factor_cannot_be_disabled_when_debug_is_off(tmp_path):
    site, env = _two_factor_site(
        tmp_path,
        {"CCLY_DEBUG": "false", "CCLY_2FA": "false"},
    )
    result = subprocess.run(
        [sys.executable, "-c", "import django; django.setup(); "
         "from django.core.management import call_command; call_command('check')"],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "ccly.E002" in result.stderr or "ccly.E002" in result.stdout


def test_first_admin_login_requires_two_factor_setup(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_2FA": "true"})
    script = """
import django
import pyotp
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

django.setup()
from ccly.project.models import AdminTOTPDevice

call_command("migrate", verbosity=0)
get_user_model().objects.create_superuser("admin", "admin@example.com", "s3cret-pass")
client = Client()
client.defaults["HTTP_HOST"] = "localhost"
login = client.get("/cclysite/m/login/")
assert login.status_code == 200, login.status_code
login_body = login.content.decode()
assert "admin/css/login.css" in login_body
assert 'id="login-form"' in login_body
assert 'id="content-main"' in login_body
assert "Forgotten your login credentials?" in login_body
assert "Log in" in login_body
assert "twitter-bootstrap" not in login_body
response = client.post(
    "/cclysite/m/login/?next=/cclysite/m/auth/user/",
    {
        "username": "admin",
        "password": "s3cret-pass",
        "next": "/cclysite/m/auth/user/",
    },
    follow=True,
)
assert response.redirect_chain, response.status_code
assert any("/cclysite/m/otp/setup/" in url for url, _status in response.redirect_chain)
assert response.request["PATH_INFO"] == "/cclysite/m/otp/setup/"
setup_body = response.content.decode()
assert "admin/css/login.css" in setup_body
assert 'id="login-form"' in setup_body
assert 'id="content-main"' in setup_body
assert "twitter-bootstrap" not in setup_body
assert "QR Code" in setup_body
assert 'value="Next"' in setup_body
assert 'class="admin-otp-cancel"' in setup_body
assert setup_body.find('class="admin-otp-cancel"') < setup_body.find('value="Next"')
assert "cclysite is requiring 2 Factor Authentication (2FA) on a mobile phone." in setup_body
assert "Google Authenticator" in setup_body
assert "Aegis Authenticator" in setup_body
assert "enter this secret in the app by hand" in setup_body
assert "Keep it private" in setup_body
assert "Cancel" in setup_body
logout = client.post("/cclysite/m/logout/")
assert logout.status_code == 200, logout.status_code
assert "Logged out" in logout.content.decode()
assert "_auth_user_id" not in client.session
response = client.post(
    "/cclysite/m/login/?next=/cclysite/m/auth/user/",
    {
        "username": "admin",
        "password": "s3cret-pass",
        "next": "/cclysite/m/auth/user/",
    },
    follow=True,
)
assert response.request["PATH_INFO"] == "/cclysite/m/otp/setup/"
from django.test import RequestFactory
from ccly.project.totp import authenticator_issuer
issuer_request = RequestFactory().get("/cclysite/m/otp/qr/", HTTP_HOST="localhost:8000")
assert authenticator_issuer(issuer_request) == "localhost-8000"
assert ":" not in authenticator_issuer(issuer_request)
assert "/" not in authenticator_issuer(issuer_request)
qr = client.get("/cclysite/m/otp/qr/")
assert qr.status_code == 200, qr.status_code
assert qr["Content-Type"] == "image/svg+xml"
device = AdminTOTPDevice.objects.get(user__username="admin")
token = pyotp.TOTP(device.secret).now()
done = client.post(
    "/cclysite/m/otp/setup/",
    {"token": token, "next": "/cclysite/m/auth/user/"},
    follow=True,
)
assert done.request["PATH_INFO"] == "/cclysite/m/otp/backup/", done.request["PATH_INFO"]
assert all("/otp/verify/" not in url for url, _status in done.redirect_chain)
backup_body = done.content.decode()
assert "admin/css/login.css" in backup_body
assert "will not be shown again" in backup_body
assert 'class="admin-otp-cancel"' in backup_body
assert backup_body.find('class="admin-otp-cancel"') < backup_body.find('value="Next"')
assert "<ul" not in backup_body
assert "<li>" not in backup_body
assert "Download recovery codes" in backup_body
assert 'aria-label="Copy to clipboard"' in backup_body
assert "admin-otp-backup-box" in backup_body
assert "admin-otp-backup-warning" in backup_body
import re
codes = re.findall(r"[0-9a-f]{4}-[0-9a-f]{4}", backup_body)
assert len(codes) == 8, codes
download = client.get("/cclysite/m/otp/backup/download/")
assert download.status_code == 200, download.status_code
assert download["Content-Disposition"] == 'attachment; filename="cclysite_recovery_codes.txt"'
assert download.content.decode().splitlines() == codes
still_shown = client.get(
    "/cclysite/m/otp/backup/",
    {"next": "/cclysite/m/otp/verify/?next=/cclysite/m/auth/user/"},
)
assert still_shown.status_code == 200, still_shown.status_code
assert still_shown.request["PATH_INFO"] == "/cclysite/m/otp/backup/"
continued = client.post(
    "/cclysite/m/otp/backup/",
    {"next": "/cclysite/m/otp/verify/?next=/cclysite/m/auth/user/"},
    follow=True,
)
assert continued.request["PATH_INFO"] == "/cclysite/m/auth/user/", continued.request["PATH_INFO"]
assert all("/otp/verify/" not in url for url, _status in continued.redirect_chain)
device.refresh_from_db()
assert device.confirmed
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_admin_token_login_redirects_to_next(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_2FA": "true"})
    script = """
import django
import pyotp
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

django.setup()
from ccly.project.models import AdminTOTPDevice

call_command("migrate", verbosity=0)
user = get_user_model().objects.create_superuser("admin", "admin@example.com", "s3cret-pass")
secret = pyotp.random_base32()
AdminTOTPDevice.objects.create(user=user, secret=secret, confirmed=True)
client = Client()
client.defaults["HTTP_HOST"] = "localhost"
response = client.post(
    "/cclysite/m/login/",
    {
        "username": "admin",
        "password": "s3cret-pass",
        "next": "/cclysite/m/auth/user/",
    },
    follow=True,
)
assert response.request["PATH_INFO"] == "/cclysite/m/otp/verify/", response.request["PATH_INFO"]
verify_body = response.content.decode()
assert "admin/css/login.css" in verify_body
assert 'id="login-form"' in verify_body
assert "Cancel" in verify_body
assert "Use a backup code" in verify_body
cancel = client.post("/cclysite/m/logout/")
assert cancel.status_code == 200, cancel.status_code
assert "Logged out" in cancel.content.decode()
assert "_auth_user_id" not in client.session
response = client.post(
    "/cclysite/m/login/",
    {
        "username": "admin",
        "password": "s3cret-pass",
        "next": "/cclysite/m/auth/user/",
    },
    follow=True,
)
assert response.request["PATH_INFO"] == "/cclysite/m/otp/verify/"
token = pyotp.TOTP(secret).now()
done = client.post(
    "/cclysite/m/otp/verify/",
    {"token": token, "next": "/cclysite/m/auth/user/"},
    follow=True,
)
assert done.request["PATH_INFO"] == "/cclysite/m/auth/user/", done.request["PATH_INFO"]
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_removing_admin_totp_device_requires_setup_again(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_2FA": "true"})
    script = """
import django
import pyotp
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

django.setup()
from ccly.project.models import AdminTOTPDevice

call_command("migrate", verbosity=0)
user = get_user_model().objects.create_superuser("admin", "admin@example.com", "s3cret-pass")
secret = pyotp.random_base32()
device = AdminTOTPDevice.objects.create(user=user, secret=secret, confirmed=True)
client = Client()
client.defaults["HTTP_HOST"] = "localhost"
client.post(
    "/cclysite/m/login/",
    {"username": "admin", "password": "s3cret-pass", "next": "/cclysite/m/"},
    follow=True,
)
token = pyotp.TOTP(secret).now()
done = client.post(
    "/cclysite/m/otp/verify/",
    {"token": token, "next": "/cclysite/m/"},
    follow=True,
)
assert done.request["PATH_INFO"] == "/cclysite/m/", done.request["PATH_INFO"]
device.delete()
again = client.get("/cclysite/m/", follow=True)
assert again.request["PATH_INFO"] == "/cclysite/m/otp/setup/", again.request["PATH_INFO"]
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_backup_codes_recover_a_lost_authenticator(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_2FA": "true"})
    script = """
import re
import django
import pyotp
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

django.setup()
from ccly.project.models import AdminTOTPBackupCode, AdminTOTPDevice

call_command("migrate", verbosity=0)
get_user_model().objects.create_superuser("admin", "admin@example.com", "s3cret-pass")
client = Client()
client.defaults["HTTP_HOST"] = "localhost"
client.post(
    "/cclysite/m/login/",
    {"username": "admin", "password": "s3cret-pass", "next": "/cclysite/m/"},
    follow=True,
)
device = AdminTOTPDevice.objects.get(user__username="admin")
token = pyotp.TOTP(device.secret).now()
shown = client.post(
    "/cclysite/m/otp/setup/",
    {"token": token, "next": "/cclysite/m/"},
    follow=True,
)
assert shown.request["PATH_INFO"] == "/cclysite/m/otp/backup/", shown.request["PATH_INFO"]
codes = re.findall(r"[0-9a-f]{4}-[0-9a-f]{4}", shown.content.decode())
assert len(codes) == 8, codes
assert AdminTOTPBackupCode.objects.filter(user__username="admin").count() == 8
assert all(row.code_hash != codes[0] for row in AdminTOTPBackupCode.objects.all())
client.post("/cclysite/m/otp/backup/", {"next": "/cclysite/m/"}, follow=True)
client.post("/cclysite/m/logout/")

client.post(
    "/cclysite/m/login/",
    {"username": "admin", "password": "s3cret-pass", "next": "/cclysite/m/"},
    follow=True,
)
recover = client.get("/cclysite/m/otp/backup/?next=/cclysite/m/")
assert recover.status_code == 200, recover.status_code
assert "Backup code:" in recover.content.decode()
used = client.post(
    "/cclysite/m/otp/backup/",
    {"backup_code": codes[0], "next": "/cclysite/m/"},
    follow=True,
)
assert used.request["PATH_INFO"] == "/cclysite/m/otp/setup/", used.request["PATH_INFO"]
assert not AdminTOTPDevice.objects.filter(user__username="admin", confirmed=True).exists()
assert AdminTOTPBackupCode.objects.filter(user__username="admin").count() == 7
again = client.post(
    "/cclysite/m/otp/backup/",
    {"backup_code": codes[0], "next": "/cclysite/m/"},
    follow=True,
)
assert again.request["PATH_INFO"] == "/cclysite/m/otp/setup/", again.request["PATH_INFO"]

device = AdminTOTPDevice.objects.get(user__username="admin")
token = pyotp.TOTP(device.secret).now()
fresh = client.post(
    "/cclysite/m/otp/setup/",
    {"token": token, "next": "/cclysite/m/"},
    follow=True,
)
assert fresh.request["PATH_INFO"] == "/cclysite/m/otp/backup/", fresh.request["PATH_INFO"]
new_codes = re.findall(r"[0-9a-f]{4}-[0-9a-f]{4}", fresh.content.decode())
assert len(new_codes) == 8, new_codes
assert codes[1] not in new_codes
client.post("/cclysite/m/otp/backup/", {"next": "/cclysite/m/"}, follow=True)
client.post("/cclysite/m/logout/")
client.post(
    "/cclysite/m/login/",
    {"username": "admin", "password": "s3cret-pass", "next": "/cclysite/m/"},
    follow=True,
)
stale = client.post(
    "/cclysite/m/otp/backup/",
    {"backup_code": codes[1], "next": "/cclysite/m/"},
    follow=True,
)
assert stale.request["PATH_INFO"] == "/cclysite/m/otp/backup/", stale.request["PATH_INFO"]
assert "not valid" in stale.content.decode()
assert AdminTOTPDevice.objects.filter(user__username="admin", confirmed=True).exists()
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_regenerating_backup_codes_requires_verified_totp(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_2FA": "true"})
    script = """
import re
import django
import pyotp
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

django.setup()
from ccly.project.models import AdminTOTPBackupCode, AdminTOTPDevice

call_command("migrate", verbosity=0)
user = get_user_model().objects.create_superuser("admin", "admin@example.com", "s3cret-pass")
secret = pyotp.random_base32()
AdminTOTPDevice.objects.create(user=user, secret=secret, confirmed=True)
client = Client()
client.defaults["HTTP_HOST"] = "localhost"
client.post(
    "/cclysite/m/login/",
    {"username": "admin", "password": "s3cret-pass", "next": "/cclysite/m/"},
    follow=True,
)
blocked = client.get("/cclysite/m/otp/backup/new/", follow=True)
assert blocked.request["PATH_INFO"] == "/cclysite/m/otp/verify/", blocked.request["PATH_INFO"]
token = pyotp.TOTP(secret).now()
client.post(
    "/cclysite/m/otp/verify/",
    {"token": token, "next": "/cclysite/m/"},
    follow=True,
)
form = client.get("/cclysite/m/otp/backup/new/")
assert form.status_code == 200, form.status_code
assert "Generate new codes" in form.content.decode()
shown = client.post("/cclysite/m/otp/backup/new/", {"next": "/cclysite/m/"}, follow=True)
assert shown.request["PATH_INFO"] == "/cclysite/m/otp/backup/", shown.request["PATH_INFO"]
codes = re.findall(r"[0-9a-f]{4}-[0-9a-f]{4}", shown.content.decode())
assert len(codes) == 8, codes
assert AdminTOTPBackupCode.objects.filter(user=user).count() == 8
home = client.post("/cclysite/m/otp/backup/", {"next": "/cclysite/m/"}, follow=True)
assert home.request["PATH_INFO"] == "/cclysite/m/", home.request["PATH_INFO"]
assert "2FA Recovery codes" in home.content.decode()
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout


def test_login_uses_the_package_name_and_password_reset(site):
    from django.conf import settings

    admin = f"/{site['app_name']}/m/"
    assert settings.LOGIN_URL == f"{admin}login/"
    assert site["anonymous"].get("/m/login/").status_code == 404
    response = site["anonymous"].get(f"{admin}login/")
    body = response.content.decode()
    assert response.status_code == 200
    assert site["app_name"] in body
    assert f"{admin}password_reset/" in body
    assert "Forgotten your login credentials?" in body


def test_admin_navbar_shows_the_logo_beside_the_project_name(site):
    from django.conf import settings
    from django.test import override_settings

    assert settings.CCLY_LOGO == ""

    response = site["staff"].get(f"/{site['app_name']}/m/")
    body = response.content.decode()
    assert response.status_code == 200
    start = body.index('id="site-name"')
    brand = body[start : body.index("</div>", start)]
    # The app name also appears in the admin URL, so check the visible label.
    name = brand.index(f'class="ccly-brand-part">{site["app_name"]}')
    debug = brand.index('class="ccly-debug">DEBUG')
    assert name < debug
    assert 'class="ccly-logo"' not in brand
    assert 'class="ccly-version"' not in brand
    assert "0.1.0" not in brand

    with override_settings(CCLY_LOGO="img/logo.png"):
        branded = site["staff"].get(f"/{site['app_name']}/m/").content.decode()
    branded_start = branded.index('id="site-name"')
    branded_brand = branded[branded_start : branded.index("</div>", branded_start)]
    logo = branded_brand.index('class="ccly-logo"')
    branded_name = branded_brand.index(f'class="ccly-brand-part">{site["app_name"]}')
    assert logo < branded_name
    assert 'src="/static/img/logo.png"' in branded_brand
    footer = body[body.index('id="footer"') :]
    assert f'class="ccly-footer-part">{site["app_name"]} 0.1.0' in footer
    login = site["anonymous"].get(f"/{site['app_name']}/m/login/")
    login_body = login.content.decode()
    assert login.status_code == 200
    assert 'class="ccly-debug">DEBUG' in login_body
    assert f'class="ccly-footer-part">{site["app_name"]} 0.1.0' in login_body


def test_admin_hides_the_debug_warning_when_debug_is_off(tmp_path):
    site, env = _two_factor_site(tmp_path, {"CCLY_DEBUG": "false", "CCLY_2FA": "true"})
    dist_info = tmp_path / "apps" / "cclysite-0.1.0.dist-info"
    dist_info.mkdir()
    (dist_info / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: cclysite\nVersion: 0.1.0\n",
        encoding="utf-8",
    )
    (dist_info / "top_level.txt").write_text("cclysite\n", encoding="utf-8")
    script = """
import django
from django.core.management import call_command
from django.test import Client

django.setup()
call_command("migrate", verbosity=0)
client = Client()
client.defaults["HTTP_HOST"] = "localhost"
login = client.get("/cclysite/m/login/")
assert login.status_code == 200, login.status_code
body = login.content.decode()
assert 'class="ccly-debug"' not in body
assert 'class="ccly-footer-part">cclysite 0.1.0' in body
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=site,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def _signed_in_client():
    from django.contrib.auth import get_user_model
    from django.test import Client

    client = Client()
    client.defaults["HTTP_HOST"] = "localhost"
    client.force_login(get_user_model().objects.get(username="admin"))
    return client


def test_admin_idle_script_is_only_on_signed_in_pages(site):
    from django.conf import settings

    admin = f"/{site['app_name']}/m/"
    signed_in = site["staff"].get(admin)
    body = signed_in.content.decode()
    assert signed_in.status_code == 200
    assert 'id="ccly-admin-idle"' in body
    assert 'data-idle-seconds="1800"' in body
    assert f'data-idle-url="{admin}idle/"' in body
    assert f'data-idle-key="ccly-admin-idle:{settings.SESSION_COOKIE_NAME}"' in body
    assert "localStorage" in body
    assert 'getElementById("logout-form")' in body

    login = site["anonymous"].get(f"{admin}login/")
    assert login.status_code == 200
    assert 'id="ccly-admin-idle"' not in login.content.decode()


def test_admin_idle_keepalive(site):
    from django.conf import settings

    idle = f"/{site['app_name']}/m/idle/"
    anonymous = site["anonymous"].get(idle)
    assert anonymous.status_code == 401

    response = site["staff"].get(idle)
    assert response.status_code == 204
    assert response.content == b""
    cookie = response.cookies[settings.SESSION_COOKIE_NAME]
    assert cookie.value
    # Browser-close expiry omits Max-Age; the idle limit still lives on the server.
    assert cookie["max-age"] == ""
    assert settings.SESSION_COOKIE_AGE == settings.CCLY_ADMIN_IDLE_SECONDS


def test_expired_admin_session_returns_to_login(site):
    from datetime import timedelta

    from django.contrib.sessions.models import Session
    from django.utils import timezone

    client = _signed_in_client()
    stored = Session.objects.get(session_key=client.session.session_key)
    stored.expire_date = timezone.now() - timedelta(seconds=1)
    stored.save()
    response = client.get(f"/{site['app_name']}/m/")
    assert response.status_code == 302
    assert "/login/" in response.url


def test_admin_logout_ends_the_session(site):
    client = _signed_in_client()
    admin = f"/{site['app_name']}/m/"
    response = client.post(f"{admin}logout/")
    assert response.status_code == 200
    assert "Logged out" in response.content.decode()
    assert "_auth_user_id" not in client.session
    follow = client.get(admin)
    assert follow.status_code == 302
    assert "/login/" in follow.url


def test_admin_header_links_to_openapi(site):
    response = site["staff"].get(f"/{site['app_name']}/m/")
    body = response.content.decode()
    assert response.status_code == 200
    assert site["app_name"] in body
    assert 'class="ccly-openapi"' in body
    assert 'href="/api/docs/"' in body
    assert ">API<" in body
    assert ">OpenAPI<" not in body
    assert "View site" not in body

    password_change = site["staff"].get(f"/{site['app_name']}/m/password_change/")
    assert password_change.status_code == 200
    password_body = password_change.content.decode()
    assert ">API<" in password_body
    assert ">OpenAPI<" not in password_body


def _apply_client_ip(remote_addr: str, forwarded_for: str | None = None):
    from django.test import RequestFactory

    from ccly.project.client_ip import ClientIpMiddleware

    extra = {"REMOTE_ADDR": remote_addr}
    if forwarded_for is not None:
        extra["HTTP_X_FORWARDED_FOR"] = forwarded_for
    request = RequestFactory().get("/", **extra)
    ClientIpMiddleware(lambda req: req)(request)
    return request.META["REMOTE_ADDR"]


def test_client_ip_ignores_a_spoofed_forwarded_header(site):
    from django.conf import settings

    assert settings.MIDDLEWARE[0] == "ccly.project.client_ip.ClientIpMiddleware"
    assert settings.CCLY_IPWARE_PROXY_TRUSTED_IPS == []
    assert settings.CCLY_IPWARE_PROXY_COUNT is None
    assert _apply_client_ip("127.0.0.1", "203.0.113.10") == "127.0.0.1"


def test_client_ip_uses_the_forwarded_client_behind_a_trusted_proxy(site):
    from django.test import override_settings

    with override_settings(CCLY_IPWARE_PROXY_TRUSTED_IPS=["10.0.0.2"]):
        assert (
            _apply_client_ip("10.0.0.2", "203.0.113.10, 10.0.0.2") == "203.0.113.10"
        )


def test_client_ip_rejects_a_forwarded_header_from_an_untrusted_peer(site):
    from django.test import override_settings

    with override_settings(CCLY_IPWARE_PROXY_TRUSTED_IPS=["10.0.0.2"]):
        assert (
            _apply_client_ip("198.51.100.9", "203.0.113.10, 198.51.100.9")
            == "198.51.100.9"
        )


def test_ratelimit_counts_clients_separately_behind_a_trusted_proxy(site):
    from django.core.cache import cache
    from django.test import override_settings

    health = f"/{site['app_name']}/health/"
    cache.clear()
    try:
        with override_settings(
            CCLY_RATELIMIT_RATE="1/m",
            CCLY_IPWARE_PROXY_TRUSTED_IPS=["10.0.0.2"],
        ):
            first = site["anonymous"].get(
                health,
                REMOTE_ADDR="10.0.0.2",
                HTTP_X_FORWARDED_FOR="203.0.113.10, 10.0.0.2",
            )
            other = site["anonymous"].get(
                health,
                REMOTE_ADDR="10.0.0.2",
                HTTP_X_FORWARDED_FOR="203.0.113.11, 10.0.0.2",
            )
            again = site["anonymous"].get(
                health,
                REMOTE_ADDR="10.0.0.2",
                HTTP_X_FORWARDED_FOR="203.0.113.10, 10.0.0.2",
            )
        assert first.status_code == 200
        assert other.status_code == 200
        assert again.status_code == 403
    finally:
        cache.clear()


def test_ratelimit_uses_env_defaults_and_blocks_past_the_rate(site):
    from django.conf import settings
    from django.core.cache import cache
    from django.test import override_settings

    assert settings.RATELIMIT_ENABLE is True
    assert settings.RATELIMIT_FAIL_OPEN is False
    assert settings.CCLY_RATELIMIT_RATE == "60/m"
    assert settings.CCLY_RATELIMIT_KEY == "user_or_ip"

    health = f"/{site['app_name']}/health/"
    cache.clear()
    try:
        with override_settings(CCLY_RATELIMIT_RATE="1/m"):
            first = site["anonymous"].get(health)
            second = site["anonymous"].get(health)
            static = site["anonymous"].get("/static/admin/css/base.css")
        assert first.status_code == 200
        assert second.status_code == 403
        assert static.status_code != 403
    finally:
        cache.clear()


def test_healthcheck_returns_ok_json(site):
    response = site["anonymous"].get(f"/{site['app_name']}/health/")
    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response.json() == "OK"
    assert site["anonymous"].get("/health/").status_code == 404


def test_app_urls_are_included_at_the_site_root(site):
    response = site["anonymous"].get("/ready/")
    assert response.status_code == 200
    assert response.content == b"ready"


def test_schema_and_docs(site):
    schema = site["anonymous"].get("/api/schema/")
    assert schema.status_code == 200
    assert f"/{site['app_name']}/health/" in schema.content.decode()
    docs = site["anonymous"].get("/api/docs/")
    assert docs.status_code == 200
    assert site["app_name"] in docs.content.decode()
