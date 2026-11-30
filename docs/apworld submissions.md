# APWorld submissions

The website has a page where anyone can submit an `.apworld` (`/apworlds/submit`). Each submission is tested with
the same checks as the [Archipelago Index](https://github.com/ionium-ap/Archipelago-index), which is what
[aptests.ionium.fyi](https://aptests.ionium.fyi/) runs:

* **Unit tests:** Archipelago's `WorldTestBase` battery for the world and the `test/general` suite, with only that world
  loaded (modeled on the Index's `ap_tests.py`).
* **Fuzzing:** [ionium-ap/Archipelago-fuzzer](https://github.com/ionium-ap/Archipelago-fuzzer) at the commit the Index
  pins, in the Index's 11 variants: `default` and `no-restrictive-starts`, plus 9 targeted checks (collect
  accessibility, determinism, generic entrance randomizer, indirect conditions, item/location count, lambda capture,
  placement references, output placement, Universal Tracker).

The tests run on Slotlock.GG's own core (not the Index's Archipelago build), since that is what the world will run on.
By default the fuzz variants run a tenth of the Index's generation counts (500 and 50 instead of 5000 and 500).

A submission **passes** when its unit tests pass and every fuzz variant stays under its failure limit: 10% for
`default` and 1% for the others (`APWORLD_TESTS_FAILURE_LIMITS`; the Index uses 1% everywhere). OptionErrors don't
count, as in the Index. `check-ut` (Universal Tracker support) is shown but can't fail a submission on its own
(`APWORLD_TESTS_ADVISORY_CHECKS`). A variant also fails if the fuzzer crashes or more than 80% of the
generations hit an OptionError. A variant stops as soon as its limit's share of the planned generations has failed, since it
can't pass any more, so failing worlds finish much sooner.

Admins see the results at `/admin/apworlds`, sign in with Discord, and can download each `.apworld` and its test report.

## Setting it up

Submitted worlds are untrusted code, so each one runs in its own Docker container with no network access, no Linux
capabilities, and CPU, memory and process limits. The website server needs Docker.

1. Build the tester image from the repository root:

   ```sh
   docker build -f deploy/apworld-tester/Dockerfile -t slotlock-apworld-tester .
   ```

   This needs BuildKit (on Ubuntu: `apt install docker-buildx`). Docker's legacy builder ignores
   `deploy/apworld-tester/Dockerfile.dockerignore`, which leaves the test suite out of the image and fails every
   submission. Rebuild the image whenever you update Slotlock.GG, so submissions are tested on the current core.

2. Create a Discord application at <https://discord.com/developers/applications>. Under OAuth2, add
   `https://<your site>/admin/discord/callback` as a redirect, and copy the client ID and secret.

3. Add this to the website's `config.yaml`:

   ```yaml
   APWORLD_TESTS_ENABLED: true
   DISCORD_CLIENT_ID: "123456789012345678"
   DISCORD_CLIENT_SECRET: "..."
   ADMIN_DISCORD_IDS: ["your Discord user id"]  # Discord: Settings > Advanced > Developer Mode, then right-click yourself > Copy User ID
   SECRET_KEY: "a long random string"  # also signs the website's session cookies
   ```

   Optional settings, with their defaults:

   ```yaml
   APWORLD_TESTS_IMAGE: "slotlock-apworld-tester:latest"
   APWORLD_TESTS_DOCKER: "docker"           # docker command
   APWORLD_TESTS_CPUS: 4                    # per container
   APWORLD_TESTS_CPU_SHARES: 256            # CPU priority of the tests; 1024 is normal
   APWORLD_TESTS_MEMORY: "4g"               # per container
   APWORLD_TESTS_JOBS: 4                    # parallel fuzzer generations
   APWORLD_TESTS_GENERATION_TIMEOUT: 30     # seconds per generation, as in the Index
   APWORLD_TESTS_RUNS_FULL: 500             # the Index uses 5000
   APWORLD_TESTS_RUNS_CHECK: 50             # the Index uses 500
   APWORLD_TESTS_MAX_SECONDS: 10800         # a whole test run is stopped after this
   APWORLD_TESTS_CONCURRENCY: 1             # submissions tested at the same time
   APWORLD_TESTS_MAX_UPLOAD_MB: 32
   APWORLD_TESTS_MAX_PENDING: 3             # waiting submissions per visitor
   DISCORD_REDIRECT_URI: ""                 # defaults to this site's /admin/discord/callback
   ```

4. Start the website with `WebHost.py`. It starts the test queue when `APWORLD_TESTS_ENABLED` is on.

If the website itself runs in a container, give it the Docker CLI and mount the host's Docker socket
(`/var/run/docker.sock`). Anything that can use that socket controls the host's Docker, so keep that container locked down.

For development without Docker, `APWORLD_TESTS_RUNNER: local` runs submissions directly with Python, from a throwaway
copy of the core. Set `APWORLD_TESTS_FUZZER_DIR` to a checkout of the fuzzer. The `no-restrictive-starts` and
`check-gerpocalypse` variants are skipped, because they need worlds that only the tester image has. **Never use local
mode on a public site**: a submitted world could do anything the website can.

## Testing a file by hand

```sh
docker run --rm -i --network none slotlock-apworld-tester < my_world.apworld > result.tar.gz
```

Pass `--runs-full`, `--runs-check`, `--jobs` or `--generation-timeout` after the image name to change the run counts.
`result.tar.gz` holds `result.json`, the logs, and example YAMLs and tracebacks for failed generations.

## Including passed worlds in the next release

On a passed submission's page, admins can press **Include in next release**. The website then unpacks the `.apworld`
into `worlds/<name>` (dropping the build-only `version` and `compatible_version` manifest keys), commits it to the
release branch and pushes. A world that is already bundled is replaced. **Remove from next release** commits its
removal again. The "In the next release" filter on `/admin/apworlds` lists what has been added.

Releases are only built when a version tag is pushed, so these commits never start a release by themselves.

To set it up, create an SSH key for the website's user and add its public half to the repository as a deploy key with
write access (Settings > Deploy keys), then add to `config.yaml`:

```yaml
APWORLD_RELEASE_ENABLED: true
APWORLD_RELEASE_SSH_KEY: "/home/slotlock/.ssh/release_deploy_key"
# defaults:
APWORLD_RELEASE_REPO: "git@github.com:SlotlockGG/Slotlock.GG.git"
APWORLD_RELEASE_BRANCH: "main"
APWORLD_RELEASE_CHECKOUT: "release-checkout"   # a separate clone the website keeps for these commits
APWORLD_RELEASE_GIT_NAME: "Slotlock.GG website"
APWORLD_RELEASE_GIT_EMAIL: "website@slotlockgg.com"
```

The website's user also needs GitHub's host key in its `known_hosts` (`ssh-keyscan github.com`).
