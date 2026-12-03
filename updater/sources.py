import json
import re
import urllib.request
from xml.dom import minidom, pulldom

USER_AGENT = 'android_vendor_partner_gms-updater'

_cache = {}


def fetch(url: str) -> str:
    if url not in _cache:
        request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(request, timeout=60) as response:
            _cache[url] = response.read().decode('utf-8')
    return _cache[url]


class ApkRelease:
    version_name: str
    version_code: int
    download_url: str

    def __init__(self, version_name: str, version_code: int, download_url: str):
        self.version_name = version_name
        self.version_code = version_code
        self.download_url = download_url


class MicrogRelease:
    tag: str
    gms: ApkRelease
    vending: ApkRelease

    def __init__(self, tag: str, gms: ApkRelease, vending: ApkRelease):
        self.tag = tag
        self.gms = gms
        self.vending = vending


def _child_el_content(el: minidom.Element, tag_name: str):
    return el.getElementsByTagName(tag_name).item(0).firstChild.data


def fdroid_recommended_release(repo: str, application_id: str) -> ApkRelease:
    doc = pulldom.parseString(fetch('{}/index.xml'.format(repo)))
    for event, node in doc:
        if event == pulldom.START_ELEMENT and node.tagName == 'application':
            if node.getAttribute('id') == application_id:
                doc.expandNode(node)
                marketvercode = _child_el_content(node, 'marketvercode')
                for p in node.getElementsByTagName('package'):
                    if _child_el_content(p, 'versioncode') == marketvercode:
                        return ApkRelease(
                            _child_el_content(p, 'version'),
                            int(marketvercode),
                            '{}/{}'.format(repo, _child_el_content(p, 'apkname'))
                        )
    raise Exception('Did not find {} in repo {}'.format(application_id, repo))


def microg_latest_release() -> MicrogRelease:
    """The latest stable GmsCore release on GitHub: the same place
    vendorsetup.sh downloads GmsCore and FakeStore from."""
    release = json.loads(fetch('https://api.github.com/repos/microg/GmsCore/releases/latest'))
    tag = release['tag_name']

    def asset(application_id: str) -> ApkRelease:
        pattern = re.compile(r'^{}-(\d+)\.apk$'.format(re.escape(application_id)))
        for a in release['assets']:
            m = pattern.match(a['name'])
            if m:
                return ApkRelease(tag, int(m.group(1)), a['browser_download_url'])
        raise Exception('Did not find {} in microG release {}'.format(application_id, tag))

    return MicrogRelease(tag, asset('com.google.android.gms'), asset('com.android.vending'))


def version_tuple(version: str):
    return tuple(int(part) for part in version.lstrip('v').split('.'))


def aurora_latest_release() -> ApkRelease:
    """The latest Aurora Store release tagged on GitLab, downloaded from
    auroraoss.com like vendorsetup.sh does."""
    releases = json.loads(fetch(
        'https://gitlab.com/api/v4/projects/AuroraOSS%2FAuroraStore/releases?per_page=20'))
    stable = [r['tag_name'] for r in releases
              if not r.get('upcoming_release') and re.fullmatch(r'\d+(\.\d+)*', r['tag_name'])]
    if not stable:
        raise Exception('Did not find a stable Aurora Store release on GitLab')
    version = max(stable, key=version_tuple)
    return ApkRelease(
        version,
        0,
        'https://auroraoss.com/downloads/AuroraStore/Release/AuroraStore-{}.apk'.format(version)
    )
