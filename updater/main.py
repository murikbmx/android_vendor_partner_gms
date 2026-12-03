"""Bump the version files that vendorsetup.sh downloads APKs by.

The APKs themselves are not stored in the repository: vendorsetup.sh downloads
them at build time. This script only finds newer releases, checks that each new
APK is signed by the key pinned in vendorsetup.sh, and updates .version_code
(and .microg_release). Run with --commit to commit, and --push to also push.
"""
import argparse
import os
import sys
import tempfile
import traceback
import urllib.request

import certificates
import git
from sources import (USER_AGENT, ApkRelease, aurora_latest_release, fdroid_recommended_release,
                     microg_latest_release, version_tuple)

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
FDROID_MAIN_REPO = 'https://f-droid.org/repo'

SIGNERS = certificates.pinned_signers()


def read(path: str) -> str:
    with open(os.path.join(REPO, path)) as f:
        return f.read().strip()


def write(path: str, value: str):
    with open(os.path.join(REPO, path), 'w') as f:
        f.write(value)


def verify_download(module: str, release: ApkRelease, signer: str):
    with tempfile.TemporaryDirectory() as tmp:
        apk = os.path.join(tmp, '{}.apk'.format(module))
        print('  downloading {} ...'.format(release.download_url))
        request = urllib.request.Request(release.download_url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(request, timeout=300) as response, open(apk, 'wb') as out:
            while chunk := response.read(1 << 20):
                out.write(chunk)
        actual = certificates.get_apk_signer(apk)
        if actual != SIGNERS[signer]:
            raise Exception('Signature mismatch for {}: expected {}_SIGNER {}, got {}'.format(
                module, signer, SIGNERS[signer], actual))
        print('  verified signature for {}'.format(module))


def update_fdroid(module: str, application_id: str):
    """Returns (changed paths, description) or None."""
    path = '{}/.version_code'.format(module)
    current = int(read(path))
    release = fdroid_recommended_release(FDROID_MAIN_REPO, application_id)
    if release.version_code > current:
        print('{}: {} -> {} ({})'.format(module, current, release.version_code, release.version_name))
        verify_download(module, release, 'FDROID')
        write(path, str(release.version_code))
        return [path], '{} to {}'.format(module, release.version_name)
    report(module, current, release.version_code)
    return None


def update_microg():
    current_tag = read('.microg_release')
    current_gms = int(read('GmsCore/.version_code'))
    current_vending = int(read('FakeStore/.version_code'))
    release = microg_latest_release()
    if version_tuple(release.tag) > version_tuple(current_tag):
        print('microG: {} -> {}'.format(current_tag, release.tag))
        verify_download('GmsCore', release.gms, 'MICROG')
        verify_download('FakeStore', release.vending, 'MICROG')
        write('.microg_release', release.tag)
        write('GmsCore/.version_code', str(release.gms.version_code))
        write('FakeStore/.version_code', str(release.vending.version_code))
        return (['.microg_release', 'GmsCore/.version_code', 'FakeStore/.version_code'],
                'FakeStore and GmsCore to {}'.format(release.tag))
    if (current_gms, current_vending) != (release.gms.version_code, release.vending.version_code) \
            and release.tag == current_tag:
        print('microG: version codes differ from release {}: GmsCore {} vs {}, FakeStore {} vs {}'.format(
            release.tag, current_gms, release.gms.version_code, current_vending, release.vending.version_code))
    report('microG', current_tag, release.tag)
    return None


def update_aurora():
    path = 'AuroraStore/.version_code'
    current = read(path)
    release = aurora_latest_release()
    if version_tuple(release.version_name) > version_tuple(current):
        print('AuroraStore: {} -> {}'.format(current, release.version_name))
        verify_download('AuroraStore', release, 'AURORA')
        write(path, release.version_name)
        return [path], 'AuroraStore to {}'.format(release.version_name)
    report('AuroraStore', current, release.version_name)
    return None


def report(module, current, latest):
    if current == latest:
        print('{} up to date ({}).'.format(module, current))
    else:
        print('{} ahead of latest release ({} > {}).'.format(module, current, latest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--commit', action='store_true', help='commit each update')
    parser.add_argument('--push', action='store_true', help='push the commits (implies --commit)')
    args = parser.parse_args()
    commit = args.commit or args.push

    updaters = [
        lambda: update_fdroid('FDroid', 'org.fdroid.fdroid'),
        lambda: update_fdroid('FDroidPrivilegedExtension', 'org.fdroid.fdroid.privileged'),
        update_microg,
        update_aurora,
        # GsfProxy is no longer released: pinned at the version in GsfProxy/.version_code
    ]

    failed = False
    committed = False
    for updater in updaters:
        try:
            result = updater()
        except Exception:
            traceback.print_exc()
            failed = True
            continue
        if result and commit:
            paths, description = result
            git.commit(paths, 'Update {}'.format(description), REPO)
            committed = True

    if committed and args.push:
        git.push(REPO)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
