"""Read-only validation of the bundled Windows x64 metadata add-on.

No game changes, loading, downloads or Steam configuration writes.
"""
from pathlib import Path
import struct

def package_status(root):
    root=Path(root)
    binary=root/'adapter'/'DeckBildLabMetadata.addon64'
    try:
        if binary.is_symlink() or not binary.is_file():
            return 'missing'
        with binary.open('rb') as f:
            if f.read(2)!=b'MZ':
                return 'invalid'
            f.seek(60)
            offset=struct.unpack('<I',f.read(4))[0]
            if not 64<=offset<=1048576:
                return 'invalid'
            f.seek(offset)
            header=f.read(24)
            if len(header)!=24 or header[:4]!=b'PE\x00\x00':
                return 'invalid'
            machine=struct.unpack_from('<H',header,4)[0]
            flags=struct.unpack_from('<H',header,22)[0]
            if machine!=0x8664 or not flags&0x2000 or f.read(2)!=b'\x0b\x02':
                return 'invalid'
        return 'bundled' if (root/'adapter'/'ReShade-LICENSE.md').is_file() else 'missing_license'
    except (OSError,ValueError,struct.error):
        return 'invalid'
