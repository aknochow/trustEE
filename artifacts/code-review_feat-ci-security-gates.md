## Code Review: trustEE (feat/ci-security-gates)

### Verdict: READY_FOR_HUMAN_REVIEW

### Scores
| Lens | Score | Findings |
|---|---|---|
| Functionality | 100.0% | 0 |
| Security | 100.0% | 0 |
| Quality | 95.0% | 1 |
| **Overall** | **98.3%** | |

### Findings

#### Critical
None.

#### Major
None.

#### Minor
1. **[Quality]** **.github/workflows/repo-scan.yml:60** The prefer-base-ref / fall-back-with-warning rule is copy-pasted into both steps
   - **Evidence**: `          set -euo pipefail
          script=trusted/scripts/ee_repo_scan.py
          if [ ! -f "$script" ]; then
            script=tree/scripts/ee_repo_scan.py
            echo "::warning title=Trusted scanner missing::ee_repo_scan.py is not on the base ref, so the pull request's own copy is being run. Expected only while the scanner is first landing."
          fi
          python3 "$script" --root tree`
   - **Confidence**: MEDIUM
   - **Fix**: The identical resolution rule appears twice in the same file (lines 66-73 differ only in the filename and the warning text). Resolve both scripts once in a preceding step and pass the directory to both run commands, so the rule has a single definition, e.g. add before the two steps:

  - name: Resolve the trusted scripts
    id: trusted
    run: |
      set -euo pipefail
      dir=trusted/scripts
      if [ ! -f "$dir/ee_repo_scan.py" ] || [ ! -f "$dir/ee_lock_check.py" ]; then
        dir=tree/scripts
        echo "::warning title=Trusted scanners missing::the scanner scripts are not on the base ref, so the pull request's own copies are being run. Expected only while the scanners are first landing."
      fi
      echo "dir=$dir" >> "$GITHUB_OUTPUT"

