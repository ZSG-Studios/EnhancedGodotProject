#!/usr/bin/env bash
# Upstream sync for EGP-Engine: merge godotengine/godot master into a sync branch.
#
# This script only prepares a branch. It never touches the base branch, never
# merges a pull request and never resolves a real conflict. See README.md in
# this directory and UPSTREAM-SYNC.md in the EnhancedGodotProject repository.
#
# Result (written to $GITHUB_OUTPUT as "result=<value>"):
#   up-to-date  the base branch already contains the upstream head
#   pending     the sync branch already holds a merge of this upstream head
#   held        the sync branch has commits from a person; it is left alone
#   conflict    the merge has conflicts that need a person
#   clean       a merge commit was created on the local sync branch
#
# The workflow pushes the branch and opens the pull request or the issue.

set -euo pipefail

UPSTREAM_URL="${UPSTREAM_URL:-https://github.com/godotengine/godot.git}"
UPSTREAM_BRANCH="${UPSTREAM_BRANCH:-master}"
BASE_BRANCH="${BASE_BRANCH:-main}"
SYNC_BRANCH="${SYNC_BRANCH:-upstream-sync/master}"
BOT_NAME="${BOT_NAME:-github-actions[bot]}"
BOT_EMAIL="${BOT_EMAIL:-41898282+github-actions[bot]@users.noreply.github.com}"
OUT_DIR="${OUT_DIR:-${RUNNER_TEMP:-/tmp}/upstream-sync}"
REMOVED_PATHS="${REMOVED_PATHS:-.github/upstream_sync/removed_paths.txt}"
GITHUB_OUTPUT="${GITHUB_OUTPUT:-/dev/null}"
MAX_LIST=200

if [[ "$SYNC_BRANCH" == "$BASE_BRANCH" ]]; then
	echo "The sync branch must differ from the base branch." >&2
	exit 2
fi

mkdir -p "$OUT_DIR"
: >"$OUT_DIR/conflicts.txt"
: >"$OUT_DIR/skipped-modified.txt"
: >"$OUT_DIR/skipped-added.txt"

output() {
	echo "$1=$2" >>"$GITHUB_OUTPUT"
	echo "$1=$2"
}

# Print at most MAX_LIST lines of a file as a Markdown list.
markdown_list() {
	local file="$1" total
	total=$(wc -l <"$file")
	# Code spans keep "#123" and "@name" in upstream text from linking or notifying.
	head -n "$MAX_LIST" "$file" | tr -d '`' | sed 's/^/- `/; s/$/`/'
	if ((total > MAX_LIST)); then
		echo "- … and $((total - MAX_LIST)) more (see the workflow run log)"
	fi
}

# True if the path is listed in the removed-paths file.
is_removed_path() {
	local path="$1" pattern
	for pattern in "${removed_patterns[@]}"; do
		if [[ "$pattern" == */ ]]; then
			[[ "$path" == "$pattern"* ]] && return 0
		else
			# shellcheck disable=SC2053 # The pattern is a glob on purpose.
			[[ "$path" == $pattern ]] && return 0
		fi
	done
	return 1
}

