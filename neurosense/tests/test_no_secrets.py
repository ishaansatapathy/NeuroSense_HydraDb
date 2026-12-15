"""
No secret may be committed. Checks every tracked file and every new, not-ignored file (so it also guards what is
about to be committed) for key-shaped strings, and for any value that is actually in the local .env.
Failures name the file and the kind of secret, never the secret itself.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 2_000_000
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".joblib", ".pt", ".pth", ".npy", ".npz", ".glb", ".mp3", ".ico", ".woff", ".woff2"}

# Key-shaped strings. Built from pieces so this file does not match its own patterns.
PATTERNS: dict[str, re.Pattern[str]] = {
    "OpenAI-style key": re.compile(r"\bsk" + r"-[A-Za-z0-9_-]{20,}"),
    "ElevenLabs-style key": re.compile(r"\bsk" + r"_[a-f0-9]{30,}"),
    "Hugging Face token": re.compile(r"\bhf" + r"_[A-Za-z0-9]{30,}"),
    "AWS access key id": re.compile(r"\bAK" + r"IA[0-9A-Z]{16}\b"),
    "Kaggle-style token": re.compile(r"\bKG" + r"AT_[A-Za-z0-9]{20,}"),
    "private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
}
# a database URL carrying a password for a real-looking host (placeholders and localhost are fine)
DB_URL = re.compile(r"postgres(?:ql)?://[^:/\s'\"]+:([^@\s'\"]{4,})@(?!127\.0\.0\.1|localhost|host\b|h/|ep-xxxx)[A-Za-z0-9.-]+")
DB_URL_EXEMPT_DIRS = ("tests/",)  # tests use obviously fake passwords against fake hosts


def scan_text(text: str, path: str = "") -> list[str]:
    hits = [name for name, rx in PATTERNS.items() if rx.search(text)]
    if DB_URL.search(text) and not path.startswith(DB_URL_EXEMPT_DIRS):
        hits.append("database URL with a password")
    return hits


SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|DATABASE_URL")


def secret_values(env_path: Path) -> dict[str, str]:
    """
    Values worth searching for: long, and under a name that holds a secret. Public settings such as HF_REPO_ID,
    OPENAI_MODEL or AWS_REGION are not secrets and legitimately appear in code and docs.
    """
    out: dict[str, str] = {}
    if not env_path.exists():
        return out
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (x.strip().strip('"').strip("'") for x in line.split("=", 1))
        if len(value) >= 12 and value.lower() not in {"true", "false"} and SECRET_NAME.search(key):
            out[key] = value
        if key.endswith("URL") and "://" in value:
            password = urlsplit(value).password
            if password and len(password) >= 8:
                out[f"{key} (password)"] = password
    return out


# ---- the scanners themselves ----------------------------------------------------------------------
@pytest.mark.parametrize("fake, kind", [
    ("sk" + "-" + "a1B2" * 8, "OpenAI-style key"),
    ("sk" + "-proj-" + "x" * 30, "OpenAI-style key"),
    ("sk" + "_" + "0123abcd" * 5, "ElevenLabs-style key"),
    ("hf" + "_" + "AbCdEfGhIj" * 4, "Hugging Face token"),
    ("AK" + "IA" + "ABCDEFGHIJKLMNOP", "AWS access key id"),
    ("-----BEGIN RSA PRIVATE" + " KEY-----", "private key block"),
    ("DATABASE_URL=postgresql://neondb_owner:" + "realpass123" + "@ep-quiet-sun-123456.us-east-2.aws.neon.tech/neondb", "database URL with a password"),
])
def test_the_scanner_recognises_secrets(fake, kind):
    assert kind in scan_text(f"some config\nvalue = {fake}\n")


@pytest.mark.parametrize("harmless", [
    "postgresql://user:password@ep-xxxx.region.aws.neon.tech/dbname",   # placeholder in the docs
    "postgresql://neurosense:pw@127.0.0.1:5432/neurosense",             # local database
    "postgresql://u:p@localhost/db", "postgresql://u:p@host/db",
    "DATABASE_URL=", "KAGGLE_API_TOKEN=", "use sk-abc as an example", "hf_ is the prefix",
])
def test_the_scanner_ignores_placeholders(harmless):
    assert scan_text(harmless) == []


def test_database_urls_are_allowed_in_tests_only():
    text = "postgresql://app_user:s3cretpass@ep-cool-name-1.eu-central-1.aws.neon.tech/neondb"
    assert scan_text(text, "tests/test_x.py") == []
    assert scan_text(text, "docs/notes.md") == ["database URL with a password"]


def test_env_values_are_extracted_without_noise(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\nSHORT=abc\nEMPTY=\nFLAG=true\nTOKEN=" + "z9" * 10 + "\n"
        "HF_REPO_ID=someone/public-models-repo\nOPENAI_MODEL=a-long-public-model-name\n"
        "DATABASE_URL=postgresql://me:" + "pw-" + "x" * 10 + "@ep-a.neon.tech/db\nAPI_KEY=\"" + "q" * 14 + "\"\n"
    )
    found = secret_values(env)
    assert set(found) == {"TOKEN", "DATABASE_URL", "DATABASE_URL (password)", "API_KEY"}  # public settings are left out
    assert found["DATABASE_URL (password)"] == "pw-" + "x" * 10


# ---- the repository -------------------------------------------------------------------------------
def git(*args: str) -> list[str]:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return [line for line in r.stdout.splitlines() if line]


@pytest.fixture(scope="module")
def repo_files() -> list[Path]:
    if not shutil.which("git") or subprocess.run(["git", "rev-parse"], cwd=ROOT, capture_output=True).returncode != 0:
        pytest.skip("not a git checkout")
    names = set(git("ls-files")) | set(git("ls-files", "--others", "--exclude-standard"))
    files = [ROOT / n for n in sorted(names) if (ROOT / n).is_file()]
    return [f for f in files if f.suffix.lower() not in SKIP_SUFFIXES and f.stat().st_size <= MAX_BYTES]


def test_env_is_ignored_and_never_tracked():
    if not shutil.which("git") or subprocess.run(["git", "rev-parse"], cwd=ROOT, capture_output=True).returncode != 0:
        pytest.skip("not a git checkout")
    assert ".env" not in git("ls-files")
    assert subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT).returncode == 0
    assert not [n for n in git("ls-files") if re.search(r"(^|/)\.env(\.(?!example$)[\w.-]+)?$", n)]


def test_no_tracked_or_new_file_contains_a_secret(repo_files):
    leaks = []
    for f in repo_files:
        rel = f.relative_to(ROOT).as_posix()
        for kind in scan_text(f.read_text(encoding="utf-8", errors="ignore"), rel):
            leaks.append(f"{rel}: {kind}")
    assert not leaks, "possible secrets in: " + "; ".join(leaks)


def test_no_value_from_the_local_env_appears_in_any_file(repo_files):
    values = secret_values(ROOT / ".env")
    if not values:
        pytest.skip("no local .env values to look for")
    leaks = []
    for f in repo_files:
        if f.name == ".env":
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        leaks += [f"{f.relative_to(ROOT).as_posix()} contains the value of {key}" for key, v in values.items() if v in text]
    assert not leaks, "; ".join(leaks)


def test_no_personal_email_address_is_hard_coded_in_code(repo_files):
    """A person's address must not end up in a User-Agent or any other request sent to a third party."""
    rx = re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|googlemail|yahoo|outlook|hotmail|icloud|proton(?:mail)?)\.[a-z]{2,}", re.I)
    code = {".py", ".ts", ".tsx", ".js", ".json", ".yml", ".yaml", ".toml", ".sh"}
    hits = [f.relative_to(ROOT).as_posix() for f in repo_files
            if f.suffix in code and rx.search(f.read_text(encoding="utf-8", errors="ignore"))]
    assert not hits, "personal email address in: " + ", ".join(hits)
