"""Static checks on the container setup: nothing private is copied, nothing the server needs is forgotten."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

import server

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
DOCKERIGNORE = (ROOT / ".dockerignore").read_text(encoding="utf-8")
NGINX = (ROOT / "website" / "nginx.conf").read_text(encoding="utf-8")


def copy_sources(dockerfile: str) -> list[str]:
    """Source paths of every COPY line (joining line continuations, ignoring --from and the destination)."""
    text = re.sub(r"\\\n\s*", " ", dockerfile)
    out: list[str] = []
    for line in text.splitlines():
        m = re.match(r"\s*COPY\s+(?:--\S+\s+)*(.+)", line)
        if m:
            *srcs, _dest = m.group(1).split()
            out += srcs
    return out


def local_imports(path: Path) -> set[str]:
    """Names of repo modules a file imports anywhere, including inside functions."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names.add(node.module.split(".")[0])
    return {n for n in names if (ROOT / f"{n}.py").exists() or (ROOT / n / "__init__.py").exists()}


def runtime_modules() -> set[str]:
    seen, todo = set(), ["server"]
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        path = ROOT / f"{name}.py"
        if path.exists():
            todo += list(local_imports(path))
    return seen


# ---- image contents -------------------------------------------------------------------------------
def test_every_copy_source_exists():
    for src in copy_sources(DOCKERFILE):
        assert (ROOT / src).exists(), f"COPY source missing: {src}"


def test_every_module_the_server_imports_is_copied_into_the_image():
    copied = set(copy_sources(DOCKERFILE))
    for mod in runtime_modules():
        package = (ROOT / mod / "__init__.py").exists()
        wanted = f"{mod}/" if package else f"{mod}.py"
        assert wanted in copied, f"'{mod}' is imported by the server but not copied in the Dockerfile"


def test_nothing_private_is_copied_into_the_image():
    for src in copy_sources(DOCKERFILE):
        if src in ("scripts/create_admin.py", "scripts/backup.py"):  # first admin and backups, run inside the container
            continue
        # knowledge/ is allowed: licence-checked public texts the assistant answers from (knowledge/SOURCES.md)
        assert not re.match(r"(\.env|data|report|tests|scripts|\.git)(/|$)", src), src
        assert not src.endswith((".pt", ".pth")) and "patient" not in src


def test_the_build_context_excludes_secrets_and_patient_data():
    lines = {l.strip() for l in DOCKERIGNORE.splitlines()}
    for must in (".env", ".env.*", "data", "report", "**/patient-reports", ".git", "website/node_modules"):
        assert must in lines, f".dockerignore should exclude {must}"


def test_the_image_runs_as_a_non_root_user_with_a_healthcheck():
    assert re.search(r"^USER app$", DOCKERFILE, re.M)
    assert "HEALTHCHECK" in DOCKERFILE and "/api/health" in DOCKERFILE
    assert "--reload" not in DOCKERFILE


def test_torch_comes_from_the_cpu_index_and_pins_match_the_environment():
    assert "download.pytorch.org/whl/cpu" in DOCKERFILE
    reqs = (ROOT / "requirements-server.txt").read_text(encoding="utf-8")
    for pkg in ("fastapi", "uvicorn", "python-multipart", "pydantic", "numpy", "scikit-learn", "reportlab", "psycopg"):
        assert re.search(rf"^{re.escape(pkg)}", reqs, re.M), pkg
    assert re.search(r"^websockets", reqs, re.M), "uvicorn needs websockets for the /ws endpoint"
    assert "opencv-python-headless" in reqs and "opencv-python==" not in reqs  # no GUI libraries in a server image