then run `python3 ${{ steps.trusted.outputs.dir }}/ee_repo_scan.py --root tree` and `python3 ${{ steps.trusted.outputs.dir }}/ee_lock_check.py --root tree`. Divergence between the two copies is worth avoiding here specifically: if the trusted path convention is changed in one block and not the other, the stale block silently drops back to the tree copy and the only signal is an annotation that reads like the expected loading-window warning.
   - **Points**: 5
   - **Verification**: ✓ Verified — I read the whole workflow file and the claim holds literally: the same prefer-base-ref / fall-back-with-warning block appears twice, in the step at lines 52-60 and again at lines 65-73, and the two blocks are character-for-character identical apart from the script filename (`ee_repo_scan.py` vs `ee_lock_check.py`) and the two warning strings ("Trusted scanner missing" vs "Trusted lock check missing"). The finding's stated line range (66-73) matches the second block; its location anchor line 60 is the last line of the first block, i.e. the same code. There is no shared `env:`/`with:` or reusable composite action elsewhere in the file that would already deduplicate the rule — each step re-implements it inline. I looked for a refutation (e.g. that the two blocks actually differ in logic, or that deduplication already exists) and found none. Note one caveat about the finding's *suggested fix*, not its claim: the proposed single resolution step uses `[ ! -f "$dir/ee_repo_scan.py" ] || [ ! -f "$dir/ee_lock_check.py" ]`, which would couple the two checks so that a missing lock-checker also forces the scan step onto the tree copy — a behavioral change the current code deliberately avoids (the file's comment says the fallback "applies to exactly one pull request" per script). That is an argument about the fix's quality, not a refutation that the duplication exists, so the finding stands as a Minor quality/style observation.
     >
     > ````
     > From .github/workflows/repo-scan.yml:
     > 
     > Step 1 (lines 53-60):
     > ```
     >         run: |
     >           set -euo pipefail
     >           script=trusted/scripts/ee_repo_scan.py
     >           if [ ! -f "$script" ]; then
     >             script=tree/scripts/ee_repo_scan.py
     >             echo "::warning title=Trusted scanner missing::ee_repo_scan.py is not on the base ref, so the pull request's own copy is being run. Expected only while the scanner is first landing."
     >           fi
     >           python3 "$script" --root tree
     > ```
     > 
     > Step 2 (lines 66-73):
     > ```
     >         run: |
     >           set -euo pipefail
     >           script=trusted/scripts/ee_lock_check.py
     >           if [ ! -f "$script" ]; then
     >             script=tree/scripts/ee_lock_check.py
     >             echo "::warning title=Trusted lock check missing::ee_lock_check.py is not on the base ref, so the pull request's own copy is being run. Expected only while the check is first landing."
     >           fi
     >           python3 "$script" --root tree
     > ```
     > ````

#### Nit
1. **[Security]** **scripts/ee_repo_scan.py:108** The `git ls-files` subprocess call being modified here passes no `timeout=`, yet the very next line has a `except subprocess.TimeoutExpired:` handler that reports 'did not return within 60s'. The full argument list of the call is visible in the diff (`subprocess.run(`, the argv list, `cwd=root`, `capture_output`, `text`, `check`, then `).stdout`) and contains no timeout, so the `TimeoutExpired` branch is unreachable dead code. A locked index or a pathologically large tree will block the scan step until the workflow-level timeout instead of failing fast.
   - **Evidence**: `        out = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        ).stdout`

### Path to 100%
Each item is an agent-ready fix prompt — paste into your coding agent
to apply:

1. **[Quality] .github/workflows/repo-scan.yml:60** (+5 points)
   > In `.github/workflows/repo-scan.yml` at line 60, `          set -euo pipefail
          script=trusted/scripts/ee_repo_scan.py
          if [ ! -f "$script" ]; then
            script=tree/scripts/ee_repo_scan.py
            echo "::warning title=Trusted scanner missing::ee_repo_scan.py is not on the base ref, so the pull request's own copy is being run. Expected only while the scanner is first landing."
          fi
          python3 "$script" --root tree` — The prefer-base-ref / fall-back-with-warning rule is copy-pasted into both steps
   > The identical resolution rule appears twice in the same file (lines 66-73 differ only in the filename and the warning text). Resolve both scripts once in a preceding step and pass the directory to both run commands, so the rule has a single definition, e.g. add before the two steps:

  - name: Resolve the trusted scripts
    id: trusted
    run: |
      set -euo pipefail
      dir=trusted/scripts
      if [ ! -f "$dir/ee_repo_scan.py" ] || [ ! -f "$dir/ee_lock_check.py" ]; then
        dir=tree/scripts
        echo "::warning title=Trusted scanners missing::the scanner scripts are not on the base ref, so the pull request's own copies are being run. Expected only while the scanners are first landing."
      fi
      echo "dir=$dir" >> "$GITHUB_OUTPUT"

then run `python3 ${{ steps.trusted.outputs.dir }}/ee_repo_scan.py --root tree` and `python3 ${{ steps.trusted.outputs.dir }}/ee_lock_check.py --root tree`. Divergence between the two copies is worth avoiding here specifically: if the trusted path convention is changed in one block and not the other, the stale block silently drops back to the tree copy and the only signal is an annotation that reads like the expected loading-window warning.

### Needs Human Judgment
LOW-confidence findings above require human verification. This review
does not understand business context, domain intent, organizational
constraints, or deployment environment specifics.

### PR/MR Context

# Commits 5b0d791..95d77a6 (feat/ci-security-gates)

## Commit messages (untrusted data)

> fix(ci): run the scanners from the base ref, and correct two workflow claims
> 
> Third review pass, one finding with teeth.
> 
> - The repository scan and lock check now execute the scanner from the pull
>   request's base commit, with `--root` pointed at the checked-out pull request
>   tree. Previously the gate ran the pull request's own copy of itself, so a
>   change could add a credential and edit the scanner to skip it in the same
>   commit. The script is the policy; the policy has to come from somewhere the
>   change cannot rewrite. The smoke test deliberately keeps running from the
>   change, because that gate is testing the artifact the change produces.
> - Corrected the "drift is loud" claim in ee-publish.yml and the design
>   decision. A shared input that drifts fails loudly in both workflows, but a
>   gate added to ee.yml alone is not detected by the publish workflow: it would
>   publish without it. Both files have to be edited together and CI will not
>   catch a change that touches only one.
> - ee.yml cancels superseded runs again. It builds, gates and uploads an
>   artifact, so there is no half-published state to protect, unlike the publish
>   workflow next to it.
> - The publish matrix now cancels the sibling architecture on failure, so a
>   broken build does not leave one tag moved and the other not. That narrows the
>   window rather than closing it: a job that fails after pushing has already
>   moved its tag. Making the pair consistent is the release manifest's job,
>   which only publishes when both digests exist.
> 
> Declined: the claim that the kubectl assertion probes the host. It lives inside
> the check that runs as `python3 -c` in the container, so it inspects the image,
> not the runner.
> 
> Signed-off-by: Adam Knochowski <aknochow@redhat.com>
> 
> fix(ci): fall back loudly while a scanner is first landing
> 
> The trusted-ref change broke its own pull request: the base commit cannot
> contain ee_repo_scan.py or ee_lock_check.py, because this is the change that
> adds them, so there was no trusted copy to run and the job failed outright.
> 
> Prefer the base-ref copy, fall back to the copy under review only when the base
> has none, and emit a ::warning:: annotation when that happens so it is visible
> instead of quiet. The window is exactly one pull request; from the next commit
> the base copy exists.
> 
> Verified the failure path first: the job failed with the trusted script absent,
> which is what surfaced this.
> 
> Signed-off-by: Adam Knochowski <aknochow@redhat.com>

## Files changed
.github/workflows/ee-publish.yml | 16 ++++++++++++----
 .github/workflows/ee.yml         |  5 ++++-
 .github/workflows/repo-scan.yml  | 41 +++++++++++++++++++++++++++++++++++++---
 docs/design-decisions.md         | 36 ++++++++++++++++++++++++++++++++---
 scripts/ee_lock_check.py         | 20 ++++++++++++++++----
 scripts/ee_repo_scan.py          | 21 +++++++++++++++-----
 6 files changed, 119 insertions(+), 20 deletions(-)


### Security Scan (ai-guardian)
No findings: clean scan.

### Limitations
This review was performed by an AI agent via a deterministic Ansible
pipeline (aknochow.openai). It is a first pass, not a final approval. Final
approval belongs to human maintainers.
