import glob
import os
import re
import shlex
import shutil
import subprocess

VENDORSETUP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'vendorsetup.sh')


def pinned_signers() -> dict:
    """The signer fingerprints pinned in vendorsetup.sh, e.g. {'FDROID': '4323...'}.
    vendorsetup.sh checks downloads against the same values at build time."""
    with open(VENDORSETUP) as f:
        return dict(re.findall(r'^(\w+)_SIGNER=([0-9a-f]{64})\s*$', f.read(), re.MULTILINE))


def _apksigner() -> list:
    if os.environ.get('APKSIGNER'):
        return shlex.split(os.environ['APKSIGNER'])
    for sdk in (os.environ.get('ANDROID_HOME'), os.environ.get('ANDROID_SDK_ROOT')):
        if sdk:
            candidates = glob.glob(os.path.join(sdk, 'build-tools', '*', 'apksigner'))
            if candidates:
                def key(path):
                    version = os.path.basename(os.path.dirname(path))
                    return [int(p) if p.isdigit() else -1 for p in re.split(r'[.-]', version)]
                return [max(candidates, key=key)]
    found = shutil.which('apksigner')
    if found:
        return [found]
    raise Exception('apksigner not found: set APKSIGNER (e.g. "java -jar /path/to/apksigner.jar") '
                    'or ANDROID_HOME')


def get_apk_signer(file: str) -> str:
    """SHA-256 digest of the APK's signing certificate, as apksigner prints it."""
    output = subprocess.run(_apksigner() + ['verify', '--print-certs', file],
                            capture_output=True, text=True)
    if output.returncode != 0:
        raise Exception('apksigner failed to verify {}: {}'.format(file, output.stderr.strip()))
    # apksigner versions print the signer differently: "Signer #1 certificate
    # ...", "Signer (minSdkVersion=X, maxSdkVersion=Y) certificate ..." or
    # "V3.0 Signer: certificate ...", possibly once per scheme or SDK range: those
    # must all name the same key. "Source Stamp Signer" lines are not matched.
    signers = set(re.findall(
        r'^(?:\S+ )?Signer(?: #\d+| \([^)]*\))?:? certificate SHA-256 digest: ([0-9a-f]{64})$',
        output.stdout, re.MULTILINE))
    if len(signers) != 1:
        raise Exception('Expected exactly one signer in {}, found {}. apksigner output:\n{}'.format(
            file, len(signers), output.stdout))
    return signers.pop()