# ---- compose --------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def compose() -> dict:
    if not shutil.which("docker"):
        pytest.skip("docker CLI not installed")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("POSTGRES_", "DATABASE_URL", "ELEVENLABS", "HF_", "KAGGLE", "OPENAI", "AWS_"))}
    r = subprocess.run(["docker", "compose", "config", "--format", "json"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr  # also proves the file loads when POSTGRES_PASSWORD is not set
    return json.loads(r.stdout)


def test_compose_has_api_and_web_and_the_database_is_optional(compose):
    assert set(compose["services"]) == {"api", "web"}  # db only exists under the local-db profile
    assert compose["services"]["web"]["depends_on"]["api"]["condition"] == "service_healthy"


def test_the_api_container_only_receives_the_secrets_it_needs(compose):
    allowed = {"DATABASE_URL", "ELEVENLABS_API_KEY", "SCAN_MODEL_DIR", "FORWARDED_ALLOW_IPS", "AUTH_MODE", "COOKIE_SECURE",
               "OPENAI_API_KEY", "OPENAI_MODEL",
               # switches, not secrets: production start-up check, demo login, consent requirement
               "APP_ENV", "ALLOW_GUEST_LOGIN", "REQUIRE_CONSENT"}
    assert set(compose["services"]["api"]["environment"]) <= allowed


def test_ports_are_only_published_on_localhost(compose):
    for name, svc in compose["services"].items():
        for port in svc.get("ports", []):
            assert port.get("host_ip") == "127.0.0.1", f"{name} publishes {port} to every interface"


def test_the_scan_model_is_mounted_read_only_and_data_lives_in_a_volume(compose):
    mounts = {v["target"]: v for v in compose["services"]["api"]["volumes"]}
    assert mounts["/scan-model"]["read_only"] is True and mounts["/scan-model"]["type"] == "bind"
    assert mounts["/app/data"]["type"] == "volume"
    assert compose["services"]["api"]["environment"]["SCAN_MODEL_DIR"] == "/scan-model"


# ---- nginx and the front end ----------------------------------------------------------------------
def test_nginx_proxies_the_api_and_websockets():
    assert re.search(r"location /api/ \{[^}]*proxy_pass http://api:8000;", NGINX, re.S)
    assert re.search(r"location /ws/ \{[^}]*Upgrade \$http_upgrade;", NGINX, re.S)


def test_nginx_allows_the_largest_upload_the_api_accepts():
    m = re.search(r"client_max_body_size (\d+)m;", NGINX)
    assert m and int(m.group(1)) * 1024 * 1024 > server.MAX_UPLOAD_BYTES


def test_every_location_with_its_own_add_header_repeats_the_security_headers():
    """nginx drops inherited add_header in a location that defines one, which silently removed the headers."""
    assert "include /etc/nginx/security-headers.conf;" in NGINX.split("location", 1)[0]
    blocks = re.findall(r"location [^{]+\{(.*?)\n    \}", NGINX, re.S)
    assert len(blocks) >= 4
    for block in blocks:
        if "add_header" in block:
            assert "security-headers.conf" in block, block[:80]
    snippet = (ROOT / "website" / "security-headers.conf").read_text(encoding="utf-8")
    for header in ("X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy"):
        assert header in snippet
    assert "COPY security-headers.conf /etc/nginx/security-headers.conf" in (ROOT / "website" / "Dockerfile").read_text(encoding="utf-8")


def test_nginx_does_not_cache_the_app_shell_but_caches_hashed_assets():
    assert 'add_header Cache-Control "no-cache";' in NGINX
    assert "immutable" in NGINX


def test_the_front_end_defaults_to_the_same_origin():
    api_ts = (ROOT / "website" / "src" / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "VITE_API_URL ?? ''" in api_ts and "localhost:8000" not in api_ts


# ---- SCAN_MODEL_DIR -------------------------------------------------------------------------------
def test_scan_model_dir_overrides_the_models_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("SCAN_MODEL_DIR", str(tmp_path))
    assert server._resolve_scan_paths() is None  # empty folder: no model
    (tmp_path / "brain_scan_classifier.pt").write_bytes(b"x")
    model, meta = server._resolve_scan_paths()
    assert model == tmp_path / "brain_scan_classifier.pt" and meta == tmp_path / "brain_scan_classifier_meta.json"


def test_without_the_override_the_repo_models_folder_is_used(monkeypatch):
    monkeypatch.delenv("SCAN_MODEL_DIR", raising=False)
    result = server._resolve_scan_paths()
    assert result is None or result[0].parent == server.BASE_DIR / "models"


def test_the_container_has_the_demo_login_off_and_consent_on_by_default(compose):
    env = compose["services"]["api"]["environment"]
    assert env["ALLOW_GUEST_LOGIN"] == "0" and env["REQUIRE_CONSENT"] == "1"


# ---- production override ----------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def prod() -> dict:
    if not shutil.which("docker"):
        pytest.skip("docker CLI not installed")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("POSTGRES_", "DATABASE_URL", "ELEVENLABS", "HF_", "KAGGLE", "OPENAI", "AWS_"))}
    env["SITE_DOMAIN"] = "staging.example.com"
    r = subprocess.run(["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.prod.yml", "config", "--format", "json"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_production_forces_the_safe_settings(prod):
    env = prod["services"]["api"]["environment"]
    assert env["APP_ENV"] == "production" and env["COOKIE_SECURE"] == "1"
    assert env["ALLOW_GUEST_LOGIN"] == "0" and env["REQUIRE_CONSENT"] == "1"


def test_production_only_exposes_https_through_caddy(prod):
    assert {p["published"] for p in prod["services"]["caddy"]["ports"]} == {"80", "443"}
    for name in ("api", "web"):
        assert all(p.get("host_ip") == "127.0.0.1" for p in prod["services"][name].get("ports", []))


def test_production_needs_a_domain():
    if not shutil.which("docker"):
        pytest.skip("docker CLI not installed")
    env = {k: v for k, v in os.environ.items() if k != "SITE_DOMAIN"}
    r = subprocess.run(["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.prod.yml", "config"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "SITE_DOMAIN" in r.stderr


def test_the_backup_script_is_in_the_image():
    assert "scripts/backup.py" in (ROOT / "Dockerfile").read_text(encoding="utf-8")
