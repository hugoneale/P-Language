# ppm: the P-Type package manager

```text
ppm init NAME                  new package: p.toml + src/lib.p
ppm add NAME[@REQ]             add a dependency (REQ like ^1.2, ~1.2.3, >=1,<2) and install
ppm add NAME --path DIR        local dependency          ppm add NAME --git URL [--rev R]
ppm install | update [NAME]    install from p.lock | re-resolve to the newest allowed versions
ppm tree | list | search TEXT  inspect
ppm audit                      which capabilities each installed package really uses
ppm verify                     installed files still match p.lock
ppm publish [--registry R]     verify every module compiles, then publish
ppm test                       run every `fn test_*` in tests/*.p   (return 1 = pass)
```

## Manifest: p.toml
```text
[package]
name = "acme_codec"
version = "1.2.0"
description = "base64 and friends"

[dependencies]
strx = "^1"
local = { path = "../local" }

[capabilities]
requires = ["io.log"]     # what THIS package needs (must list everything its source uses)
allow    = ["io.log"]     # what THIS project permits its dependencies to use

[registry]
path = "../registry"      # or an http(s) URL; $PPM_REGISTRY overrides
```
Using a package: `use acme_codec.base64` is not valid (names are identifiers); name packages with letters, digits and `_`: `use acme_codec.base64 as b64`. `p_modules/NAME/` holds the package's `src/` folder, and `use NAME` alone finds `p_modules/NAME/lib.p`.

## Why it is safe to install other people's code
1. **Capabilities are checked at install time.** A P-Type function can only call host functions it declares (`!io.log`), and callers must hold a superset. `ppm` scans every installed module for `!cap` use. If a package uses or declares a capability your project did not list under `allow`, the install is **refused** with the exact capability named. A pure package (no `!cap`) can never touch the outside world, whatever it contains.
2. **Hash pinning.** `p.lock` stores a sha256 per package (of the tarball for registry packages, of the file tree for path and git packages) plus a tree hash of what was installed. A changed registry tarball, a changed path dependency or an edited installed file is detected (`HASH MISMATCH`, `ppm verify`).
3. **Immutable versions.** Publishing an existing version fails.
4. **Publish gate.** `ppm publish` compiles and verifies every module and refuses if a capability is used but not declared.
5. **Safe unpacking.** Tarballs may only contain regular files inside the package directory.
6. **Everything is still verified at load.** Even a malicious package that got installed cannot violate memory safety; the verifier does not trust source or packages.

What it does not do: it does not sandbox the *time* a package takes (a pure package can loop forever), and a capability you allow is allowed fully. Signatures from a publisher key are not implemented; the registry is trusted for availability, not integrity (hashes are).

## Resolution
Semver (`MAJOR.MINOR.PATCH`). `^1.2.3` = `>=1.2.3, <2.0.0` (for 0.x the minor is the breaking boundary). One version per package across the whole tree: constraints from every dependent are intersected and the highest satisfying version wins; an impossible set is reported with who asked for what. `p.lock` keeps you on the versions you have until `ppm update`.

## Registries
A registry is a plain directory:
```text
index.json                      name -> version -> {sha256, deps, caps, description}
pkgs/NAME/VERSION.tar.gz
```
so a GitHub Pages site, an S3 bucket or `python3 -m http.server` is a registry. Tested: install from `http://127.0.0.1:PORT` works end to end.

## Tests
`tests/test_ppm.py` covers publish/immutability, compile gate, undeclared-capability refusal, semver choice (^1 picks 1.2.0 not 2.0.0), transitive resolution, lock stability and update, tamper detection (installed file and registry tarball), unsatisfiable constraints, capability gate and audit, HTTP registry, path and git dependencies, and `ppm test`.
