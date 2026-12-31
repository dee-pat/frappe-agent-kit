"""Exercise the shared setup action without a bench, network, or database."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ACTION = Path(__file__).resolve().parents[1] / "actions/setup-test-site/action.yml"
FAKE_TOOL = """\
import json
import os
import sys
from pathlib import Path

tool = Path(sys.argv[0]).name
args = sys.argv[1:]
with open(os.environ["COMMANDS"], "a") as log:
    print(json.dumps([tool, args]), file=log)
if tool == "python":
    assert args[:2] == ["-m", "venv"]
    bindir = Path(args[2]) / "bin"
    bindir.mkdir(parents=True)
    for name in ("pip", "bench"):
        (bindir / name).symlink_to(Path(__file__).resolve())
elif tool == "bench" and args[0] == "init":
    sites = Path(args[-1]) / "sites"
    sites.mkdir(parents=True)
    (sites / "common_site_config.json").write_text("{}")
elif tool == "bench":
    assert (Path.cwd() / "sites/common_site_config.json").is_file()
    assert os.environ["CI"] == "Yes"
"""


class TestSetupTestSite(unittest.TestCase):
    def test_initializes_isolated_bench_and_installs_requested_app_and_site(self):
        steps = yaml.safe_load(ACTION.read_text())["runs"]["steps"]
        inputs = {"app-name": "example_app", "site": "example-test.localhost", "frappe-version": "v16.63.1"}
        with tempfile.TemporaryDirectory(prefix="setup test site ") as directory:
            root = Path(directory)
            tools = root / "tools"
            tools.mkdir()
            fake = tools / "fake-tool"
            fake.write_text(f"#!{sys.executable}\n" + FAKE_TOOL)
            fake.chmod(0o755)
            for name in ("python", "npm"):
                (tools / name).symlink_to(fake)
            env_file, path_file, commands = (root / name for name in ("env", "path", "commands"))
            env = dict(
                os.environ,
                PATH=f"{tools}{os.pathsep}{os.environ['PATH']}",
                GITHUB_WORKSPACE=str(root),
                GITHUB_ENV=str(env_file),
                GITHUB_PATH=str(path_file),
                RUNNER_TEMP=str(root),
                COMMANDS=str(commands),
            )

            for step in steps:
                overrides = {
                    name: inputs[value[11:-3]] if value.startswith("${{ inputs.") else value
                    for name, value in step.get("env", {}).items()
                }
                cwd = env["BENCH_ROOT"] if step.get("working-directory") == "${{ env.BENCH_ROOT }}" else root
                subprocess.run(
                    [step["shell"], "-euo", "pipefail", "-c", step["run"]],
                    cwd=cwd,
                    env=env | overrides,
                    check=True,
                )
                env.update(line.split("=", 1) for line in env_file.read_text().splitlines())
                env["PATH"] = os.pathsep.join([*path_file.read_text().splitlines(), env["PATH"]])

            bench_root = Path(env["BENCH_ROOT"])
            self.assertEqual(bench_root.parent.parent, root)
            self.assertEqual(
                [json.loads(line) for line in commands.read_text().splitlines()],
                [
                    ["python", ["-m", "venv", str(bench_root.parent / "tools")]],
                    ["pip", ["install", "frappe-bench"]],
                    ["npm", ["install", "--prefix", str(bench_root.parent), "yarn@1.22.22"]],
                    ["bench", [
                        "init", "--frappe-branch", inputs["frappe-version"], "--skip-redis-config-generation",
                        "--skip-assets", "--python", str(tools / "python"), str(bench_root),
                    ]],
                    ["bench", ["get-app", inputs["app-name"], f"file://{root}"]],
                    ["bench", ["setup", "requirements", "--dev"]],
                    ["bench", [
                        "new-site", "--db-root-username", "root", "--db-root-password", "root",
                        "--admin-password", "admin", inputs["site"],
                    ]],
                    ["bench", ["--site", inputs["site"], "set-config", "allow_tests", "true"]],
                    ["bench", ["--site", inputs["site"], "install-app", inputs["app-name"]]],
                ],
            )


if __name__ == "__main__":
    unittest.main()
