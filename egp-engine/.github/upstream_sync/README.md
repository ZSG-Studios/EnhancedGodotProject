# Upstream sync automation

EGP-Engine tracks Godot `master` under the [upstream sync policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/UPSTREAM-SYNC.md). The workflow [`upstream_sync.yml`](../workflows/upstream_sync.yml) prepares each sync. A maintainer still reviews and merges it.

## What it does

Once a day (04:23 UTC), and on demand from the Actions tab, the workflow:

1. Fetches `godotengine/godot` `master` and stops if `main` already contains it.
2. Merges it into the branch `upstream-sync/master` with a real merge commit, so upstream history and authorship stay intact.
3. Applies two scope rules, and lists every file they affect in the pull request:
   - A file EGP deleted that upstream changed stays deleted.
   - A file upstream adds under a path in [`removed_paths.txt`](removed_paths.txt) is not added.
4. **Clean merge:** pushes `upstream-sync/master` and opens a pull request into `main` labelled `upstream-sync`, or updates the one already open.
5. **Conflict:** pushes nothing and opens the issue "Upstream sync needs attention" with the conflicting files, or updates it. The issue closes itself once `main` contains the upstream head or a clean sync pull request is open.

## What it never does

- It never pushes to `main`.
- It never merges, approves or enables auto-merge on a pull request. Under the [AI policy](https://github.com/ZSG-Studios/EnhancedGodotProject/blob/main/AI-POLICY.md) and the sync policy, a maintainer reviews every sync.
- It never resolves a real conflict or edits a shared file.
- It never overwrites `upstream-sync/master` once a person has pushed to it. Such a branch is left alone until its pull request is merged or the branch is deleted.

## Reviewing a sync pull request

- Use the checklist in the pull request. Rebuild the affected components and run the nearest relevant checks first.
- Merge with **a merge commit**. Squashing or rebasing drops the upstream ancestry, and the next run would then try to merge the same commits again.
- To fix something in the sync, push commits to `upstream-sync/master`. The workflow then stops updating that branch.
- When EGP removes or restores a feature, update `removed_paths.txt`.

## Setup

The workflow runs only in `ZSG-Studios/EGP-Engine`, and scheduled runs use the workflow file on the default branch.

| Item | Why |
| --- | --- |
| Secret `UPSTREAM_SYNC_TOKEN` | Recommended. A fine-grained token or GitHub App token for this repository with read and write access to Contents, Pull requests, Issues and Workflows. Without it the workflow uses the default `GITHUB_TOKEN`, which cannot push a merge that changes `.github/workflows`, and whose pull requests do not start CI. |
| Setting "Allow GitHub Actions to create and approve pull requests" | Needed only when running on the default `GITHUB_TOKEN`. |
| Branch protection on `main` | Recommended: require a pull request and a review, so nothing reaches `main` unreviewed. |

GitHub disables scheduled workflows after 60 days without repository activity. Re-enable the workflow from the Actions tab if that happens.