removed_patterns=()
if [[ -f "$REMOVED_PATHS" ]]; then
	while IFS= read -r line; do
		line="${line%%#*}"
		line="${line#"${line%%[![:space:]]*}"}"
		line="${line%"${line##*[![:space:]]}"}"
		[[ -n "$line" ]] && removed_patterns+=("$line")
	done <"$REMOVED_PATHS"
fi

git config user.name "$BOT_NAME"
git config user.email "$BOT_EMAIL"

git fetch --no-tags origin "+refs/heads/$BASE_BRANCH:refs/remotes/origin/$BASE_BRANCH"
git fetch --no-tags "$UPSTREAM_URL" "+refs/heads/$UPSTREAM_BRANCH:refs/remotes/upstream/$UPSTREAM_BRANCH"

base="origin/$BASE_BRANCH"
upstream="upstream/$UPSTREAM_BRANCH"
base_sha=$(git rev-parse "$base")
upstream_sha=$(git rev-parse "$upstream")
upstream_short=$(git rev-parse --short=8 "$upstream")
merge_base=$(git merge-base "$base" "$upstream" || true)

output base_sha "$base_sha"
output upstream_sha "$upstream_sha"
output upstream_short "$upstream_short"

if [[ -z "$merge_base" ]]; then
	echo "The base branch shares no history with upstream; refusing to merge." >&2
	exit 2
fi

if git merge-base --is-ancestor "$upstream" "$base"; then
	output result up-to-date
	exit 0
fi

previous_short=$(git rev-parse --short=8 "$merge_base")
commit_count=$(git rev-list --count "$base..$upstream")
output previous_short "$previous_short"
output commit_count "$commit_count"
git log --no-merges --format='%h %s' "$base..$upstream" >"$OUT_DIR/commits.txt"

# Leave an existing sync branch alone when it already covers this upstream head
# or when a person has pushed to it.
if git fetch --no-tags origin "+refs/heads/$SYNC_BRANCH:refs/remotes/origin/$SYNC_BRANCH" 2>/dev/null; then
	remote_sync="origin/$SYNC_BRANCH"
	human_commits=$(git log --first-parent --format='%ce' "$base..$remote_sync" | { grep -v -x -F "$BOT_EMAIL" || true; } | wc -l)
	if ((human_commits > 0)); then
		output result held
		exit 0
	fi
	if git merge-base --is-ancestor "$upstream" "$remote_sync" && git merge-base --is-ancestor "$base" "$remote_sync"; then
		output result pending
		exit 0
	fi
fi

git checkout --quiet -B "$SYNC_BRANCH" "$base"

# Directory rename detection would move new upstream files into EGP directories
# on a guess. Renames are a review decision here.
git -c merge.directoryRenames=false -c merge.renameLimit=20000 \
	merge --no-ff --no-commit "$upstream" >"$OUT_DIR/merge.log" 2>&1 || true
cat "$OUT_DIR/merge.log"

# Upstream changed a file that EGP deleted: keep it deleted (removed feature).
# Every other unmerged state is a real conflict.
while IFS= read -r -d '' entry; do
	status="${entry:0:2}"
	path="${entry:3}"
	case "$status" in
	DU)
		git rm --quiet --force --sparse -- "$path"
		echo "$path" >>"$OUT_DIR/skipped-modified.txt"
		;;
	DD | AU | UD | UA | AA | UU)
		echo "$status $path" >>"$OUT_DIR/conflicts.txt"
		;;
	esac
done < <(git status --porcelain=v1 -z --untracked-files=no)

if [[ -s "$OUT_DIR/conflicts.txt" ]]; then
	sort -o "$OUT_DIR/conflicts.txt" "$OUT_DIR/conflicts.txt"
	git merge --abort
	git checkout --quiet --detach "$base"
	{
		echo "Merging Godot \`$UPSTREAM_BRANCH\` through [\`$upstream_short\`](https://github.com/godotengine/godot/commit/$upstream_sha) into \`$BASE_BRANCH\` (\`${base_sha:0:8}\`) has conflicts. No branch was pushed and no pull request was opened."
		echo
		echo "Upstream commits not yet in \`$BASE_BRANCH\`: $commit_count (previous upstream base \`$previous_short\`)."
		echo
		echo "### Conflicting files"
		echo
		echo "The two letters are the \`git status\` code: \`UU\` both modified, \`AA\` both added, \`UD\` deleted upstream, \`AU\`/\`UA\`/\`DD\` rename conflicts."
		echo
		markdown_list "$OUT_DIR/conflicts.txt"
		echo
		echo "### What to do"
		echo
		echo "1. Merge locally: \`git fetch $UPSTREAM_URL $UPSTREAM_BRANCH && git merge --no-ff FETCH_HEAD\` on a branch from \`$BASE_BRANCH\`."
		echo "2. Resolve the files above, keeping EGP's scope (see UPSTREAM-SYNC.md)."
		echo "3. Open a pull request. A maintainer reviews it before it is merged."
		echo
		echo "This issue is updated on every scheduled run and closed automatically once \`$BASE_BRANCH\` contains the upstream head or a clean sync pull request is open."
	} >"$OUT_DIR/issue-body.md"
	output conflict_count "$(wc -l <"$OUT_DIR/conflicts.txt")"
	output result conflict
	exit 0
