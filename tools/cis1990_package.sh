#!/usr/bin/env bash
# Build the CIS 1990 Gradescope artifacts for the current commit:
#   dist/cis1990/entropytrade-<sha>-source.zip  source, docs, eval cases/results, data/r2-demo
#   dist/cis1990/git-log-stat-<sha>.txt         git log --stat export
#   dist/cis1990/MANIFEST-<sha>.txt             commit, exclusions and SHA-256 digests
# Earlier non-course evidence under data/ (≈300 MB of *-review and public captures) is
# excluded to fit upload limits; it remains in the repository at the same commit.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [ -n "$(git status --porcelain)" ]; then
  echo "Commit or stash changes first; the archive must match a commit." >&2
  exit 1
fi
sha=$(git rev-parse HEAD)
short=${sha:0:12}
out=dist/cis1990
mkdir -p "$out"
mapfile -t top < <(git ls-tree --name-only HEAD | grep -vx data)
git archive --format=zip --prefix="entropytrade-$short/" -o "$out/entropytrade-$short-source.zip" HEAD \
  -- "${top[@]}" data/r2-demo
listing=$(unzip -l "$out/entropytrade-$short-source.zip")
grep -q "data/r2-demo/features/" <<<"$listing" \
  || { echo "data/r2-demo missing from archive" >&2; exit 3; }
git log --stat > "$out/git-log-stat-$short.txt"
{
  echo "commit $sha"
  echo "created $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "excluded: data/* except data/r2-demo (earlier project evidence, not used by the CIS 1990 agent)"
  (cd "$out" && sha256sum "entropytrade-$short-source.zip" "git-log-stat-$short.txt")
} > "$out/MANIFEST-$short.txt"
if [ -n "${GEMINI_API_KEY:-}" ] && unzip -p "$out/entropytrade-$short-source.zip" | grep -aqF "$GEMINI_API_KEY"; then
  echo "Configured key found in the archive; do not upload." >&2
  exit 2
fi
ls -l "$out"
