------------------------------ MODULE Release ------------------------------
(***************************************************************************)
(* The release workflows: .github/workflows/release.yml and pypi.yml.      *)
(* A run of release.yml builds the distributions, attaches them to the     *)
(* GitHub release and writes SHA256SUMS. Then three jobs run in parallel:  *)
(* one dispatches pypi.yml, a separate run, one publishes to crates.io and *)
(* one to npm. Any step can fail. The operator can re-run the failed jobs  *)
(* of release.yml (same build), re-run pypi.yml, or start release.yml by   *)
(* hand with the tag (a new build, assumed to produce different bytes).    *)
(*                                                                         *)
(* FixSums, FixRetry and WaitForPyPI = FALSE are the workflows before the  *)
(* fixes, kept so that CI can check that the model still finds each fault. *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Files,        \* distributions attached to the release
          Crates,       \* number of crates, published in dependency order
          MaxBuilds,    \* number of different builds
          MaxFailures,  \* number of steps that fail
          FixSums,      \* SHA256SUMS is rewritten from the attached assets
          FixRetry,     \* pypi.yml is always dispatched and skips existing files
          WaitForPyPI,  \* the PyPI job waits for pypi.yml and fails with it
          ByHand,       \* the operator may start release.yml again by hand
          RerunPyPIRun  \* the operator may re-run a failed pypi.yml run

VARIABLES builds,    \* number of builds made so far
          run,       \* build used by the current release.yml run
          stage,     \* "none", "upload" (github-release job), "ghfailed", "publish"
          pj, cj, nj,\* PyPI, crates.io and npm jobs
          py,        \* the latest pypi.yml run
          release,   \* file |-> build attached to the release, 0 if absent
          sums,      \* file |-> build listed in SHA256SUMS, 0 if no SHA256SUMS
          pypi,      \* file |-> build on PyPI, 0 if absent
          crates,    \* crates published: the first `crates` in order
          npm,
          failures

vars == <<builds, run, stage, pj, cj, nj, py, release, sums, pypi, crates, npm, failures>>

Absent == [f \in Files |-> 0]
Of(b) == [f \in Files |-> b]
Uploaded == \A f \in Files : release[f] # 0
HasSums == sums # Absent
Matches == HasSums /\ \A f \in Files : release[f] = sums[f]
AllOnPyPI == \A f \in Files : pypi[f] # 0
Complete == AllOnPyPI /\ crates = Crates /\ npm

Terminal == {"ok", "failed"}
JobsDone == pj \in Terminal /\ cj \in Terminal /\ nj \in Terminal
Idle == stage \in {"none", "ghfailed"} \/ (stage = "publish" /\ JobsDone)
PyActive == py \in {"queued", "uploading"}

Init == /\ builds = 0 /\ run = 0 /\ stage = "none"
        /\ pj = "pending" /\ cj = "pending" /\ nj = "pending" /\ py = "none"
        /\ release = Absent /\ sums = Absent /\ pypi = Absent
        /\ crates = 0 /\ npm = FALSE /\ failures = 0

(* The tag push, or a later start by hand: a new build. *)
Start ==
    /\ Idle /\ ~Complete /\ builds < MaxBuilds
    /\ builds = 0 \/ ByHand
    /\ builds' = builds + 1 /\ run' = builds + 1 /\ stage' = "upload"
    /\ pj' = "pending" /\ cj' = "pending" /\ nj' = "pending"
    /\ UNCHANGED <<py, release, sums, pypi, crates, npm, failures>>

(* "Re-run failed jobs" keeps the build and the jobs that passed. *)
RerunFailed ==
    /\ ~Complete
    /\ \/ /\ stage = "ghfailed" /\ stage' = "upload" /\ UNCHANGED <<pj, cj, nj>>
       \/ /\ stage = "publish" /\ JobsDone
          /\ "failed" \in {pj, cj, nj}
          /\ pj' = IF pj = "failed" THEN "pending" ELSE pj
          /\ cj' = IF cj = "failed" THEN "pending" ELSE cj
          /\ nj' = IF nj = "failed" THEN "pending" ELSE nj
          /\ UNCHANGED stage
    /\ UNCHANGED <<builds, run, py, release, sums, pypi, crates, npm, failures>>

(* github-release: assets already attached are never replaced. *)
Upload(f) ==
    /\ stage = "upload" /\ release[f] = 0
    /\ release' = [release EXCEPT ![f] = run]
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, py, sums, pypi, crates, npm, failures>>

(* Before the fix SHA256SUMS was one more asset, listing this run's build,  *)
(* uploaded in any order and only if missing.                               *)
UploadSums ==
    /\ ~FixSums /\ stage = "upload" /\ ~HasSums
    /\ sums' = Of(run)
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, py, release, pypi, crates, npm, failures>>

(* After the fix SHA256SUMS is rewritten from the attached assets. *)
FinishUpload ==
    /\ stage = "upload" /\ Uploaded
    /\ IF FixSums THEN sums' = release ELSE HasSums /\ UNCHANGED sums
    /\ stage' = "publish"
    /\ UNCHANGED <<builds, run, pj, cj, nj, py, release, pypi, crates, npm, failures>>

(* release.yml skipped PyPI when the version existed, even with files       *)
(* missing. The fix always dispatches pypi.yml, which skips existing files. *)
SkipPyPI ==
    /\ ~FixRetry /\ stage = "publish" /\ pj = "pending" /\ \E f \in Files : pypi[f] # 0
    /\ pj' = "ok"
    /\ UNCHANGED <<builds, run, stage, cj, nj, py, release, sums, pypi, crates, npm, failures>>

Dispatch ==
    /\ stage = "publish" /\ pj = "pending" /\ ~PyActive
    /\ FixRetry \/ pypi = Absent
    /\ py' = "queued"
    /\ pj' = IF WaitForPyPI THEN "waiting" ELSE "ok"
    /\ UNCHANGED <<builds, run, stage, cj, nj, release, sums, pypi, crates, npm, failures>>

FinishWait ==
    /\ pj = "waiting" /\ py \in Terminal
    /\ pj' = py
    /\ UNCHANGED <<builds, run, stage, cj, nj, py, release, sums, pypi, crates, npm, failures>>

(* pypi.yml verifies every file against SHA256SUMS before uploading any. *)
RejectChecksums ==
    /\ py = "queued" /\ ~Matches
    /\ py' = "failed"
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, release, sums, pypi, crates, npm, failures>>

PublishPyPI(f) ==
    /\ PyActive /\ Matches /\ pypi[f] = 0
    /\ pypi' = [pypi EXCEPT ![f] = release[f]]
    /\ py' = "uploading"
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, release, sums, crates, npm, failures>>

FinishPyPI ==
    /\ PyActive /\ Matches /\ AllOnPyPI
    /\ py' = "ok"
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, release, sums, pypi, crates, npm, failures>>

(* Before the fix an upload failed on the first file already on PyPI. *)
RerunPyPI ==
    /\ RerunPyPIRun /\ py = "failed" /\ ~Complete
    /\ FixRetry \/ pypi = Absent
    /\ py' = "queued"
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, release, sums, pypi, crates, npm, failures>>

PublishCrate ==
    /\ stage = "publish" /\ cj = "pending" /\ crates < Crates
    /\ crates' = crates + 1
    /\ UNCHANGED <<builds, run, stage, pj, cj, nj, py, release, sums, pypi, npm, failures>>

FinishCrates ==
    /\ stage = "publish" /\ cj = "pending" /\ crates = Crates
    /\ cj' = "ok"
    /\ UNCHANGED <<builds, run, stage, pj, nj, py, release, sums, pypi, crates, npm, failures>>

PublishNpm ==
    /\ stage = "publish" /\ nj = "pending"
    /\ npm' = TRUE /\ nj' = "ok"
    /\ UNCHANGED <<builds, run, stage, pj, cj, py, release, sums, pypi, crates, failures>>

Fail ==
    /\ failures < MaxFailures /\ failures' = failures + 1
    /\ \/ /\ stage = "upload" /\ stage' = "ghfailed" /\ UNCHANGED <<pj, cj, nj, py>>
       \/ /\ stage = "publish" /\ pj \in {"pending", "waiting"} /\ pj' = "failed"
          /\ UNCHANGED <<stage, cj, nj, py>>
       \/ /\ stage = "publish" /\ cj = "pending" /\ cj' = "failed"
          /\ UNCHANGED <<stage, pj, nj, py>>
       \/ /\ stage = "publish" /\ nj = "pending" /\ nj' = "failed"
          /\ UNCHANGED <<stage, pj, cj, py>>
       \/ /\ PyActive /\ py' = "failed" /\ UNCHANGED <<stage, pj, cj, nj>>
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, npm>>

Progress ==
    \/ Start \/ RerunFailed \/ UploadSums \/ FinishUpload \/ SkipPyPI \/ Dispatch
    \/ FinishWait \/ RejectChecksums \/ FinishPyPI \/ RerunPyPI
    \/ PublishCrate \/ FinishCrates \/ PublishNpm
    \/ \E f \in Files : Upload(f) \/ PublishPyPI(f)

Next == Progress \/ Fail

(* Stuttering is allowed, so a release that cannot go on breaks liveness. *)
Spec == Init /\ [][Next]_vars /\ WF_vars(Progress)

JobStates == {"pending", "waiting", "ok", "failed"}

TypeOK ==
    /\ stage \in {"none", "upload", "ghfailed", "publish"}
    /\ {pj, cj, nj} \subseteq JobStates
    /\ py \in {"none", "queued", "uploading", "ok", "failed"}
    /\ run \in 0..MaxBuilds /\ crates \in 0..Crates /\ failures \in 0..MaxFailures

(* Once the GitHub release step has passed, SHA256SUMS matches the assets. *)
ChecksumsMatch == stage = "publish" => Matches

(* A file on PyPI is always the one attached to the release. *)
PyPIFromRelease == \A f \in Files : pypi[f] # 0 => pypi[f] = release[f]

(* A passing PyPI job means the files are there (with WaitForPyPI). *)
PyPIJobMeansPublished == WaitForPyPI /\ pj = "ok" => AllOnPyPI

(* Retrying finishes the release in every registry. *)
EventuallyComplete == <>[]Complete
=============================================================================
