import json
import platform
import shutil
import subprocess
import unittest
from pathlib import Path

import yaml


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CI_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml"
CLEANUP_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "actions-cleanup.yml"
COMPOSE_FILE = REPOSITORY_ROOT / "docker-compose.yml"
ACCEPTANCE_COMPOSE_FILE = REPOSITORY_ROOT / "docker-compose.acceptance.yml"
WEEK12_SECURITY_IMAGES_COMPOSE_FILE = (
    REPOSITORY_ROOT / "docker-compose.week12-security-images.yml"
)
FRONTEND_DOCKERFILE = REPOSITORY_ROOT / "ml-platform" / "frontend" / "Dockerfile"
NPM_AUDIT_EXCEPTION = (
    REPOSITORY_ROOT / ".github" / "contracts" / "react-router-rsc-mode-exception.json"
)
PIP_AUDIT_EXCEPTION = (
    REPOSITORY_ROOT / ".github" / "contracts" / "cryptography-pkcs7-mlflow-exception.json"
)
PRODUCTION_INFRASTRUCTURE = (
    REPOSITORY_ROOT / ".github" / "contracts" / "PRODUCTION_INFRASTRUCTURE.md"
)
USER_GUIDE = REPOSITORY_ROOT / ".github" / "contracts" / "USER_GUIDE.md"
NOTIFICATION_STACK_TEST = (
    REPOSITORY_ROOT / "ml-platform" / "backend" / "tests" / "test_notification_production_stack.py"
)
BACKEND_REQUIREMENTS = REPOSITORY_ROOT / "ml-platform" / "backend" / "requirements.txt"
PRODUCTION_SECRETS_SCRIPT = (
    REPOSITORY_ROOT / "ml-platform" / "scripts" / "prepare-production-secrets.sh"
)
LEGACY_CPU_COMPOSE_FILE = REPOSITORY_ROOT / "packaging" / "docker-compose.legacy-cpu.yml"
UBUNTU_INSTALL_SCRIPT = REPOSITORY_ROOT / "packaging" / "install-ubuntu.sh"
UBUNTU_INSTALL_README = REPOSITORY_ROOT / "packaging" / "README-UBUNTU.md"
LEGACY_ANNOTATOR_FRONTEND_DOCKERFILE = (
    REPOSITORY_ROOT / "ml-platform" / "annotator" / "frontend" / "Dockerfile.legacy-cpu"
)
PRODUCTION_PYTHON_DOCKERFILES = (
    REPOSITORY_ROOT / "ml-platform" / "backend" / "Dockerfile",
    REPOSITORY_ROOT / "ml-platform" / "backend" / "Dockerfile.worker",
    REPOSITORY_ROOT / "ml-platform" / "backend" / "Dockerfile.inference",
    REPOSITORY_ROOT / "ml-platform" / "backend" / "Dockerfile.tensorboard",
    REPOSITORY_ROOT / "ml-platform" / "backend" / "Dockerfile.mlflow",
)
CI_BUILT_BACKEND_DOCKERFILES = PRODUCTION_PYTHON_DOCKERFILES[:4]
MINIO_IMAGE = "cgr.dev/chainguard/minio@sha256:bd014394a80898e68c149f2311fdf8d5a2c2f3bb2c33b9327ae6d02b4b065ae1"
MINIO_CLIENT_IMAGE = "cgr.dev/chainguard/minio-client@sha256:b8b144ab34694ecea25aa352c4be9de4c26ee2a02701521dce02ee5593c57338"


def load_workflow_contract(path: Path) -> dict:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


class TestProductionIntegrationWorkflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = CI_WORKFLOW.read_text(encoding="utf-8")

    def test_backend_build_excludes_versioned_local_virtualenvs(self):
        dockerignore = BACKEND_REQUIREMENTS.with_name(".dockerignore")
        patterns = dockerignore.read_text(encoding="utf-8").splitlines()
        self.assertIn(".venv*/", patterns)
        self.assertNotIn("!.venv311/", patterns)

    def test_ci_workflow_contains_no_aliyun_references(self):
        forbidden = (
            "aliyun",
            "alibaba",
            "阿里云",
            "aliyuncs",
            "mirrors.aliyun",
            "registry.aliyun",
            "oss.aliyun",
            "cr.aliyun",
            "alibabacloud",
        )
        workflow = self.workflow.casefold()
        for marker in forbidden:
            with self.subTest(marker=marker):
                self.assertNotIn(marker.casefold(), workflow)

    def test_production_python_dockerfiles_use_default_pypi_index(self):
        for dockerfile in PRODUCTION_PYTHON_DOCKERFILES:
            content = dockerfile.read_text(encoding="utf-8").casefold()
            with self.subTest(dockerfile=dockerfile.name):
                self.assertNotIn("aliyun", content)
                self.assertNotIn("--index-url", content)
                self.assertNotIn("pip config set global.index-url", content)

    def test_compose_runtime_contains_no_aliyun_references(self):
        forbidden = (
            "aliyun",
            "alibaba",
            "阿里云",
            "aliyuncs",
            "mirrors.aliyun",
            "registry.aliyun",
            "oss.aliyun",
            "cr.aliyun",
            "alibabacloud",
        )
        for compose_file in (
            COMPOSE_FILE,
            ACCEPTANCE_COMPOSE_FILE,
            WEEK12_SECURITY_IMAGES_COMPOSE_FILE,
        ):
            content = compose_file.read_text(encoding="utf-8").casefold()
            for marker in forbidden:
                with self.subTest(file=compose_file.name, marker=marker):
                    self.assertNotIn(marker.casefold(), content)

    def test_isolated_browser_origin_matches_backend_and_readiness(self):
        job = yaml.safe_load(self.workflow)["jobs"]["browser-acceptance"]
        compose = yaml.safe_load(ACCEPTANCE_COMPOSE_FILE.read_text(encoding="utf-8"))
        self.assertEqual(
            compose["services"]["backend"]["environment"].get("FRONTEND_ORIGIN"),
            "${WEEK12_ACCEPTANCE_BASE_URL:-http://localhost:5173}",
        )
        start = next(
            step for step in job["steps"]
            if step.get("name") == "Start isolated browser acceptance stack"
        )
        self.assertIn('--header "Origin: ${WEEK12_ACCEPTANCE_BASE_URL}"', start["run"])
        self.assertNotIn("restart backend", start["run"])

        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from app.middleware.security import RequestSecurityMiddleware

        app = FastAPI()
        app.add_middleware(
            RequestSecurityMiddleware,
            allowed_origins=frozenset({job["env"]["WEEK12_ACCEPTANCE_BASE_URL"]}),
        )

        @app.post("/api/auth/login", status_code=204)
        def login_boundary():
            return None

        with TestClient(app) as client:
            self.assertEqual(
                client.post(
                    "/api/auth/login",
                    headers={"Origin": job["env"]["WEEK12_ACCEPTANCE_BASE_URL"]},
                ).status_code,
                204,
            )
            rejected = client.post(
                "/api/auth/login", headers={"Origin": "https://untrusted.invalid"}
            )
            self.assertEqual(rejected.status_code, 403)
            self.assertEqual(rejected.json()["detail"]["code"], "CORS_ORIGIN_FORBIDDEN")

    def test_worker_startup_waits_for_ready_log_without_control_probe(self):
        worker_step = self.workflow.split(
            "- name: Start Celery worker (one automatic retry)",
            maxsplit=1,
        )[1].split("- name: Run production integration tests", maxsplit=1)[0]

        # 等待判据只认 ready 日志，不引入 celery inspect 控制探针
        self.assertIn('grep -q " ready\\." "$RUNNER_TEMP/celery.log"', worker_step)
        self.assertNotIn("inspect", worker_step)
        # 2026-10-27 起允许 worker 死亡后自动重拉一次（runner 环境抖动），且仅一次
        self.assertEqual(worker_step.count("start_worker"), 3)
        self.assertEqual(worker_step.count("nohup celery"), 1)

    def test_python_security_stack_uses_skinny_mlflow_and_fixed_cryptography_without_exception(self):
        requirements = BACKEND_REQUIREMENTS.read_text(encoding="utf-8")
        self.assertIn("cryptography==50.0.*", requirements)
        # 2026-12-28 CVE-2026-150441 修复：mlflow-skinny 3.15.2 → 3.18.*
        # （trivy-fs 门禁周日全量实证；3.18 为上游修复版）
        self.assertIn("mlflow-skinny==3.18.*", requirements)
        self.assertNotIn("mlflow==3.15.*", requirements)
        self.assertNotIn("mlflow-skinny==3.15.*", requirements)

        security_job = yaml.safe_load(self.workflow)["jobs"]["security-release-verification"]
        rendered_steps = "\n".join(str(step.get("run", "")) for step in security_job["steps"])
        self.assertNotIn("--pip-audit-exception", rendered_steps)
        self.assertFalse(PIP_AUDIT_EXCEPTION.exists())

    def test_ci_downloaded_tools_use_pinned_verified_release_assets(self):
        parsed = yaml.safe_load(self.workflow)
        production_steps = parsed["jobs"]["production-integration"]["steps"]
        verification_steps = parsed["jobs"]["security-release-verification"]["steps"]
        minio = next(step for step in production_steps if step.get("name") == "Create MinIO bucket")
        scanners = next(
            step for step in verification_steps if step.get("name") == "Install security scanners"
        )
        minio_script = minio["run"]
        scanner_script = scanners["run"]
        curl_flags = "--proto '=https' --tlsv1.2 --fail --location --silent --show-error"

        self.assertNotIn("raw.githubusercontent.com", self.workflow)
        self.assertNotRegex(self.workflow, r"curl[^\n|]*\|\s*(?:ba)?sh\b")
        self.assertNotRegex(self.workflow, r"/(?:main|master)/[^\s]*install(?:\.sh)?")
        self.assertNotIn("/tmp/mc", self.workflow)

        expected_downloads = (
            (
                scanner_script,
                "https://github.com/aquasecurity/trivy/releases/download/v0.73.0/"
                "trivy_0.73.0_Linux-64bit.tar.gz",
                "2edd39da482bb4e9831962487b68f68e3928ec3137794757f54d00383d79547b",
                "trivy_0.73.0_Linux-64bit.tar.gz",
            ),
            (
                scanner_script,
                "https://github.com/gitleaks/gitleaks/releases/download/v8.24.2/"
                "gitleaks_8.24.2_linux_x64.tar.gz",
                "fa0500f6b7e41d28791ebc680f5dd9899cd42b58629218a5f041efa899151a8e",
                "gitleaks_8.24.2_linux_x64.tar.gz",
            ),
            (
                minio_script,
                "https://github.com/minio/mc/releases/download/RELEASE.2025-08-13T08-35-41Z/"
                "mc.linux-amd64.RELEASE.2025-08-13T08-35-41Z",
                "01f866e9c5f9b87c2b09116fa5d7c06695b106242d829a8bb32990c00312e891",
                "mc.linux-amd64.RELEASE.2025-08-13T08-35-41Z",
            ),
        )
        for script, url, checksum, filename in expected_downloads:
            with self.subTest(asset=filename):
                self.assertIn(f"curl {curl_flags}", script)
                self.assertIn(url, script)
                self.assertIn(checksum, script)
                download_index = script.index(url)
                checksum_index = script.index("sha256sum --check --strict", download_index)
                self.assertLess(download_index, checksum_index)
                if filename.endswith("tar.gz"):
                    self.assertLess(checksum_index, script.index("tar -xzf", checksum_index))
                else:
                    self.assertLess(checksum_index, script.index("chmod +x", checksum_index))

        self.assertIn('mkdir -p "$RUNNER_TEMP/bin"', scanner_script)
        self.assertIn('mkdir -p "$RUNNER_TEMP/bin"', minio_script)
        self.assertIn(
            'tar -xzf "$trivy_archive" -C "$RUNNER_TEMP/bin" trivy',
            scanner_script,
        )
        self.assertIn(
            'tar -xzf "$gitleaks_archive" -C "$RUNNER_TEMP/bin" gitleaks',
            scanner_script,
        )
        self.assertIn(
            'trivy_version="$("$RUNNER_TEMP/bin/trivy" --version | '
            "sed -n '1s/^Version: //p')\"",
            scanner_script,
        )
        self.assertIn('test "$trivy_version" = "0.73.0"', scanner_script)
        self.assertIn(
            'gitleaks_version="$("$RUNNER_TEMP/bin/gitleaks" version)"',
            scanner_script,
        )
        self.assertIn('test "$gitleaks_version" = "8.24.2"', scanner_script)
        self.assertIn(
            'mc_version="$("$RUNNER_TEMP/bin/mc" --version | '
            "awk 'NR == 1 { print $3 }')\"",
            minio_script,
        )
        self.assertIn(
            'test "$mc_version" = "RELEASE.2025-08-13T08-35-41Z"',
            minio_script,
        )

    def test_failure_evidence_scan_uses_runner_available_grep(self):
        evidence_step = self.workflow.split(
            "- name: Scan and upload production failure evidence",
            maxsplit=1,
        )[1].split("- name: Upload production failure evidence", maxsplit=1)[0]

        self.assertIn("grep -Eni", evidence_step)
        self.assertNotIn("rg -n", evidence_step)

    def test_failure_evidence_redaction_passes_extended_regex_as_a_sed_option(self):
        parsed = yaml.safe_load(self.workflow)
        expected_steps = (
            ("production-integration", "Scan and upload production failure evidence"),
            ("experiment-integration", "Collect redacted experiment failure evidence"),
        )

        for job_name, step_name in expected_steps:
            with self.subTest(job=job_name):
                steps = parsed["jobs"][job_name]["steps"]
                script = next(step for step in steps if step.get("name") == step_name)["run"]
                self.assertIn("sed -E -i", script)
                self.assertIn("-e 's/mli_[A-Za-z0-9_-]+/[redacted]/g'", script)
                self.assertNotIn("-E 's/mli_[A-Za-z0-9_-]+/[redacted]/g'", script)

    def test_experiment_integration_declares_compose_required_runtime_secret(self):
        experiment_job = yaml.safe_load(self.workflow)["jobs"]["experiment-integration"]

        self.assertIn("INFERENCE_INTERNAL_SECRET", experiment_job["env"])

    def test_container_notification_keys_are_owned_by_the_non_root_runtime(self):
        jobs = yaml.safe_load(self.workflow)["jobs"]
        expected_steps = (
            ("experiment-integration", "Generate notification test key"),
            ("security-release-verification", "Run frozen-stack web security gate"),
        )

        for job_name, step_name in expected_steps:
            with self.subTest(job=job_name):
                step = next(
                    step
                    for step in jobs[job_name]["steps"]
                    if step.get("name") == step_name
                )
                self.assertIn(
                    'sudo chown 1000:1000 "$NOTIFICATION_CRYPTO_SECRET_FILE"',
                    step["run"],
                )
                self.assertIn(
                    'sudo chmod 0400 "$NOTIFICATION_CRYPTO_SECRET_FILE"',
                    step["run"],
                )

        experiment_evidence = next(
            step
            for step in jobs["experiment-integration"]["steps"]
            if step.get("name") == "Collect redacted experiment failure evidence"
        )
        self.assertIn(
            'sudo cat "$NOTIFICATION_CRYPTO_SECRET_FILE"',
            experiment_evidence["run"],
        )
        experiment_stop = next(
            step
            for step in jobs["experiment-integration"]["steps"]
            if step.get("name") == "Stop production experiment stack"
        )
        self.assertIn(
            'sudo rm -f "$NOTIFICATION_CRYPTO_SECRET_FILE"',
            experiment_stop["run"],
        )

    def test_production_integration_declares_runtime_url_for_production_settings(self):
        production_job = yaml.safe_load(self.workflow)["jobs"]["production-integration"]

        self.assertIn("INFERENCE_RUNTIME_URL", production_job["env"])

    def test_notification_stack_uses_a_secret_file_and_isolates_controlled_mailpit(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        secret = compose["secrets"]["notification_master_key"]
        self.assertIn("file", secret)
        self.assertNotIn("NOTIFICATION_MASTER_KEY", str(secret))

        for service_name in ("migrate", "backend", "worker", "scheduler", "inference-runtime", "kafka-ingest"):
            with self.subTest(service=service_name):
                service = compose["services"][service_name]
                self.assertEqual(
                    service["environment"]["NOTIFICATION_MASTER_KEY_FILE"],
                    "/run/secrets/notification_master_key",
                )
                self.assertIn("notification_master_key", service["secrets"])

        self.assertNotIn("mailpit", compose["services"])
        self.assertNotEqual(
            compose["services"]["backend"]["environment"]["SMTP_HOST"],
            "${SMTP_HOST:-mailpit}",
        )

        acceptance = yaml.safe_load(ACCEPTANCE_COMPOSE_FILE.read_text(encoding="utf-8"))
        mailpit = acceptance["services"]["mailpit"]
        self.assertEqual(mailpit["expose"], ["1025", "8025"])
        self.assertIn("readyz", " ".join(mailpit["healthcheck"]["test"]))
        for service_name in ("backend", "worker", "scheduler"):
            with self.subTest(service=service_name):
                self.assertEqual(
                    acceptance["services"][service_name]["environment"]["SMTP_HOST"],
                    "mailpit",
                )
                self.assertEqual(
                    acceptance["services"][service_name]["depends_on"]["mailpit"]["condition"],
                    "service_healthy",
                )
        self.assertEqual(
            acceptance["services"]["backend"]["environment"]["NOTIFICATION_TEST_SMTP_API_URL"],
            "http://mailpit:8025/api/v1/messages",
        )

    def test_production_secret_bootstrap_has_a_safe_default_and_preserves_existing_key(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        script = PRODUCTION_SECRETS_SCRIPT.read_text(encoding="utf-8")

        self.assertEqual(
            compose["secrets"]["notification_master_key"]["file"],
            "${NOTIFICATION_CRYPTO_SECRET_FILE:-./secrets/notification_master_key}",
        )
        self.assertIn('DEFAULT_SECRET_PATH="./secrets/notification_master_key"', script)
        self.assertIn("umask 077", script)
        self.assertIn('if [[ ! -d "$key_dir" ]]; then', script)
        self.assertIn('if [[ ! -s "$key_file" ]]; then', script)
        self.assertIn("openssl rand -base64 32", script)
        self.assertIn('Existing notification key preserved', script)
        # 补齐路线 D8：LLM 档案 / 数据源口令主密钥纳入 production 必填校验，
        # 密钥准备脚本负责补键（缺失或为空生成、非空保留）
        self.assertIn("ensure_master_key LLM_MASTER_KEY", script)
        self.assertIn("ensure_master_key DATASOURCE_MASTER_KEY", script)

    def test_every_production_service_receives_all_required_master_keys(self):
        """每个 production 模式服务都要收齐三把 Fernet 主密钥的环境注入。

        缺任何一把，该容器导入应用配置即被 Settings 校验拒绝——与 2026-11-18
        「worker 缺 LLM 主密钥、force-recreate 后智能体全挂」是同一事故形态。
        """
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        services = compose["services"]
        required = {
            "LLM_MASTER_KEY": "${LLM_MASTER_KEY:-}",
            "DATASOURCE_MASTER_KEY": "${DATASOURCE_MASTER_KEY:-}",
            "NOTIFICATION_MASTER_KEY_FILE": "/run/secrets/notification_master_key",
        }
        production_services = sorted(
            name
            for name, service in services.items()
            if (service.get("environment") or {}).get("APP_MODE") == "production"
        )
        self.assertEqual(
            production_services,
            # F5（B1-07/D48）：kafka-ingest 是可选 profile 的生产服务——
            # 继承 production-environment（含三把必填密钥），默认栈不含它
            ["backend", "inference-runtime", "kafka-ingest", "migrate", "scheduler", "worker"],
        )
        for service_name in production_services:
            environment = services[service_name]["environment"]
            for key, expected in required.items():
                with self.subTest(service=service_name, key=key):
                    self.assertEqual(environment.get(key), expected)

    def test_ci_generates_required_master_keys_at_runtime(self):
        """CI 的生产栈作业运行期生成两把主密钥并经 GITHUB_ENV 下发。

        compose 用 ${VAR:-} 插值读取；工作流里不出现任何主密钥字面量
        （gitleaks 零命中，证据脱敏无需追加规则）。
        〔修订 2026-11-27〕冻结栈门禁步骤改为「shell 内生成并 export +
        追加 GITHUB_ENV」——GITHUB_ENV 只对后续步骤生效，同一步骤内
        compose up 读不到曾致 migrate 崩溃（run 45993859247 兜底日志定位）。
        断言按新形态：生成调用在步骤 run 内出现。
        """
        workflow_text = CI_WORKFLOW.read_text(encoding="utf-8")
        generation = "DATASOURCE_MASTER_KEY={Fernet.generate_key().decode()}"
        self.assertIn("LLM_MASTER_KEY={Fernet.generate_key().decode()}", workflow_text)
        jobs = yaml.safe_load(workflow_text)["jobs"]
        for job_name in (
            "production-integration",
            "browser-acceptance",
            "experiment-integration",
            "security-release-verification",
        ):
            job = jobs[job_name]
            with self.subTest(job=job_name):
                self.assertNotIn("LLM_MASTER_KEY", job.get("env") or {})
                self.assertNotIn("DATASOURCE_MASTER_KEY", job.get("env") or {})
                # 运行期生成（形态可为 GITHUB_ENV 写入或 shell export，均无字面量）
                self.assertTrue(
                    any(
                        ("Fernet.generate_key" in (step.get("run") or ""))
                        and (generation in (step.get("run") or "")
                             or "LLM_MASTER_KEY=" in (step.get("run") or ""))
                        for step in job["steps"]
                    )
                )

    @unittest.skipUnless(
        platform.system() != "Windows" and shutil.which("bash"),
        "a Linux Bash runtime is required for deployment script verification",
    )
    def test_production_secret_bootstrap_generates_and_preserves_a_fernet_key(self):
        script = r'''set -Eeuo pipefail
root="$(pwd)"
temp_dir="$(mktemp -d)"
trap 'rm -rf "$temp_dir"' EXIT
env_file="$temp_dir/.env"
key_file="$temp_dir/generated/secrets/notification_master_key"
printf 'NOTIFICATION_CRYPTO_SECRET_FILE=%s\n' "$key_file" > "$env_file"
# 既有非空 LLM 主密钥必须原样保留；为空的数据源主密钥必须被补齐
existing_llm_key="$(openssl rand -base64 32 | tr '+/' '-_' | tr -d '\n')"
printf 'LLM_MASTER_KEY=%s\n' "$existing_llm_key" >> "$env_file"
printf 'DATASOURCE_MASTER_KEY=\n' >> "$env_file"
ENV_FILE="$env_file" bash "$root/ml-platform/scripts/prepare-production-secrets.sh"
test -s "$key_file"
test "$(wc -c < "$key_file")" -eq 44
first_hash="$(sha256sum "$key_file" | awk '{print $1}')"
# Fernet 密钥以 = 结尾，取值须用 substr（-F= 会吃掉结尾的 =）
env_key() { awk -v key="$1" '$0 ~ "^" key "=" { print substr($0, index($0, "=") + 1); exit }' "$env_file"; }
test "$(env_key LLM_MASTER_KEY)" = "$existing_llm_key"
datasource_key="$(env_key DATASOURCE_MASTER_KEY)"
test "${#datasource_key}" -eq 44
ENV_FILE="$env_file" bash "$root/ml-platform/scripts/prepare-production-secrets.sh"
second_hash="$(sha256sum "$key_file" | awk '{print $1}')"
test "$first_hash" = "$second_hash"
# 二次执行：已补齐的两把主密钥不再变化
test "$(env_key DATASOURCE_MASTER_KEY)" = "$datasource_key"
test "$(env_key LLM_MASTER_KEY)" = "$existing_llm_key"
'''
        result = subprocess.run(
            ["bash", "-s"],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            check=False,
            input=script.encode("utf-8"),
        )

        self.assertEqual(
            result.returncode,
            0,
            (result.stdout + result.stderr).decode("utf-8", errors="replace"),
        )

    def test_compose_uses_public_minio_images_and_mlflow_pypi_fallback(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))

        self.assertEqual(compose["services"]["minio"]["image"], MINIO_IMAGE)
        self.assertEqual(compose["services"]["minio-init"]["image"], MINIO_CLIENT_IMAGE)
        self.assertEqual(compose["services"]["minio-init"]["entrypoint"], ["/usr/bin/mc"])
        self.assertEqual(
            compose["services"]["minio-init"]["command"],
            ["mb", "--ignore-existing", "local/${MINIO_BUCKET:-ml-platform}"],
        )
        self.assertEqual(compose["services"]["minio-init"]["restart"], "on-failure")
        mlflow = compose["services"]["mlflow"]
        self.assertEqual(mlflow["image"], "ghcr.io/mlflow/mlflow:v3.15.0")
        self.assertNotIn("build", mlflow)
        self.assertIn("MLFLOW_WHEEL_DIR", mlflow["volumes"][0])
        self.assertIn("/opt/mlflow-wheel", mlflow["volumes"][0])
        self.assertIn(
            "pip install --no-deps psycopg==3.3.5 psycopg-binary==3.3.5",
            mlflow["command"][2],
        )

    def test_long_running_services_restart_after_host_reboot(self):
        # scheduler（celery beat）曾缺重启策略：WSL/守护进程重启后唯独它不回来，
        # 智能体僵尸清扫等周期任务静默停摆，中断的任务永远挂在 running
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        for name in ("backend", "worker", "scheduler", "frontend", "nginx"):
            self.assertEqual(compose["services"][name].get("restart"), "unless-stopped", name)

    def test_production_package_passes_public_frontend_origin_to_backend(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        backend_environment = compose["services"]["backend"]["environment"]
        self.assertEqual(
            backend_environment["FRONTEND_ORIGIN"],
            "${FRONTEND_ORIGIN:-http://localhost:5173}",
        )
        self.assertEqual(
            backend_environment["FRONTEND_ORIGIN_ALIASES"],
            "${FRONTEND_ORIGIN_ALIASES:-}",
        )

        installer = UBUNTU_INSTALL_SCRIPT.read_text(encoding="utf-8")
        readme = UBUNTU_INSTALL_README.read_text(encoding="utf-8")
        self.assertIn('PUBLIC_ORIGIN="${PUBLIC_ORIGIN:-}"', installer)
        self.assertIn('set_env_value FRONTEND_ORIGIN "$PUBLIC_ORIGIN"', installer)
        self.assertIn("PUBLIC_ORIGIN=http://SERVER_PUBLIC_IP:5175", readme)

    def test_legacy_package_builds_annotator_frontend_from_source(self):
        compose = LEGACY_CPU_COMPOSE_FILE.read_text(encoding="utf-8")
        dockerfile = LEGACY_ANNOTATOR_FRONTEND_DOCKERFILE

        self.assertTrue(
            dockerfile.exists(),
            "the legacy package must build the annotator frontend from checked-in source",
        )
        service_block = compose.split("  annotator-frontend:", 1)[1].split(
            "\n  worker:", 1
        )[0]
        self.assertIn("dockerfile: Dockerfile.legacy-cpu", service_block)
        self.assertIn("NPM_REGISTRY", service_block)

        content = dockerfile.read_text(encoding="utf-8")
        self.assertIn("FROM node:20-bookworm-slim AS build", content)
        self.assertIn("COPY package*.json ./", content)
        self.assertIn("npm ci", content)
        self.assertIn("npm run build", content)
        self.assertIn("COPY --from=build /app/dist /usr/share/nginx/html", content)
        self.assertNotIn("COPY dist /usr/share/nginx/html", content)

    def test_legacy_package_exposes_the_annotator_portal(self):
        compose = LEGACY_CPU_COMPOSE_FILE.read_text(encoding="utf-8")
        readme = UBUNTU_INSTALL_README.read_text(encoding="utf-8")
        installer = UBUNTU_INSTALL_SCRIPT.read_text(encoding="utf-8")

        service_block = compose.split("  annotator-frontend:", 1)[1].split(
            "\n  worker:", 1
        )[0]
        self.assertIn(
            '"${ANNOTATOR_BIND_ADDRESS:-0.0.0.0}:${ANNOTATOR_PORT:-8443}:80"',
            service_block,
        )
        self.assertIn("sudo ufw allow 8443/tcp", readme)
        self.assertIn('ANNOTATOR_BIND_ADDRESS="${ANNOTATOR_BIND_ADDRESS:-}"', installer)
        self.assertIn('set_env_value ANNOTATOR_BIND_ADDRESS "0.0.0.0"', installer)

    def test_legacy_minio_healthcheck_uses_http_readiness_probe(self):
        compose = LEGACY_CPU_COMPOSE_FILE.read_text(encoding="utf-8")
        minio_block = compose.split("  minio:", 1)[1].split(
            "  minio-init:", 1
        )[0]
        minio_init_block = compose.split("  minio-init:", 1)[1].split(
            "  migrate:", 1
        )[0]

        self.assertIn('healthcheck:', minio_block)
        self.assertIn(
            'test: ["CMD", "curl", "-fsS", "http://127.0.0.1:9000/minio/health/ready"]',
            minio_block,
        )
        self.assertIn('interval: 30s', minio_block)
        self.assertIn('timeout: 10s', minio_block)
        self.assertIn('retries: 3', minio_block)
        self.assertIn('start_period: 30s', minio_block)
        self.assertNotIn('mc ready local', minio_block)
        self.assertIn('condition: service_healthy', minio_init_block)
        self.assertIn('mc alias set local http://minio:9000', minio_init_block)
        self.assertIn('mc mb --ignore-existing local/$${MINIO_BUCKET:-ml-platform}', minio_init_block)

    def test_legacy_package_repairs_bind_mounted_upload_permissions(self):
        installer = UBUNTU_INSTALL_SCRIPT.read_text(encoding="utf-8")
        readme = UBUNTU_INSTALL_README.read_text(encoding="utf-8")
        storage_script = REPOSITORY_ROOT / "packaging" / "prepare-production-storage.sh"

        self.assertTrue(storage_script.exists())
        self.assertIn("prepare-production-storage.sh", installer)
        storage = storage_script.read_text(encoding="utf-8")
        self.assertIn("--user 0:0", storage)
        self.assertIn("chown -R 1000:1000 /app/app/uploads", storage)
        self.assertIn("uploads", readme)

    def test_primary_compose_passes_smtp_authentication_without_literal_credentials(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))

        for service_name in ("migrate", "backend", "worker", "scheduler"):
            with self.subTest(service=service_name):
                environment = compose["services"][service_name]["environment"]
                self.assertEqual(environment["SMTP_USERNAME"], "${SMTP_USERNAME:-}")
                self.assertEqual(environment["SMTP_PASSWORD"], "${SMTP_PASSWORD:-}")

    def test_week11_12_ci_installs_and_executes_real_redacted_security_scanners(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["security-release-verification"]
        steps = job["steps"]
        install = next(
            step for step in steps if step.get("name") == "Install security scanners"
        )
        scan = next(step for step in steps if step.get("name") == "Run security scans")

        self.assertIn("pip-audit==2.", install["run"])
        self.assertIn("bandit==1.", install["run"])
        self.assertIn("v0.73.0", install["run"])
        self.assertIn("v8.24.2", install["run"])
        self.assertEqual(
            scan["env"]["ACCEPTANCE_IMAGE"],
            "ml-platform-backend:week11-12-${{ github.sha }}",
        )
        self.assertIn("tools.security_scans all", scan["run"])
        self.assertIn("--npm-audit-exception", scan["run"])
        self.assertNotIn("--pip-audit-exception", scan["run"])
        self.assertNotIn("cryptography-pkcs7-mlflow-exception.json", scan["run"])
        self.assertIn("security/security.json", scan["run"])

    def test_week11_12_ci_builds_and_scans_every_production_python_image_from_the_commit(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["security-release-verification"]
        steps = job["steps"]
        build = next(
            step
            for step in steps
            if step.get("name") == "Build production images for security scan"
        )
        scan = next(step for step in steps if step.get("name") == "Run security scans")

        self.assertIn("docker/setup-buildx-action@v3", [step.get("uses") for step in steps])
        self.assertIn("for image in backend worker inference tensorboard", build["run"])
        self.assertIn("ml-platform-${image}:week11-12-${GITHUB_SHA}", build["run"])
        self.assertIn("ACCEPTANCE_ADDITIONAL_IMAGES", scan["env"])
        self.assertIn("ml-platform-worker:week11-12-${{ github.sha }}", scan["env"]["ACCEPTANCE_ADDITIONAL_IMAGES"])
        self.assertIn("ml-platform-inference:week11-12-${{ github.sha }}", scan["env"]["ACCEPTANCE_ADDITIONAL_IMAGES"])
        self.assertIn("ml-platform-tensorboard:week11-12-${{ github.sha }}", scan["env"]["ACCEPTANCE_ADDITIONAL_IMAGES"])
        self.assertIn('dockerfile="Dockerfile"', build["run"])
        self.assertIn('dockerfile="Dockerfile.$image"', build["run"])
        self.assertIn("docker buildx build", build["run"])
        self.assertIn("--load", build["run"])
        self.assertIn("--cache-from type=gha,scope=week11-12-${image}", build["run"])
        self.assertIn("--cache-to type=gha,mode=max,scope=week11-12-${image}", build["run"])
        self.assertIn('-f "$dockerfile"', build["run"])
        self.assertIn("docker image inspect", build["run"])
        self.assertIn("ACCEPTANCE_IMAGE_DIGEST", build["run"])
        self.assertIn("ACCEPTANCE_ADDITIONAL_IMAGES", scan["env"])
        self.assertIn("ACCEPTANCE_SOURCE_COMMIT", scan["env"])
        self.assertEqual(scan["env"]["ACCEPTANCE_SOURCE_COMMIT"], "${{ github.sha }}")

    def test_week11_12_frozen_stack_uses_the_exact_scanned_images_without_rebuild(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["security-release-verification"]
        steps = job["steps"]
        build = next(
            step
            for step in steps
            if step.get("name") == "Build production images for security scan"
        )
        frozen_stack = next(
            step for step in steps if step.get("name") == "Run frozen-stack web security gate"
        )

        self.assertEqual(
            job["env"].get("COMPOSE_FILE"),
            "docker-compose.yml:docker-compose.week12-security-images.yml",
        )
        expected_images = {
            "WEEK12_BACKEND_IMAGE": "ml-platform-backend:week11-12-${{ github.sha }}",
            "WEEK12_WORKER_IMAGE": "ml-platform-worker:week11-12-${{ github.sha }}",
            "WEEK12_INFERENCE_IMAGE": "ml-platform-inference:week11-12-${{ github.sha }}",
            "WEEK12_TENSORBOARD_IMAGE": "ml-platform-tensorboard:week11-12-${{ github.sha }}",
        }
        for variable, reference in expected_images.items():
            with self.subTest(variable=variable):
                self.assertEqual(job["env"].get(variable), reference)
                self.assertIn(f"{variable}_ID=", build["run"])

        self.assertIn("up --detach --wait --no-build", frozen_stack["run"])
        self.assertIn(
            "postgres redis minio minio-init mlflow tensorboard-gateway inference-runtime migrate backend worker scheduler",
            frozen_stack["run"],
        )
        for marker in (
            'verify_scanned_service_image migrate "$WEEK12_BACKEND_IMAGE_ID"',
            'verify_scanned_service_image backend "$WEEK12_BACKEND_IMAGE_ID"',
            'verify_scanned_service_image worker "$WEEK12_WORKER_IMAGE_ID"',
            'verify_scanned_service_image scheduler "$WEEK12_WORKER_IMAGE_ID"',
            'verify_scanned_service_image tensorboard-gateway "$WEEK12_TENSORBOARD_IMAGE_ID"',
            'verify_scanned_service_image inference-runtime "$WEEK12_INFERENCE_IMAGE_ID"',
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, frozen_stack["run"])

        runtime_images_command = "python -m tools.acceptance_environment runtime-images"
        environment_command = "python -m tools.acceptance_environment environment"
        self.assertIn(runtime_images_command, frozen_stack["run"])
        self.assertIn(
            '--output "$ML_PLATFORM_EVIDENCE_DIR/security/runtime-images.json"',
            frozen_stack["run"],
        )
        self.assertIn(environment_command, frozen_stack["run"])
        self.assertGreater(
            frozen_stack["run"].index(runtime_images_command),
            frozen_stack["run"].index(
                'verify_scanned_service_image scheduler "$WEEK12_WORKER_IMAGE_ID"',
            ),
        )
        self.assertGreater(
            frozen_stack["run"].index(environment_command),
            frozen_stack["run"].index(runtime_images_command),
        )

        self.assertTrue(WEEK12_SECURITY_IMAGES_COMPOSE_FILE.is_file())
        if not WEEK12_SECURITY_IMAGES_COMPOSE_FILE.is_file():
            return
        image_override = yaml.safe_load(
            WEEK12_SECURITY_IMAGES_COMPOSE_FILE.read_text(encoding="utf-8")
        )
        expected_services = {
            "migrate": "WEEK12_BACKEND_IMAGE",
            "backend": "WEEK12_BACKEND_IMAGE",
            "notification-receiver": "WEEK12_BACKEND_IMAGE",
            "notification-proxy": "WEEK12_BACKEND_IMAGE",
            "worker": "WEEK12_WORKER_IMAGE",
            "scheduler": "WEEK12_WORKER_IMAGE",
            "inference-runtime": "WEEK12_INFERENCE_IMAGE",
            "tensorboard-gateway": "WEEK12_TENSORBOARD_IMAGE",
        }
        for service, variable in expected_services.items():
            with self.subTest(service=service):
                self.assertEqual(
                    image_override["services"][service]["image"],
                    f"${{{variable}:?set {variable}}}",
                )

    def test_week11_12_ci_runs_web_gate_on_frozen_stack_then_summarizes_security_evidence(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["security-release-verification"]["steps"]
        rendered_steps = "\n".join(str(step.get("run", "")) for step in steps)

        for step_name in (
            "Run frozen-stack web security gate",
            "Run live Week 11 acceptance evidence",
            "Stop live Week 11 acceptance stack",
        ):
            step = next(step for step in steps if step.get("name") == step_name)
            with self.subTest(step=step_name):
                self.assertEqual(
                    step["env"]["MLFLOW_WHEEL_DIR"],
                    "${{ runner.temp }}/mlflow-wheel",
                )
        self.assertIn("tools.acceptance_environment web-context", rendered_steps)
        self.assertIn("tools.security_scans web", rendered_steps)
        self.assertIn("--base-url http://backend:8000", rendered_steps)
        self.assertIn("security/web.json", rendered_steps)
        self.assertIn("tools.acceptance_environment web-context-cleanup", rendered_steps)
        self.assertIn("WEB_SECURITY_GATE_NOT_RUN", rendered_steps)
        self.assertIn("tools.security_scans summarize", rendered_steps)
        self.assertIn("security/summary.json", rendered_steps)
        self.assertIn('--source-commit "${GITHUB_SHA}"', rendered_steps)
        self.assertIn("docker compose --project-name", rendered_steps)

    def test_react_router_audit_exception_is_scoped_time_bound_and_owned(self):
        exception = json.loads(NPM_AUDIT_EXCEPTION.read_text(encoding="utf-8"))

        self.assertEqual(exception["schema_version"], 1)
        self.assertEqual(exception["id"], "react-router-rsc-mode-csrf")
        self.assertEqual(exception["owner"], "ml-platform-maintainers")
        self.assertEqual(exception["expires_on"], "2027-03-14")
        self.assertEqual(
            exception["package_versions"],
            {"react-router": "7.18.7", "react-router-dom": "7.18.7"},
        )
        self.assertEqual(exception["advisory_sources"], [1138769])
        self.assertIn("BrowserRouter", exception["mitigation"])

    def test_delivery_docs_cover_four_notification_channels_and_evidence_boundary(self):
        infrastructure = PRODUCTION_INFRASTRUCTURE.read_text(encoding="utf-8")
        guide = USER_GUIDE.read_text(encoding="utf-8")

        for marker in (
            "MLflow 3.15.0",
            "NOTIFICATION_CRYPTO_SECRET_FILE",
            "SMTP_USERNAME",
            "SMTP_PASSWORD",
            "notification_crypto_configured",
            "notification_worker_registered",
            "RUN_NOTIFICATION_INTEGRATION=1",
        ):
            with self.subTest(infrastructure_marker=marker):
                self.assertIn(marker, infrastructure)
        for marker in ("通知中心", "站内通知", "企业微信", "邮件", "通用 Webhook"):
            with self.subTest(guide_marker=marker):
                self.assertIn(marker, guide)

    def test_acceptance_receiver_preserves_production_wecom_and_webhook_boundaries(self):
        acceptance = yaml.safe_load(ACCEPTANCE_COMPOSE_FILE.read_text(encoding="utf-8"))
        receiver = acceptance["services"]["notification-receiver"]
        proxy = acceptance["services"]["notification-proxy"]

        self.assertNotIn("user", receiver)
        self.assertEqual(receiver["cap_drop"], ["ALL"])
        self.assertEqual(receiver["cap_add"], ["NET_BIND_SERVICE"])
        self.assertEqual(
            receiver["command"][:3],
            ["python", "-m", "tools.notification_receiver"],
        )
        self.assertIn("443", receiver["expose"])
        self.assertEqual(
            receiver["ports"],
            ["127.0.0.1:${WEEK12_RECEIVER_EVENTS_PORT:-18081}:8080"],
        )
        self.assertEqual(proxy["command"][:3], ["python", "-m", "tools.notification_receiver"])
        self.assertIn("qyapi.weixin.qq.com", " ".join(proxy["command"]))
        self.assertIn("3128", proxy["expose"])
        self.assertIn("127.0.0.1:8080/events", " ".join(receiver["healthcheck"]["test"]))
        self.assertIn("127.0.0.1", " ".join(proxy["healthcheck"]["test"]))
        self.assertIn("3128", " ".join(proxy["healthcheck"]["test"]))

        self.assertIn("notification_acceptance_ca", acceptance["secrets"])
        for service_name in ("backend", "worker"):
            service = acceptance["services"][service_name]
            environment = service["environment"]
            with self.subTest(service=service_name):
                self.assertEqual(environment["HTTPS_PROXY"], "http://notification-proxy:3128")
                self.assertEqual(
                    environment["SSL_CERT_FILE"],
                    "/run/secrets/notification_acceptance_ca",
                )
                self.assertEqual(
                    environment["NOTIFICATION_WEBHOOK_ALLOWLIST"],
                    "notification-receiver,qyapi.weixin.qq.com",
                )
                self.assertIn("notification-receiver", environment["NO_PROXY"])
                self.assertIn("notification_acceptance_ca", service["secrets"])

        backend_environment = acceptance["services"]["backend"]["environment"]
        self.assertEqual(
            backend_environment["NOTIFICATION_TEST_WEBHOOK_URL"],
            "https://notification-receiver/events",
        )
        self.assertEqual(
            backend_environment["NOTIFICATION_TEST_WECOM_URL"],
            "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=acceptance-controlled",
        )
        self.assertEqual(
            backend_environment["NOTIFICATION_TEST_RECEIVER_EVENTS_URL"],
            "http://notification-receiver:8080/events",
        )
        self.assertEqual(
            acceptance["services"]["postgres"]["ports"],
            ["127.0.0.1:${WEEK12_POSTGRES_PORT:-15432}:5432"],
        )
        self.assertEqual(
            acceptance["services"]["inference-runtime"]["ports"],
            ["127.0.0.1:${WEEK12_INFERENCE_RUNTIME_PORT:-17000}:7000"],
        )

    def test_frontend_healthcheck_uses_ipv4_loopback(self):
        dockerfile = FRONTEND_DOCKERFILE.read_text(encoding="utf-8")

        self.assertIn("wget -qO- http://127.0.0.1/", dockerfile)
        self.assertNotIn("wget -qO- http://localhost/", dockerfile)

    def test_production_ci_generates_and_runs_notification_acceptance(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["production-integration"]
        self.assertNotIn("NOTIFICATION_MASTER_KEY", job["env"])

        steps = job["steps"]
        key_step = next(step for step in steps if step.get("name") == "Generate notification test key")
        integration_step = next(step for step in steps if step.get("name") == "Run production integration tests")
        self.assertIn("Fernet.generate_key", key_step["run"])
        self.assertEqual(integration_step["env"]["RUN_NOTIFICATION_INTEGRATION"], "1")
        self.assertIn("tests.test_notification_production_stack", integration_step["run"])
        self.assertEqual(
            job["env"]["NOTIFICATION_TEST_SMTP_API_URL"],
            "http://127.0.0.1:8025/api/v1/messages",
        )

    def test_production_failure_evidence_scans_raw_logs_and_notification_key(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["production-integration"]["steps"]
        evidence = next(
            step
            for step in steps
            if step.get("name") == "Scan and upload production failure evidence"
        )
        upload = next(
            step
            for step in steps
            if step.get("name") == "Upload production failure evidence"
        )
        evidence_script = evidence["run"]

        self.assertIn("PRODUCTION_EVIDENCE_RAW", evidence_script)
        self.assertIn("PRODUCTION_EVIDENCE_REDACTED", evidence_script)
        self.assertIn("trap cleanup_production_evidence EXIT", evidence_script)
        self.assertIn("NOTIFICATION_MASTER_KEY_FILE", evidence_script)
        self.assertIn('grep -RFl -- "$PRODUCTION_NOTIFICATION_MASTER_KEY"', evidence_script)
        self.assertIn("mli_[A-Za-z0-9_-]+", evidence_script)
        self.assertIn('cp "$PRODUCTION_EVIDENCE_RAW"/* "$PRODUCTION_EVIDENCE_REDACTED"/', evidence_script)
        self.assertIn('rm -rf "$PRODUCTION_EVIDENCE_RAW"', evidence_script)
        self.assertIn("trap - EXIT", evidence_script)
        self.assertEqual(upload["with"]["path"], "${{ runner.temp }}/production-evidence")

        self.assertLess(
            evidence_script.index('grep -RFl -- "$PRODUCTION_NOTIFICATION_MASTER_KEY"'),
            evidence_script.index('cp "$PRODUCTION_EVIDENCE_RAW"/*'),
        )
        self.assertLess(
            evidence_script.index("mli_[A-Za-z0-9_-]+"),
            evidence_script.index('cp "$PRODUCTION_EVIDENCE_RAW"/*'),
        )

    def test_notification_stack_sends_mailpit_email_from_the_live_worker(self):
        source = NOTIFICATION_STACK_TEST.read_text(encoding="utf-8")
        mailpit_test = source.split(
            "def test_03_real_mailpit_receives_only_the_safe_email_envelope",
            maxsplit=1,
        )[1].split("def test_04_retry_exhaustion_creates_one_dead_letter_alert", maxsplit=1)[0]

        self.assertNotIn("RecordingSMTP", source)
        self.assertIn("deliver_notifications_task.delay", mailpit_test)
        self.assertIn("NOTIFICATION_TEST_SMTP_API_URL", mailpit_test)

    def test_notification_stack_has_an_opt_in_real_wecom_and_webhook_worker_gate(self):
        source = NOTIFICATION_STACK_TEST.read_text(encoding="utf-8")
        external_gate = source.split(
            "def test_05_real_worker_delivers_webhook_and_wecom_to_controlled_receiver",
            maxsplit=1,
        )[1].split("def test_04_retry_exhaustion_creates_one_dead_letter_alert", maxsplit=1)[0]

        self.assertIn("RUN_NOTIFICATION_EXTERNAL_RECEIVER_INTEGRATION", source)
        self.assertIn("NOTIFICATION_TEST_WEBHOOK_URL", external_gate)
        self.assertIn("NOTIFICATION_TEST_WECOM_URL", external_gate)
        self.assertIn("NOTIFICATION_TEST_RECEIVER_EVENTS_URL", external_gate)
        self.assertIn("deliver_notifications_task.delay", external_gate)
        self.assertNotIn("RecordingHttpClient", external_gate)

    def test_experiment_ci_uses_acceptance_compose_for_controlled_mailpit(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["experiment-integration"]
        start = next(
            step
            for step in job["steps"]
            if step.get("name") == "Start production experiment stack"
        )
        verify = next(
            step
            for step in job["steps"]
            if step.get("name") == "Verify migrations and real experiment lifecycle"
        )

        self.assertEqual(
            job["env"].get("COMPOSE_FILE"),
            "docker-compose.yml:docker-compose.acceptance.yml",
        )
        self.assertIn("mailpit", start["run"])
        self.assertIn("notification-receiver", start["run"])
        self.assertIn("notification-proxy", start["run"])
        self.assertIn("RUN_NOTIFICATION_INTEGRATION=1", verify["run"])
        self.assertIn("RUN_NOTIFICATION_EXTERNAL_RECEIVER_INTEGRATION=1", verify["run"])
        self.assertIn("tests.test_notification_production_stack", verify["run"])
        self.assertIn("NOTIFICATION_ACCEPTANCE_CA_FILE", job["env"])
        self.assertIn("NOTIFICATION_RECEIVER_CERTIFICATE_FILE", job["env"])
        self.assertIn("NOTIFICATION_RECEIVER_PRIVATE_KEY_FILE", job["env"])

        receiver_certificate = next(
            step
            for step in job["steps"]
            if step.get("name") == "Generate notification receiver certificate"
        )
        self.assertIn("subjectAltName=DNS:qyapi.weixin.qq.com,DNS:notification-receiver", receiver_certificate["run"])
        self.assertIn("NOTIFICATION_ACCEPTANCE_CA_FILE", receiver_certificate["run"])
        self.assertIn("sudo chown 1000:1000", receiver_certificate["run"])
        self.assertIn("sudo chmod 0400", receiver_certificate["run"])

    def test_experiment_ci_uses_the_portable_compose_validation_flag(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["experiment-integration"]["steps"]
        validate = next(
            step for step in steps if step.get("name") == "Validate production composition"
        )

        self.assertIn(" config -q", validate["run"])
        self.assertNotIn("config --quiet", validate["run"])

    def test_ci_removes_and_scans_each_generated_notification_key(self):
        parsed = yaml.safe_load(self.workflow)
        production_steps = parsed["jobs"]["production-integration"]["steps"]
        experiment_steps = parsed["jobs"]["experiment-integration"]["steps"]
        production_evidence = next(
            step
            for step in production_steps
            if step.get("name") == "Scan and upload production failure evidence"
        )
        production_stop = next(
            step
            for step in production_steps
            if step.get("name") == "Stop Celery worker"
        )
        experiment_evidence = next(
            step
            for step in experiment_steps
            if step.get("name") == "Collect redacted experiment failure evidence"
        )
        experiment_stop = next(
            step
            for step in experiment_steps
            if step.get("name") == "Stop production experiment stack"
        )

        self.assertIn('rm -f "$NOTIFICATION_MASTER_KEY_FILE"', production_stop["run"])
        self.assertIn("NOTIFICATION_CRYPTO_SECRET_FILE", experiment_evidence["run"])
        self.assertIn(
            'grep -RFl -- "$INFERENCE_NOTIFICATION_MASTER_KEY"',
            experiment_evidence["run"],
        )
        self.assertIn(
            'rm -f "$NOTIFICATION_CRYPTO_SECRET_FILE"',
            experiment_stop["run"],
        )

    def test_week11_12_verification_waits_for_frozen_stack_and_uploads_evidence(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["security-release-verification"]

        self.assertEqual(
            job["needs"],
            [
                "quality",
                "browser-acceptance",
                "production-integration",
                "experiment-integration",
            ],
        )
        run_tools = next(
            step for step in job["steps"] if step.get("name") == "Run verification tools"
        )
        self.assertIn("tests.test_week11_12_tools", run_tools["run"])
        self.assertIn("tests.test_week11_contracts", run_tools["run"])
        self.assertIn("tests.test_week12_security_gates", run_tools["run"])
        self.assertIn("tests.test_evidence_manifest", run_tools["run"])
        self.assertNotIn("tools.acceptance_environment", run_tools["run"])

        frozen_stack = next(
            step for step in job["steps"] if step.get("name") == "Run frozen-stack web security gate"
        )
        self.assertIn("tools.acceptance_environment runtime-images", frozen_stack["run"])
        self.assertIn("tools.acceptance_environment environment", frozen_stack["run"])

        upload = next(
            step for step in job["steps"] if step.get("name") == "Upload verification evidence"
        )
        self.assertEqual(upload["if"], "always()")
        self.assertEqual(upload["with"]["path"], "temp_test/week11-12")

    def test_compose_has_dedicated_celery_beat_scheduler(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        scheduler = compose["services"]["scheduler"]
        self.assertIn("beat", " ".join(scheduler["command"]))
        self.assertEqual(scheduler["environment"], compose["services"]["worker"]["environment"])
        self.assertEqual(
            scheduler["depends_on"]["migrate"]["condition"],
            "service_completed_successfully",
        )
        self.assertEqual(scheduler["depends_on"]["redis"]["condition"], "service_healthy")

    def test_mlflow_allows_only_the_internal_service_and_loopback_hosts(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        mlflow = compose["services"]["mlflow"]

        self.assertIn('--allowed-hosts "$$MLFLOW_ALLOWED_HOSTS"', mlflow["command"][2])
        self.assertEqual(
            mlflow["environment"]["MLFLOW_ALLOWED_HOSTS"],
            "${MLFLOW_ALLOWED_HOSTS:-mlflow:5000,localhost:*,127.0.0.1:*}",
        )

    def test_experiment_ci_starts_scheduler_service(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["experiment-integration"]["steps"]
        start = next(step for step in steps if step.get("name") == "Start production experiment stack")
        self.assertIn("scheduler", start["run"])

    def test_experiment_image_build_retries_transient_mirror_failures(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["experiment-integration"]["steps"]
        build = next(step for step in steps if step.get("name") == "Build experiment services")

        self.assertIn("for attempt in {1..3}", build["run"])
        self.assertIn(
            'if COMPOSE_BAKE=false docker compose --project-name "$COMPOSE_PROJECT_NAME" build backend worker tensorboard-gateway inference-runtime; then',
            build["run"],
        )
        self.assertIn("exit 1", build["run"])

    def test_compose_has_internal_non_root_inference_runtime(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        runtime = compose["services"]["inference-runtime"]
        self.assertEqual(runtime["build"]["dockerfile"], "Dockerfile.inference")
        self.assertNotIn("ports", runtime)
        self.assertEqual(runtime["expose"], ["7000"])
        self.assertIn("INFERENCE_INTERNAL_SECRET", runtime["environment"])
        self.assertEqual(
            runtime["depends_on"]["minio-init"]["condition"],
            "service_completed_successfully",
        )
        self.assertEqual(
            compose["services"]["backend"]["depends_on"]["inference-runtime"]["condition"],
            "service_healthy",
        )

    def test_experiment_ci_builds_starts_and_verifies_inference_runtime(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["experiment-integration"]["steps"]
        build = next(step for step in steps if step.get("name") == "Build experiment services")
        start = next(step for step in steps if step.get("name") == "Start production experiment stack")
        verify = next(step for step in steps if step.get("name") == "Verify migrations and real experiment lifecycle")
        evidence = next(step for step in steps if step.get("name") == "Collect redacted experiment failure evidence")
        self.assertIn("inference-runtime", build["run"])
        self.assertIn("inference-runtime", start["run"])
        self.assertIn("RUN_INFERENCE_INTEGRATION=1", verify["run"])
        self.assertIn("tests.test_inference_production_stack", verify["run"])
        self.assertIn("inference-runtime", evidence["run"])
        self.assertIn("ci-inference-internal-secret", evidence["run"])

    def test_inference_lifecycle_compose_settings_cover_runtime_and_workers(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        expected_settings = {
            "INFERENCE_RUNTIME_URL",
            "INFERENCE_INTERNAL_SECRET",
            "INFERENCE_RATE_LIMIT_CAPACITY",
            "INFERENCE_RATE_LIMIT_REFILL_PER_SECOND",
            "INFERENCE_ROLLOUT_OBSERVATION_SECONDS",
        }

        for service_name in ("backend", "worker", "scheduler", "inference-runtime"):
            with self.subTest(service=service_name):
                self.assertTrue(
                    expected_settings.issubset(compose["services"][service_name]["environment"]),
                )

    def test_login_rate_limit_setting_is_explicitly_passed_through_production_compose(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        expected_value = "${LOGIN_IP_RATE_LIMIT_CAPACITY:-5}"

        for service_name in ("migrate", "backend", "worker", "scheduler"):
            with self.subTest(service=service_name):
                self.assertEqual(
                    compose["services"][service_name]["environment"][
                        "LOGIN_IP_RATE_LIMIT_CAPACITY"
                    ],
                    expected_value,
                )

        browser_job = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"][
            "browser-acceptance"
        ]
        self.assertEqual(browser_job["env"]["LOGIN_IP_RATE_LIMIT_CAPACITY"], "100")

    def test_minio_init_uses_the_backend_bucket_expression(self):
        compose = yaml.safe_load(COMPOSE_FILE.read_text(encoding="utf-8"))
        minio_init = compose["services"]["minio-init"]["environment"]
        backend = compose["services"]["backend"]["environment"]

        self.assertIn("MINIO_BUCKET", minio_init)
        self.assertEqual(minio_init["MINIO_BUCKET"], "${MINIO_BUCKET:-ml-platform}")
        self.assertEqual(minio_init["MINIO_BUCKET"], backend["MINIO_BUCKET"])

    def test_inference_lifecycle_ci_uses_an_isolated_compose_project(self):
        parsed = yaml.safe_load(self.workflow)
        job = parsed["jobs"]["experiment-integration"]
        project_name = job["env"].get("COMPOSE_PROJECT_NAME", "")
        self.assertIn("ci-inference-", project_name)
        self.assertIn("INFERENCE_RATE_LIMIT_CAPACITY", job["env"])
        self.assertIn("INFERENCE_RATE_LIMIT_REFILL_PER_SECOND", job["env"])
        self.assertIn("INFERENCE_ROLLOUT_OBSERVATION_SECONDS", job["env"])

        steps = job["steps"]
        start = next(step for step in steps if step.get("name") == "Start production experiment stack")
        verify = next(step for step in steps if step.get("name") == "Verify migrations and real experiment lifecycle")
        stop = next(step for step in steps if step.get("name") == "Stop production experiment stack")

        self.assertIn('docker compose --project-name "$COMPOSE_PROJECT_NAME"', start["run"])
        self.assertIn("20260720_09_production_inference", verify["run"])
        self.assertIn("TestInferenceProductionStack", verify["run"])
        self.assertIn("TestInferenceProductionRedisOutage", verify["run"])
        self.assertIn("stop redis inference-runtime", verify["run"])
        self.assertIn("down --volumes --remove-orphans", stop["run"])

    def test_inference_lifecycle_failure_evidence_scans_raw_logs_before_redaction(self):
        parsed = yaml.safe_load(self.workflow)
        steps = parsed["jobs"]["experiment-integration"]["steps"]
        evidence = next(step for step in steps if step.get("name") == "Collect redacted experiment failure evidence")
        upload = next(step for step in steps if step.get("name") == "Upload experiment failure evidence")
        evidence_script = evidence["run"]

        self.assertIn("INFERENCE_EVIDENCE_RAW", evidence_script)
        self.assertIn("INFERENCE_EVIDENCE_REDACTED", evidence_script)
        self.assertIn("trap cleanup_experiment_evidence EXIT", evidence_script)
        cleanup_start = evidence_script.index("cleanup_experiment_evidence()")
        cleanup_end = evidence_script.index("}", cleanup_start)
        cleanup_body = evidence_script[cleanup_start:cleanup_end]
        self.assertIn(
            'rm -rf "$INFERENCE_EVIDENCE_RAW" "$INFERENCE_EVIDENCE_REDACTED"',
            cleanup_body,
        )
        self.assertIn(
            'docker compose --project-name "$COMPOSE_PROJECT_NAME" ps > "$INFERENCE_EVIDENCE_RAW/compose-ps.txt" 2>&1 || true',
            evidence_script,
        )
        self.assertIn(
            'docker compose --project-name "$COMPOSE_PROJECT_NAME" logs --no-color backend worker scheduler mlflow tensorboard-gateway inference-runtime migrate notification-receiver notification-proxy > "$INFERENCE_EVIDENCE_RAW/services.log" 2>&1 || true',
            evidence_script,
        )
        self.assertIn(
            'grep -REal \'ci-postgres-password|ci-minio-root-password|ci-experiment-secret-key|ci-tensorboard-session-secret|ci-inference-internal-secret\' "$INFERENCE_EVIDENCE_RAW"',
            evidence_script,
        )
        self.assertIn(
            'grep -REal \'mli_[A-Za-z0-9_-]+\' "$INFERENCE_EVIDENCE_RAW"',
            evidence_script,
        )
        self.assertIn(
            'grep -RFl -- "$INFERENCE_CREATED_TEST_KEY" "$INFERENCE_EVIDENCE_RAW"',
            evidence_script,
        )
        self.assertIn('cp "$INFERENCE_EVIDENCE_RAW"/* "$INFERENCE_EVIDENCE_REDACTED"/', evidence_script)
        self.assertIn('"$INFERENCE_EVIDENCE_REDACTED"/*', evidence_script)
        self.assertIn('rm -rf "$INFERENCE_EVIDENCE_RAW" "$INFERENCE_EVIDENCE_REDACTED"', evidence_script)
        self.assertIn('rm -rf "$INFERENCE_EVIDENCE_RAW"', evidence_script)
        self.assertIn("trap - EXIT", evidence_script)
        self.assertEqual(upload["with"]["path"], "${{ runner.temp }}/experiment-evidence")

        raw_capture_index = evidence_script.index("INFERENCE_EVIDENCE_RAW")
        ps_capture_index = evidence_script.index(
            'docker compose --project-name "$COMPOSE_PROJECT_NAME" ps > "$INFERENCE_EVIDENCE_RAW/compose-ps.txt"',
        )
        logs_capture_index = evidence_script.index(
            'docker compose --project-name "$COMPOSE_PROJECT_NAME" logs --no-color backend worker scheduler mlflow tensorboard-gateway inference-runtime migrate notification-receiver notification-proxy > "$INFERENCE_EVIDENCE_RAW/services.log"',
        )
        configured_secret_scan_index = evidence_script.index("grep -REal")
        mli_token_scan_index = evidence_script.index(
            'grep -REal \'mli_[A-Za-z0-9_-]+\' "$INFERENCE_EVIDENCE_RAW"',
        )
        created_key_scan_index = evidence_script.index("grep -RFl")
        copy_index = evidence_script.index('cp "$INFERENCE_EVIDENCE_RAW"/*')
        redaction_index = evidence_script.index("sed -E -i")
        raw_cleanup_index = evidence_script.rindex('rm -rf "$INFERENCE_EVIDENCE_RAW"')
        trap_remove_index = evidence_script.index("trap - EXIT")

        self.assertLess(raw_capture_index, configured_secret_scan_index)
        self.assertLess(ps_capture_index, configured_secret_scan_index)
        self.assertLess(logs_capture_index, configured_secret_scan_index)
        self.assertLess(ps_capture_index, mli_token_scan_index)
        self.assertLess(logs_capture_index, mli_token_scan_index)
        self.assertLess(configured_secret_scan_index, copy_index)
        self.assertLess(mli_token_scan_index, copy_index)
        self.assertLess(created_key_scan_index, copy_index)
        self.assertLess(copy_index, redaction_index)
        self.assertLess(redaction_index, raw_cleanup_index)
        self.assertLess(raw_cleanup_index, trap_remove_index)
        self.assertLess(steps.index(evidence), steps.index(upload))
        self.assertIn("ci-inference-internal-secret", evidence_script)
        self.assertIn("INFERENCE_INTEGRATION_CONTEXT_PATH", evidence_script)


class TestActionsQuotaWorkflows(unittest.TestCase):
    def test_ci_declares_light_and_full_triggers(self):
        contract = load_workflow_contract(CI_WORKFLOW)
        triggers = contract["on"]

        self.assertIn("schedule", triggers)
        self.assertIn("workflow_dispatch", triggers)
        self.assertEqual(triggers["schedule"][0]["cron"], "0 2 * * 0")

        mode = triggers["workflow_dispatch"]["inputs"]["mode"]
        self.assertEqual(mode["type"], "choice")
        self.assertEqual(mode["default"], "light")
        self.assertEqual(mode["options"], ["light", "full"])

    def test_ci_cancels_obsolete_runs_only_within_the_same_ref(self):
        contract = load_workflow_contract(CI_WORKFLOW)

        self.assertIn("concurrency", contract)
        concurrency = contract["concurrency"]
        self.assertEqual(concurrency["cancel-in-progress"], "true")
        self.assertIn("github.event.pull_request.number", concurrency["group"])
        self.assertIn("github.ref", concurrency["group"])

    def test_heavy_ci_jobs_are_limited_to_full_validation_events(self):
        jobs = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
        expected_markers = (
            "github.event_name == 'schedule'",
            "github.event_name == 'workflow_dispatch'",
            "inputs.mode == 'full'",
        )

        for job_name in (
            "browser-acceptance",
            "production-integration",
            "experiment-integration",
            "security-release-verification",
        ):
            with self.subTest(job=job_name):
                condition = jobs[job_name].get("if", "")
                for marker in expected_markers:
                    self.assertIn(marker, condition)
                self.assertNotIn("github.event_name == 'push'", condition)

    def test_week11_12_verification_allows_fresh_image_and_security_evidence_run(self):
        jobs = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]

        self.assertGreaterEqual(
            jobs["security-release-verification"].get("timeout-minutes", 0),
            60,
        )

    def test_production_acceptance_has_cold_runner_timeout_budget(self):
        jobs = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]

        self.assertGreaterEqual(
            jobs["production-integration"].get("timeout-minutes", 0),
            60,
        )

    def test_experiment_acceptance_serializes_cold_image_builds(self):
        jobs = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
        experiment = jobs["experiment-integration"]

        self.assertGreaterEqual(experiment.get("timeout-minutes", 0), 90)
        self.assertEqual(experiment.get("env", {}).get("COMPOSE_PARALLEL_LIMIT"), "1")
        self.assertIn(
            "docker/setup-buildx-action@v3",
            [step.get("uses") for step in experiment["steps"]],
        )

    def test_ci_artifact_retention_matches_evidence_policy(self):
        jobs = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
        expected_retention = {
            ("browser-acceptance", "Upload Playwright evidence"): 14,
            ("production-integration", "Upload production failure evidence"): 7,
            ("experiment-integration", "Upload experiment failure evidence"): 7,
            ("security-release-verification", "Upload verification evidence"): 14,
        }

        for (job_name, step_name), days in expected_retention.items():
            with self.subTest(job=job_name, step=step_name):
                upload = next(
                    step for step in jobs[job_name]["steps"] if step.get("name") == step_name
                )
                self.assertEqual(upload["with"].get("retention-days"), days)

    def test_browser_acceptance_emits_a_fail_closed_playwright_receipt(self):
        parsed = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
        job = parsed["jobs"]["browser-acceptance"]
        steps = parsed["jobs"]["browser-acceptance"]["steps"]
        receipt = next(
            step
            for step in steps
            if step.get("name") == "Generate Playwright evidence receipt"
        )
        upload = next(
            step for step in steps if step.get("name") == "Upload Playwright evidence"
        )

        self.assertEqual(receipt.get("if"), "always()")
        self.assertEqual(receipt.get("working-directory"), "ml-platform/backend")
        self.assertIn("python -m tools.playwright_evidence", receipt["run"])
        self.assertIn("playwright-report.json", receipt["run"])
        self.assertIn("playwright/result.json", receipt["run"])
        self.assertIn("--sanitized-output", receipt["run"])
        self.assertIn("--project chromium", receipt["run"])
        self.assertEqual(upload.get("if"), "always()")
        self.assertEqual(upload["with"].get("name"), "playwright-evidence")
        self.assertEqual(upload["with"].get("if-no-files-found"), "error")
        self.assertIn("temp_test/week11-12/playwright", upload["with"].get("path", ""))

        self.assertGreaterEqual(job.get("timeout-minutes", 0), 40)
        environment = job.get("env", {})
        expected_environment = {
            "COMPOSE_FILE",
            "COMPOSE_PROJECT_NAME",
            "RUN_WEEK12_BROWSER_ACCEPTANCE",
            "WEEK12_ACCEPTANCE_BASE_URL",
            "WEEK12_ACCEPTANCE_ISOLATED",
            "WEEK12_FIXTURE_DATABASE_URL",
            "WEEK12_INFERENCE_RUNTIME_URL",
            "WEEK12_INFERENCE_INTERNAL_SECRET",
            "WEEK12_MAILPIT_API_URL",
            "WEEK12_WEBHOOK_RECEIVER_URL",
            "WEEK12_WEBHOOK_RECEIVER_EVENTS_URL",
            "WEEK12_WECOM_RECEIVER_URL",
            "WEEK12_WECOM_RECEIVER_EVENTS_URL",
            "LOGIN_IP_RATE_LIMIT_CAPACITY",
            "INFERENCE_RATE_LIMIT_CAPACITY",
            "INFERENCE_RATE_LIMIT_REFILL_PER_SECOND",
        }
        self.assertTrue(expected_environment.issubset(environment))
        self.assertEqual(environment["ARTIFACT_STORAGE_BACKEND"], "minio")
        self.assertEqual(environment["MINIO_ENDPOINT"], "minio:9000")
        self.assertEqual(environment["WEEK12_FIXTURE_MINIO_ENDPOINT"], "127.0.0.1:9000")
        self.assertEqual(environment["MINIO_SECURE"], "0")
        self.assertEqual(environment["RUN_WEEK12_BROWSER_ACCEPTANCE"], "1")
        self.assertEqual(environment["WEEK12_ACCEPTANCE_ISOLATED"], "1")
        self.assertEqual(environment["BACKEND_PORT"], "8000")
        self.assertEqual(environment["LOGIN_IP_RATE_LIMIT_CAPACITY"], "100")
        self.assertEqual(environment["INFERENCE_RATE_LIMIT_CAPACITY"], "5")
        self.assertEqual(environment["INFERENCE_RATE_LIMIT_REFILL_PER_SECOND"], "0.01")
        self.assertEqual(
            environment["WEEK12_INFERENCE_INTERNAL_SECRET"],
            environment["INFERENCE_INTERNAL_SECRET"],
        )
        self.assertEqual(
            environment["NOTIFICATION_CRYPTO_SECRET_FILE"],
            "/tmp/browser-notification-master.key",
        )
        for name in (
            "NOTIFICATION_CRYPTO_SECRET_FILE",
            "NOTIFICATION_ACCEPTANCE_CA_FILE",
            "NOTIFICATION_RECEIVER_CERTIFICATE_FILE",
            "NOTIFICATION_RECEIVER_PRIVATE_KEY_FILE",
        ):
            self.assertNotIn("${{", environment[name])

        start = next(
            step for step in steps if step.get("name") == "Start isolated browser acceptance stack"
        )
        standard = next(
            step for step in steps if step.get("name") == "Run standard browser regression"
        )
        acceptance = next(
            step
            for step in steps
            if step.get("name") == "Run isolated Week 12 browser acceptance"
        )
        frontend = next(step for step in steps if step.get("name") == "Start browser frontend")
        cleanup = next(
            step for step in steps if step.get("name") == "Stop isolated browser acceptance stack"
        )
        for marker in (
            'docker compose --project-name "$COMPOSE_PROJECT_NAME" config -q',
            "build backend worker tensorboard-gateway inference-runtime",
            "postgres redis minio minio-init mlflow tensorboard-gateway inference-runtime migrate backend worker scheduler mailpit notification-receiver notification-proxy",
        ):
            self.assertIn(marker, start["run"])
        self.assertEqual(standard.get("env", {}).get("RUN_WEEK12_BROWSER_ACCEPTANCE"), "0")
        self.assertEqual(
            standard.get("env", {}).get("DATABASE_URL"),
            "sqlite:///../../temp_test/playwright_ci.db",
        )
        self.assertEqual(
            standard.get("env", {}).get("LOGIN_IP_RATE_LIMIT_CAPACITY"),
            "100",
        )
        self.assertEqual(standard.get("env", {}).get("ARTIFACT_STORAGE_BACKEND"), "local")
        self.assertEqual(
            standard.get("env", {}).get("ARTIFACT_STORAGE_DIR"),
            "../../temp_test/playwright-artifacts",
        )
        self.assertIn(
            "mkdir -p ../../temp_test/playwright-artifacts ../../temp_test/playwright-data",
            standard["run"],
        )
        self.assertIn('--grep-invert "Week 12 isolated acceptance"', standard["run"])
        self.assertIn("e2e/week12-acceptance.spec.ts", acceptance["run"])
        self.assertIn("npm run dev -- --host 127.0.0.1 --port 5173", frontend["run"])
        self.assertEqual(cleanup.get("if"), "always()")
        self.assertIn("down --volumes --remove-orphans", cleanup["run"])

    def test_browser_acceptance_installs_annotator_frontend_dependencies(self):
        parsed = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
        steps = parsed["jobs"]["browser-acceptance"]["steps"]

        install = next(
            step
            for step in steps
            if step.get("name") == "Install annotator frontend dependencies"
        )

        self.assertEqual(
            install.get("working-directory"),
            "ml-platform/annotator/frontend",
        )
        self.assertEqual(install.get("run"), "npm ci")

    def test_browser_acceptance_waits_for_admin_login_before_playwright(self):
        parsed = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
        steps = parsed["jobs"]["browser-acceptance"]["steps"]
        start_index = next(
            index
            for index, step in enumerate(steps)
            if step.get("name") == "Start isolated browser acceptance stack"
        )
        playwright_index = next(
            index
            for index, step in enumerate(steps)
            if step.get("name") == "Run isolated Week 12 browser acceptance"
        )
        start_run = steps[start_index]["run"]
        self.assertLess(start_index, playwright_index)
        self.assertIn(
            "POST http://127.0.0.1:${BACKEND_PORT}/api/auth/login",
            start_run,
        )
        self.assertIn("username=admin&password=admin123", start_run)
        self.assertIn("grep -q '\"access_token\"'", start_run)
        self.assertIn(
            'docker compose --project-name "$COMPOSE_PROJECT_NAME" logs backend migrate',
            start_run,
        )

    def test_week11_cleanup_removes_protected_notification_key_with_privilege(self):
        root = Path(__file__).resolve().parents[3]
        workflow = (root / ".github" / "workflows" / "ci.yml").read_text(
            encoding="utf-8",
        )
        cleanup_start = workflow.index("- name: Stop live Week 11 acceptance stack")
        cleanup_end = workflow.index("- name: Upload verification evidence", cleanup_start)
        cleanup = workflow[cleanup_start:cleanup_end]

        self.assertIn('sudo rm -f -- "$NOTIFICATION_CRYPTO_SECRET_FILE"', cleanup)

    def test_week11_generates_and_validates_generic_acceptance_receipts(self):
        parsed = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
        job = parsed["jobs"]["security-release-verification"]
        steps = job["steps"]
        receipt = next(
            step for step in steps if step.get("name") == "Generate generic acceptance receipts"
        )
        self.assertEqual(receipt.get("working-directory"), "ml-platform/backend")
        script = receipt["run"]
        self.assertIn("tools.generic_acceptance_evidence", script)
        self.assertIn("validate_acceptance_manifest", script)
        for evidence_id in (
            "DAT-01", "DAT-02", "DAT-03", "LAB-01", "LAB-02", "LAB-03",
            "CLU-01", "CLU-02", "CON-01", "CON-02", "RET-01", "AUTH-01",
            "AUTH-02", "API-01", "AUTO-01", "AUTO-02", "EXP-01", "INF-01",
            "REL-01",
        ):
            with self.subTest(evidence_id=evidence_id):
                self.assertIn(evidence_id, script)

    def test_week11_generic_receipts_feed_the_final_evidence_manifest(self):
        parsed = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
        job = parsed["jobs"]["security-release-verification"]
        steps = job["steps"]
        receipt = next(
            step for step in steps if step.get("name") == "Generate generic acceptance receipts"
        )
        final_manifest = next(
            step for step in steps if step.get("name") == "Generate final evidence manifest"
        )
        upload = next(
            step for step in steps if step.get("name") == "Upload verification evidence"
        )
        script = receipt["run"]

        # Receipts are generated inside the verification evidence directory so
        # evidence_manifest hashes them into the final manifest file list and
        # the uploaded artifact preserves the 19-receipt chain.
        self.assertIn(
            'Path(os.environ["ML_PLATFORM_EVIDENCE_DIR"]).resolve() / "generic-platform-acceptance"',
            script,
        )
        self.assertNotIn('root / "temp_test" / "generic-platform-acceptance"', script)
        self.assertIn('"acceptance-manifest.json"', script)
        self.assertNotIn("final-evidence-manifest.json", script)
        self.assertIn(
            "validate_acceptance_manifest",
            script,
        )

        # The receipts step must complete before the final manifest hashes the
        # evidence directory, and the upload must cover the receipts location.
        self.assertLess(steps.index(receipt), steps.index(final_manifest))
        self.assertLess(steps.index(final_manifest), steps.index(upload))
        self.assertEqual(job["env"]["ML_PLATFORM_EVIDENCE_DIR"], "${{ github.workspace }}/temp_test/week11-12")
        self.assertIn(
            "temp_test/week11-12",
            upload["with"]["path"],
        )
        # The final manifest step must fail closed: it may not run when the
        # receipt chain is broken.
        self.assertNotEqual(final_manifest.get("if"), "always()")

    def test_cleanup_workflow_has_least_privilege_and_delete_guards(self):
        self.assertTrue(CLEANUP_WORKFLOW.is_file())

        contract = load_workflow_contract(CLEANUP_WORKFLOW)
        job = yaml.safe_load(CLEANUP_WORKFLOW.read_text(encoding="utf-8"))["jobs"]["cleanup"]
        self.assertEqual(contract["on"]["schedule"][0]["cron"], "30 2 * * 0")
        self.assertIn("workflow_dispatch", contract["on"])
        self.assertEqual(job["permissions"], {"actions": "write"})

        cleanup_step = job["steps"][0]
        self.assertEqual(cleanup_step.get("env", {}).get("GH_TOKEN"), "${{ github.token }}")
        script = cleanup_step["run"]
        for marker in (
            "FAILURE_EVIDENCE_RETENTION_DAYS=7",
            "VERIFICATION_EVIDENCE_RETENTION_DAYS=14",
            "CACHE_RETENTION_DAYS=7",
            "RUN_RETENTION_DAYS=30",
            'status == "completed"',
            "actions/artifacts",
            "actions/caches",
            "actions/runs",
            "--paginate",
            "--method DELETE",
            "playwright-evidence",
            "week11-12-verification-evidence",
        ):
            with self.subTest(marker=marker):
                self.assertIn(marker, script)


if __name__ == "__main__":
    unittest.main()
