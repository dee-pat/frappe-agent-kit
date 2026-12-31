"""Wait for the push-triggered CI run on an exact main commit."""

import time

REQUIRED_CHECKS = {"Lint", "Agent kit", "Server"}
JOB_STATUS_RETRY_DELAYS = (2, 4, 8)


class MainCI:
	def __init__(self, query, repo, timeout=1800):
		self.query = query
		self.repo = repo
		self.timeout = timeout

	def wait(self, sha):
		deadline = time.monotonic() + self.timeout
		while time.monotonic() < deadline:
			pages = self.query(
				"api",
				"--paginate",
				"--slurp",
				f"repos/{self.repo}/actions/workflows/ci.yml/runs?event=push&branch=main&head_sha={sha}&per_page=100",
			)
			runs = [
				run
				for page in pages
				for run in page["workflow_runs"]
				if run["head_sha"] == sha and run["head_branch"] == "main" and run["event"] == "push"
			]
			if runs:
				run = max(runs, key=lambda item: item["id"])
				if run["status"] == "completed":
					return self.verify(run, deadline=deadline)
				print(f"CI for {sha[:12]}: {run['status']} ({run['html_url']})", flush=True)
			else:
				print(f"Waiting for main CI to appear for {sha[:12]}...", flush=True)
			time.sleep(max(0, min(20, deadline - time.monotonic())))
		raise TimeoutError(f"Timed out waiting for main CI on {sha}; use --resume to retry.")

	def verify(self, run, *, deadline=None):
		if run["conclusion"] != "success":
			raise ValueError(f"Main CI did not succeed: {run['html_url']} ({run['conclusion']}).")
		if deadline is None:
			deadline = time.monotonic() + self.timeout

		# The run summary can report success before the jobs endpoint reflects it.
		for delay in (*JOB_STATUS_RETRY_DELAYS, None):
			pending = self._pending_jobs(run)
			if not pending:
				print(f"Main CI passed: {run['html_url']}", flush=True)
				return run["html_url"]
			if delay is None or time.monotonic() + delay >= deadline:
				break
			time.sleep(delay)

		raise ValueError(
			f"Main CI still reports pending jobs ({', '.join(pending)}): {run['html_url']}; "
			"use --resume to retry."
		)

	def _pending_jobs(self, run):
		pages = self.query(
			"api",
			"--paginate",
			"--slurp",
			f"repos/{self.repo}/actions/runs/{run['id']}/jobs?filter=latest&per_page=100",
		)
		jobs = [job for page in pages for job in page["jobs"]]
		pending = []
		for name in sorted(REQUIRED_CHECKS):
			matches = [job for job in jobs if job["name"] == name]
			if len(matches) != 1:
				raise ValueError(f"Expected exactly one {name} job in main CI: {run['html_url']}.")
			job = matches[0]
			if job["status"] in {"queued", "in_progress"} and job["conclusion"] is None:
				pending.append(name)
			elif job["status"] != "completed" or job["conclusion"] != "success":
				raise ValueError(f"Main CI job {name} did not succeed: {run['html_url']}.")
		return pending
