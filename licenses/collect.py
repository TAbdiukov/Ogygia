"""Collect license texts without modifying dependency code or emulator files.
Run with the build virtual environment; network access fetches tagged upstream texts.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.metadata as metadata
import json
import re
import sys
import struct
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'licenses'
records = []

if sys.implementation.name != 'cpython' or sys.version_info[:2] != (3, 15):
    raise SystemExit('Use the CPython 3.15 build environment to collect notices.')

def retain(relative, data, source):
    dest = OUT / relative
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return {'file': relative, 'source': source, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def find_tk_license(base):
    """Support the root Tk 8.6 notice and the Tk 9 demo-tree notice."""
    directories = sorted((base / 'tcl').glob('tk[0-9]*'),
                         key=lambda path: tuple(map(int, re.findall(r'\d+', path.name))),
                         reverse=True)
    for directory in directories:
        for relative in ('license.terms', 'demos/license.terms'):
            source = directory / relative
            if source.is_file():
                return source
    return None


packages = ['unicorn', 'pygame-ce', 'pillow', 'pyinstaller', 'altgraph', 'packaging', 'pyinstaller-hooks-contrib', 'pefile', 'pywin32-ctypes']
versions = {}
for package, expected in {'unicorn': '2.1.4', 'pygame-ce': '2.5.8'}.items():
    if metadata.version(package) != expected:
        raise SystemExit('Update tagged upstream license sources for changed dependency: ' + package)
for name in packages:
    dist = metadata.distribution(name)
    versions[name] = {'version': dist.version, 'license': dist.metadata.get('License'), 'license_expression': dist.metadata.get('License-Expression')}
    records.append(retain(name + '/METADATA.txt', dist.read_text('METADATA').encode('utf8'), 'installed distribution metadata: ' + name + ' ' + dist.version))
    for file in dist.files or []:
        path = Path(str(file))
        if '.dist-info' not in str(path) or not any(part.lower().startswith(('license', 'licence', 'copying', 'notice')) for part in path.parts):
            continue
        source = Path(dist.locate_file(file))
        if source.is_file():
            relative = name + '/' + '/'.join(path.parts[1:])
            records.append(retain(relative, source.read_bytes(), 'installed wheel: ' + str(file)))
base = Path(sys.base_prefix)
local_notices = [(base/'LICENSE.txt', 'python/LICENSE.txt'),
                 (base/'Doc/html/license.html', 'python/incorporated-software-licenses.html')]
tk_license = find_tk_license(base)
if tk_license is not None:
    local_notices.append((tk_license, 'tcl-tk/license.terms'))
for source, relative in local_notices:
    if source.is_file():
        records.append(retain(relative, source.read_bytes(), 'installed CPython ' + sys.version.split()[0] + ': ' + str(source.relative_to(base))))

font_path = metadata.distribution('pygame-ce').locate_file('pygame/freesansbold.ttf')
if font_path.is_file():
    font = font_path.read_bytes()
    fields = []
    for table in range(struct.unpack_from('>H', font, 4)[0]):
        tag, checksum, offset, length = struct.unpack_from('>4sIII', font, 12 + 16 * table)
        if tag != b'name':
            continue
        form, count, strings = struct.unpack_from('>HHH', font, offset)
        for index in range(count):
            platform, encoding, language, name, size, position = struct.unpack_from('>6H', font, offset + 6 + 12 * index)
            if name in (0, 1, 5, 13, 14):
                value = font[offset + strings + position:offset + strings + position + size].decode('utf-16-be' if platform in (0, 3) else 'latin1')
                row = {'name_id': name, 'platform': platform, 'language': language, 'value': value}
                fields.append(row)
    content = {'source': 'installed pygame-ce freesansbold.ttf name table', 'font_sha256': hashlib.sha256(font).hexdigest(), 'fields': fields}
    records.append(retain('pygame-ce/FreeSans-embedded-NOTICE.json', (json.dumps(content, indent=2, ensure_ascii=False) + '\n').encode('utf8'), 'installed pygame-ce 2.5.8 font: embedded copyright and licensing metadata'))

urls = {}
for filename in ['COPYING', 'COPYING.LGPL2', 'COPYING_GLIB', 'AUTHORS.TXT', 'CREDITS.TXT']:
    urls['unicorn/' + filename] = 'https://raw.githubusercontent.com/unicorn-engine/unicorn/2.1.4/' + filename
urls['unicorn/UPSTREAM-README.md'] = 'https://raw.githubusercontent.com/unicorn-engine/unicorn/2.1.4/README.md'
urls['pygame-ce/LGPL.txt'] = 'https://raw.githubusercontent.com/pygame-community/pygame-ce/2.5.8/docs/LGPL.txt'
for name in ['FLAC','fluidsynth','freetype','jpeg','modplug','mpg123','numpy','ogg-vorbis','opus','opusfile','png','portmidi','sdl2','sdl2_image','sdl2_mixer','sdl_gfx','sse2neon-h','tiff','webp','zlib']:
    filename = 'LICENSE.' + name + '.txt'
    urls['pygame-ce/dependencies/' + filename] = 'https://raw.githubusercontent.com/pygame-community/pygame-ce/2.5.8/docs/licenses/' + filename
for repo, tag, folder in [('SDL','release-2.32.10','sdl2'), ('SDL_image','release-2.8.12','sdl2_image'), ('SDL_ttf','release-2.24.0','sdl2_ttf'), ('SDL_mixer','release-2.8.2','sdl2_mixer')]:
    urls['pygame-ce/dependencies/' + folder + '-installed-version-LICENSE.txt'] = 'https://raw.githubusercontent.com/libsdl-org/' + repo + '/' + tag + '/LICENSE.txt'
urls['pygame-ce/dependencies/libxmp-4.6.3-README-LICENSE'] = 'https://raw.githubusercontent.com/libxmp/libxmp/libxmp-4.6.3/README'
urls['pygame-ce/dependencies/wavpack-5.6.0-license.txt'] = 'https://raw.githubusercontent.com/dbry/WavPack/5.6.0/license.txt'

def fetch(item):
    filename, url = item
    request = urllib.request.Request(url, headers={'User-Agent': 'ogygia-license-collector'})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read()
    if not data or b'<html' in data[:100].lower():
        raise ValueError('Unexpected license response: ' + url)
    return retain(filename, data, url)

errors = []
with ThreadPoolExecutor(max_workers=6) as executor:
    futures = [(name, executor.submit(fetch, (name, url))) for name, url in urls.items()]
    for name, future in futures:
        try:
            records.append(future.result())
        except Exception as error:
            errors.append({'file': name, 'error': str(error)})
versions['python'] = {'version': sys.version.split()[0], 'license': 'PSF and incorporated-software licenses; see copied local LICENSE.txt'}
# This independent source dependency is vendored, not installed as a wheel.
# Preserve its reviewed notices and provenance when regenerating the manifest.
for source in sorted((OUT / 'gsm-codec-lib').glob('*')):
    if source.is_file():
        relative = source.relative_to(OUT).as_posix()
        records.append({'file': relative, 'source': 'vendored Themyscira GSM codec libraries r5; see gsm-codec-lib/PROVENANCE.json',
                        'bytes': source.stat().st_size, 'sha256': hashlib.sha256(source.read_bytes()).hexdigest()})
(OUT/'installed-components.json').write_text(json.dumps(versions, indent=2)+'\n', encoding='utf8')
(OUT/'manifest.json').write_text(json.dumps({'files': sorted(records, key=lambda r:r['file']), 'errors': errors}, indent=2)+'\n', encoding='utf8')
print(json.dumps({'retained_files': len(records), 'errors': errors}, indent=2))
if errors:
    raise SystemExit(1)
