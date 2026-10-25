"""Inspect original OT756 named sound files; extraction is explicit and read-only."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from ot756.sound_inspection import inspect_image,export_files,summary


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware',type=Path)
    parser.add_argument('--extract',type=Path,help='Create a new directory containing reconstructed logical files')
    args=parser.parse_args(argv)
    try:
        files=inspect_image(args.firmware.read_bytes())
        if args.extract is not None:export_files(files,args.extract)
        print(json.dumps(dict(scope='Exact-image read-only original NOR extent reconstruction; no runtime/UI/playback acceptance',
                              directory='/UD/SOUND/MELO',files=summary(files)),indent=2))
        return 0
    except (OSError,ValueError) as error:
        print(str(error),file=sys.stderr)
        return 1


if __name__=='__main__':
    raise SystemExit(main())