fi

# Upstream added a file under a path EGP removed: do not bring it back.
while IFS= read -r -d '' path; do
	if is_removed_path "$path"; then
		git rm --quiet --force --sparse -- "$path"
		echo "$path" >>"$OUT_DIR/skipped-added.txt"
	fi
done < <(git diff --cached --name-only -z --diff-filter=A "$base")

sort -o "$OUT_DIR/skipped-modified.txt" "$OUT_DIR/skipped-modified.txt"
sort -o "$OUT_DIR/skipped-added.txt" "$OUT_DIR/skipped-added.txt"
skipped_modified=$(wc -l <"$OUT_DIR/skipped-modified.txt")
skipped_added=$(wc -l <"$OUT_DIR/skipped-added.txt")

# The committer identity marks the commit as made by this workflow ("held" check above).
GIT_AUTHOR_NAME="$BOT_NAME" GIT_AUTHOR_EMAIL="$BOT_EMAIL" \
	GIT_COMMITTER_NAME="$BOT_NAME" GIT_COMMITTER_EMAIL="$BOT_EMAIL" \
	git commit --quiet --no-verify -m "Merge godotengine/godot $UPSTREAM_BRANCH through $upstream_short" \
	-m "Automated upstream sync of $commit_count commit(s), previous upstream base $previous_short.
Kept deleted: $skipped_modified upstream-modified file(s) that EGP removed.
Not added: $skipped_added upstream file(s) under removed paths.
Prepared by .github/workflows/upstream_sync.yml. Review before merging."

changed_files=$(git diff --name-only "$base" HEAD | wc -l)
output changed_files "$changed_files"

{
	echo "Automated sync of Godot \`$UPSTREAM_BRANCH\` through [\`$upstream_short\`](https://github.com/godotengine/godot/commit/$upstream_sha), prepared by \`.github/workflows/upstream_sync.yml\`. No AI wrote this change: it is a plain \`git merge\` with upstream history and authorship intact."
	echo
	echo "| | |"
	echo "| --- | --- |"
	echo "| Upstream range | [\`$previous_short...$upstream_short\`](https://github.com/godotengine/godot/compare/$merge_base...$upstream_sha) |"
	echo "| Upstream commits | $commit_count |"
	echo "| Files changed against \`$BASE_BRANCH\` | $changed_files |"
	echo "| Conflicts | none |"
	echo
	echo "**This pull request is never merged automatically.** A maintainer reviews it and merges it with a merge commit (not squash or rebase), so upstream history is kept."
	echo
	echo "### Review checklist"
	echo
	echo "- [ ] Shared files changed upstream still fit EGP's scope (Vulkan and Forward+, Windows x64 and Linux x86_64, .NET 11 C# and native C++)."
	echo "- [ ] The skipped files below are right to skip, and nothing new belongs in \`.github/upstream_sync/removed_paths.txt\`."
	echo "- [ ] No upstream file was added that only serves a removed feature."
	echo "- [ ] Affected components were rebuilt and the nearest relevant checks ran."
	echo "- [ ] Follow-up: advance the integration repository's pins after this merges."
	echo
	echo "### Upstream changes skipped automatically"
	echo
	echo "<details><summary>$skipped_modified upstream-modified file(s) that EGP deleted (kept deleted)</summary>"
	echo
	markdown_list "$OUT_DIR/skipped-modified.txt"
	echo
	echo "</details>"
	echo
	echo "<details><summary>$skipped_added new upstream file(s) under removed paths (not added)</summary>"
	echo
	markdown_list "$OUT_DIR/skipped-added.txt"
	echo
	echo "</details>"
	echo
	echo "### Upstream commits"
	echo
	echo "<details><summary>$(wc -l <"$OUT_DIR/commits.txt") non-merge commit(s)</summary>"
	echo
	markdown_list "$OUT_DIR/commits.txt"
	echo
	echo "</details>"
} >"$OUT_DIR/pr-body.md"

output result clean
