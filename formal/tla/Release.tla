------------------------------ MODULE Release ------------------------------
(***************************************************************************)
(* The release workflows: .github/workflows/release.yml and pypi.yml.      *)
(* A run builds the distributions, attaches them to the GitHub release,    *)
(* writes SHA256SUMS and publishes to PyPI, crates.io and npm. A run can   *)
(* stop between any two steps and be started again, either re-using the    *)
(* earlier build ("re-run failed jobs") or building afresh (start by hand  *)
(* with the tag). A new build is assumed to produce different bytes.       *)
(*                                                                         *)
(* FixSums = FALSE and FixRetry = FALSE are the workflow before the fixes, *)
(* kept so that CI can check that the model still finds each fault.         *)
(***************************************************************************)
EXTENDS Naturals

CONSTANTS Files,        \* distributions attached to the release
          Crates,       \* number of crates, published in dependency order
          MaxBuilds,    \* number of different builds
          MaxFailures,  \* number of runs that stop part way
          FixSums,      \* SHA256SUMS is rewritten from the attached assets
          FixRetry      \* pypi.yml is always dispatched and skips existing files

VARIABLES pc,        \* step of the current run, "idle" if none
          builds,    \* number of builds made so far
          run,       \* build used by the current run
          release,   \* file |-> build attached to the release, 0 if absent
          sums,      \* file |-> build listed in SHA256SUMS, 0 if no SHA256SUMS
          pypi,      \* file |-> build on PyPI, 0 if absent
          crates,    \* crates published: the first `crates` in order
          npm,
          failures

vars == <<pc, builds, run, release, sums, pypi, crates, npm, failures>>

Absent == [f \in Files |-> 0]
Of(b) == [f \in Files |-> b]
Uploaded == \A f \in Files : release[f] # 0
HasSums == sums # Absent
Matches == HasSums /\ \A f \in Files : release[f] = sums[f]
Complete == (\A f \in Files : pypi[f] # 0) /\ crates = Crates /\ npm

Init == /\ pc = "idle" /\ builds = 0 /\ run = 0
        /\ release = Absent /\ sums = Absent /\ pypi = Absent
        /\ crates = 0 /\ npm = FALSE /\ failures = 0

Start ==
    /\ pc = "idle" /\ ~Complete
    /\ \/ /\ builds < MaxBuilds /\ builds' = builds + 1 /\ run' = builds + 1
       \/ /\ builds > 0 /\ run' = builds /\ UNCHANGED builds
    /\ pc' = "upload"
    /\ UNCHANGED <<release, sums, pypi, crates, npm, failures>>

(* github-release: assets already attached are never replaced. *)
Upload(f) ==
    /\ pc = "upload" /\ release[f] = 0
    /\ release' = [release EXCEPT ![f] = run]
    /\ UNCHANGED <<pc, builds, run, sums, pypi, crates, npm, failures>>

(* Before the fix SHA256SUMS was one more asset, listing this run's build,  *)
(* uploaded in any order and only if missing.                               *)
UploadSums ==
    /\ ~FixSums /\ pc = "upload" /\ ~HasSums
    /\ sums' = Of(run)
    /\ UNCHANGED <<pc, builds, run, release, pypi, crates, npm, failures>>

(* After the fix SHA256SUMS is rewritten from the attached assets. *)
FinishUpload ==
    /\ pc = "upload" /\ Uploaded
    /\ IF FixSums THEN sums' = release ELSE HasSums /\ UNCHANGED sums
    /\ pc' = "pypi"
    /\ UNCHANGED <<builds, run, release, pypi, crates, npm, failures>>

(* release.yml skipped PyPI when the version existed, even with files       *)
(* missing. The fix always dispatches pypi.yml, which skips existing files. *)
SkipPyPI ==
    /\ ~FixRetry /\ pc = "pypi" /\ \E f \in Files : pypi[f] # 0
    /\ pc' = "crates"
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, npm, failures>>

Dispatching == FixRetry \/ \A f \in Files : pypi[f] = 0

(* pypi.yml verifies every file against SHA256SUMS before uploading any. *)
RejectChecksums ==
    /\ pc = "pypi" /\ Dispatching /\ ~Matches
    /\ pc' = "idle"
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, npm, failures>>

(* Before the fix a dispatched upload could only start on an empty version, *)
(* but it then proceeds file by file.                                       *)
PublishPyPI(f) ==
    /\ pc \in {"pypi", "uploading"} /\ Matches /\ pypi[f] = 0
    /\ pc = "uploading" \/ Dispatching
    /\ pypi' = [pypi EXCEPT ![f] = release[f]]
    /\ pc' = "uploading"
    /\ UNCHANGED <<builds, run, release, sums, crates, npm, failures>>

FinishPyPI ==
    /\ pc \in {"pypi", "uploading"} /\ \A f \in Files : pypi[f] # 0
    /\ pc = "uploading" \/ (FixRetry /\ Matches)
    /\ pc' = "crates"
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, npm, failures>>

PublishCrate ==
    /\ pc = "crates" /\ crates < Crates
    /\ crates' = crates + 1
    /\ UNCHANGED <<pc, builds, run, release, sums, pypi, npm, failures>>

FinishCrates ==
    /\ pc = "crates" /\ crates = Crates
    /\ pc' = "npm"
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, npm, failures>>

PublishNpm ==
    /\ pc = "npm"
    /\ npm' = TRUE /\ pc' = "idle"
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, failures>>

Fail ==
    /\ pc # "idle" /\ failures < MaxFailures
    /\ failures' = failures + 1 /\ pc' = "idle"
    /\ UNCHANGED <<builds, run, release, sums, pypi, crates, npm>>

Progress ==
    \/ Start \/ UploadSums \/ FinishUpload \/ SkipPyPI \/ RejectChecksums
    \/ FinishPyPI \/ PublishCrate \/ FinishCrates \/ PublishNpm
    \/ \E f \in Files : Upload(f) \/ PublishPyPI(f)

Done == Complete /\ pc = "idle" /\ UNCHANGED vars

Next == Progress \/ Fail \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Progress)

TypeOK ==
    /\ pc \in {"idle", "upload", "pypi", "uploading", "crates", "npm"}
    /\ run \in 0..MaxBuilds /\ crates \in 0..Crates /\ failures \in 0..MaxFailures

(* Once the GitHub release step has passed, SHA256SUMS matches the assets. *)
ChecksumsMatch == pc \in {"pypi", "uploading", "crates", "npm"} => Matches

(* A file on PyPI is always the one attached to the release. *)
PyPIFromRelease == \A f \in Files : pypi[f] # 0 => pypi[f] = release[f]

(* Retrying finishes the release in every registry. *)
EventuallyComplete == <>[]Complete
=============================================================================
