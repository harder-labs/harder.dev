"""Merge reviewed Dependabot patch updates to formatting-only development tools."""

import json
import os
import re
import subprocess

BOT = "dependabot[bot]"
ALLOWLIST = {"prettier", "prettier-plugin-astro"}
LOCKFILE = "package-lock.json"


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def is_patch(before, after):
    old = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", before)
    new = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", after)
    return bool(old and new and old.groups()[:2] == new.groups()[:2]
                and int(new[3]) > int(old[3]))


def allowed_patch(before, after, old_lock, new_lock):
    old_dev = before.get("devDependencies", {})
    new_dev = after.get("devDependencies", {})
    changed = {name for name in old_dev.keys() | new_dev.keys()
               if old_dev.get(name) != new_dev.get(name)}
    if not changed <= ALLOWLIST or old_dev.keys() != new_dev.keys():
        return None
    if ({k: v for k, v in before.items() if k != "devDependencies"}
            != {k: v for k, v in after.items() if k != "devDependencies"}):
        return None
    old = old_lock["packages"]
    new = new_lock["packages"]
    updated = {
        name for name in ALLOWLIST & old_dev.keys()
        if old.get(f"node_modules/{name}") != new.get(f"node_modules/{name}")
    }
    if len(updated) != 1 or not changed <= updated:
        return None
    name = next(iter(updated))
    path = f"node_modules/{name}"
    if not old.get(path, {}).get("dev") or not new.get(path, {}).get("dev"):
        return None
    if not is_patch(old[path]["version"], new[path]["version"]):
        return None
    # Accept a range bump to the same patch or a lockfile-only update within a range.
    operator = re.fullmatch(r"([~^]?)(\d+\.\d+\.\d+)", old_dev[name])
    if not operator:
        return None
    allowed_specs = {operator[1] + new[path]["version"]}
    if operator[1]:
        allowed_specs.add(old_dev[name])
    if new_dev[name] not in allowed_specs:
        return None
    if new[""].get("devDependencies") != new_dev:
        return None
    for package_path in (old.keys() | new.keys()) - {"", path}:
        old_entry, new_entry = old.get(package_path), new.get(package_path)
        if old_entry == new_entry:
            continue
        # Only lockfile entries confined to the development dependency graph may move.
        if any(not entry.get("dev") for entry in (old_entry, new_entry) if entry is not None):
            return None
        if any(package_path == f"node_modules/{dep}" for dep in old_dev if dep != name):
            return None
    return name


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    head = os.environ["CHECKED_HEAD"]
    branch = os.environ["HEAD_BRANCH"]
    if not branch.startswith("dependabot/npm_and_yarn/") or not re.fullmatch(r"[0-9a-f]{40}", head):
        return
    prs = json.loads(gh("pr", "list", "--repo", repo, "--base", "main", f"--head={branch}", "--state",
                       "open", "--json", "number,author,headRefOid,isCrossRepository,isDraft"))
    matches = [pr for pr in prs if pr["headRefOid"] == head
               and pr["author"]["login"] == BOT and not pr["isCrossRepository"] and not pr["isDraft"]]
    if len(matches) != 1:
        return
    number = str(matches[0]["number"])
    api = f"repos/{repo}"
    files = json.loads(gh("api", "--paginate", "--slurp", f"{api}/pulls/{number}/files"))
    paths = {file["filename"] for batch in files for file in batch}
    if paths not in ({LOCKFILE}, {"package.json", LOCKFILE}):
        print("Manual review: files outside the formatter update policy.")
        return
    commits = json.loads(gh("api", "--paginate", "--slurp", f"{api}/pulls/{number}/commits"))
    if not any(commits) or any(
        (commit.get("author") or {}).get("login") != BOT
        or not commit["commit"]["verification"]["verified"]
        for batch in commits for commit in batch
    ):
        print("Manual review: the PR contains a commit not verified as Dependabot's.")
        return

    base = gh("api", f"{api}/git/ref/heads/main", "--jq", ".object.sha").strip()

    def manifest(path, ref):
        return json.loads(gh("api", f"{api}/contents/{path}?ref={ref}", "-H",
                             "Accept: application/vnd.github.raw+json"))

    name = allowed_patch(manifest("package.json", base), manifest("package.json", head),
                         manifest("package-lock.json", base), manifest("package-lock.json", head))
    if name is None:
        print("Manual review: this is not an allowlisted formatter-only patch.")
        return

    print(gh("pr", "checks", number, "--repo", repo, "--required"), end="")
    print(gh("pr", "merge", number, "--repo", repo, "--squash", "--match-head-commit", head), end="")
    merged = json.loads(gh("pr", "view", number, "--repo", repo, "--json", "state,mergeCommit"))
    if merged["state"] != "MERGED" or not merged["mergeCommit"]:
        raise RuntimeError(f"Could not confirm the merge of PR #{number}")

    # GITHUB_TOKEN merges suppress push-triggered workflows. Dispatch both production
    # workflows explicitly so the existing post-deploy smoke check still runs.
    for workflow in ("deploy-worker.yml", "azure-static-web-apps-orange-mushroom-0f2df5110.yml"):
        gh("workflow", "run", workflow, "--repo", repo, "--ref", "main")
    print(f"Merged {name} patch in PR #{number} and dispatched both deployments.")


if __name__ == "__main__":
    main()
