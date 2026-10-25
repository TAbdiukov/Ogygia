"""Export all 78 OT756 library sounds to verified, chaptered FLAC-in-Matroska.

Supply external firmware and ffmpeg explicitly. Creates a NEW artifact directory.
MIDI uses emulator voices; AMR/MP3 use offline ffmpeg, not a runtime phone codec.
"""
import argparse
from pathlib import Path
import sys


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--ffmpeg',type=Path,required=True)
    parser.add_argument('--ffprobe',type=Path,help='Defaults to the sibling ffprobe executable')
    parser.add_argument('--repo-root',type=Path,help='Source root, for an artifact copy of this script')
    parser.add_argument('--rate',type=int,default=22050)
    args=parser.parse_args(argv)
    roots=([args.repo_root] if args.repo_root else [])+list(Path(__file__).resolve().parents)
    for root in roots:
        if (root/'src/ot756/sound_anthology.py').is_file():
            sys.path.insert(0,str(root/'src'));break
    try:
        from ot756.sound_anthology import build_anthology
        probe=args.ffprobe or args.ffmpeg.with_name('ffprobe'+args.ffmpeg.suffix)
        result=build_anthology(args.firmware.read_bytes(),args.output,args.ffmpeg,probe,rate=args.rate,
            progress=lambda i,n,row:print(f'{i}/{n} {row["file_id"]} {row["samples"]} samples',flush=True))
        print(f'PASS: {len(result["files"])} chapters; {args.output.resolve()/"anthology.mka"}')
        return 0
    except (ImportError,OSError,ValueError,TimeoutError) as error:
        print(str(error),file=sys.stderr);return 1


if __name__=='__main__':raise SystemExit(main())
