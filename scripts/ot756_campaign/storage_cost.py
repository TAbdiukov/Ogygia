"""Measure native directory extents and estimate named PUT work without a guest run."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import unpack_from
import sys
from zipfile import ZipFile

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from ot756.firmware import validate_image
from ot756.flash import BANK_SIZE, SECTOR_SIZE
from ot756.sound_inspection import DIRECTORY_BLOCK, UNIT, _Volume

FOLDERS = {
    "Inbox": "/UD/INBOX",
    "HTML": "/UD/HTML",
    "Melody": "/UD/SOUND/MELO",
    "Camera": "/UD/PHO/CAM",
    "Image": "/UD/PHO/IMA",
    "Recorded Melody": "/UD/SOUND/REC",
    "Java": "/UD/JAVA",
}
LINKS = {"Melody": "/UD/SOUND/LINK", "Recorded Melody": "/UD/SOUND/LINK",
         "Camera": "/UD/PHO/LINK", "Image": "/UD/PHO/LINK"}
FRAGMENT = 2048
JPEG = {"root": 1858, "table": 3799, "links": 2996, "payload": 2705}


def snapshot_bank(firmware, path):
    # Decode the existing graph's committed NOR only. Pending commands and RAM are excluded.
    image = bytearray(firmware)
    with ZipFile(path) as archive:
        nodes = json.loads(archive.read("manifest.json"))["graph"]["nodes"]
        attrs, = [node["attrs"] for node in nodes if node.get("cls") == "ot756.flash.NorFlash"]
        seen = set()
        for index, entry in nodes[attrs["sectors"]["ref"]]["items"]:
            blob = archive.read(entry["blob"])
            if index in seen or not 0 <= index < BANK_SIZE // SECTOR_SIZE or len(blob) != SECTOR_SIZE:
                raise ValueError(f"Invalid committed NOR sector {index}")
            seen.add(index)
            start = index * SECTOR_SIZE
            image[start:start + SECTOR_SIZE] = blob
    return bytes(image)


def allocation(volume, logical):
    if logical not in volume.headers:
        return dict(logical=logical, allocated_bytes=0, extents=[], descriptor_bytes=0)
    data, chain = volume.read(logical)
    primary, = volume.headers[logical]
    return dict(logical=logical, allocated_bytes=len(data), extents=[row["units"] * UNIT for row in chain],
                descriptor_bytes=primary["units"] * UNIT if primary["kind"] == 12 else 0)


def directory_tables(volume):
    parents, _ = volume.read(DIRECTORY_BLOCK)
    tables = {}
    for offset in range(0, len(parents) - 91, 92):
        parent = parents[offset:offset + 92]
        name = parent[30:].split(b"\0", 1)[0].decode("ascii", "backslashreplace")
        if not name:
            continue
        logical, count = unpack_from("<H", parent)[0], unpack_from("<H", parent, 26)[0]
        item = allocation(volume, logical)
        if name in tables or count * 76 > item["allocated_bytes"]:
            raise ValueError(f"Duplicate or short committed directory {name!r}")
        tables[name] = dict(parent_offset=offset, rows=count, **item)
    return tables


def halfwords(size):
    return (size + 1) // 2


def fragment_rewrite(record, changed):
    # Representative one-fragment replacement (largest live extent, or allocate the input).
    # Thirty marker/list programs approximate the JPEG's ordinary replacement jobs.
    return halfwords(max([changed, *record["extents"]])) + 30


def parent_rewrite(root, offset):
    # A 92-byte parent-row update touches the live fragments at that row's offset.
    end = 0
    touched = 0
    for size in root["extents"]:
        if end < offset + 92 and offset < end + size:
            touched += size
        end += size
    if end < offset + 92:
        raise ValueError("Parent row exceeds the committed index")
    return halfwords(touched) + 30


def payload_work(size):
    # Floor counts body bytes once. Scenario repeats one 2 KiB previous-fragment
    # copy per append, as observed on the JPEG, and budgets 32 marker/list programs
    # per body job after the initial eight. Both are assumptions beyond that sample.
    fragments = (size + FRAGMENT - 1) // FRAGMENT
    return halfwords(size), halfwords(size) + 8 + (fragments - 1) * (FRAGMENT // 2 + 32)


def estimate(folders, root, link_tables):
    inbox = folders["Inbox"]
    inbox_parent = parent_rewrite(root, inbox["parent_offset"])
    # The direct JPEG create/close had two parent jobs and three replacement jobs
    # plus two in-place halfword pairs on its file table. The empty Inbox can have
    # shorter extents, but still needs one file row once the PUT has opened it.
    inbox_update = fragment_rewrite(inbox, 76)
    stage = 2 * inbox_parent + 3 * inbox_update + 4
    estimates = {}
    for name in ("Inbox", "HTML", "Melody", "Camera"):
        # Cross-directory rename removes one row and inserts one. Budget one parent
        # update for each directory and one table replacement per add/remove.
        metadata = stage
        if name != "Inbox":
            folder = folders[name]
            metadata += inbox_parent + parent_rewrite(root, folder["parent_offset"])
            metadata += inbox_update + fragment_rewrite(folder, 76)
        # Two link-table jobs like the JPEG, each potentially touching two fragments.
        # Budget this as a sensitivity case. The named PUT link branch is conditional.
        links = link_tables.get(name)
        link_extra = 4 * fragment_rewrite(links, 76) if links else 0
        estimates[name] = {f"bytes_{size}": dict(body_floor=payload_work(size)[0],
            scenario=metadata + payload_work(size)[1], with_links=metadata + payload_work(size)[1] + link_extra)
            for size in (192, 305, 108_981)}
    return estimates


def direct_html(layout, size):
    """Project an exclusive HTML create using the observed native create/close job shape."""
    html = layout["folders"]["HTML"]
    metadata = (2 * parent_rewrite(layout["root"], html["parent_offset"])
                + 3 * fragment_rewrite(html, 76) + 4)
    floor, scenario = payload_work(size)
    return dict(payload_floor=floor, metadata_scenario=metadata, scenario=metadata + scenario)


def checkpoint_estimates(firmware, checkpoint):
    image = snapshot_bank(firmware, checkpoint)
    volume = _Volume(image)
    tables = directory_tables(volume)
    folders = {name: tables[path] for name, path in FOLDERS.items()}
    links = {name: tables[path] for name, path in LINKS.items()}
    return dict(bank_sha256=sha256(image[:BANK_SIZE]).hexdigest(), folders=folders, links=links,
                root=allocation(volume, DIRECTORY_BLOCK))


def refit(layout, name, size, *, cleanup=False):
    """Calibrate against the warm Melody control and predict halfword programs before reclaim."""
    folders, links, root = layout["folders"], layout["links"], layout["root"]
    inbox = folders["Inbox"]
    inbox_parent = parent_rewrite(root, inbox["parent_offset"])
    inbox_row = fragment_rewrite(inbox, 76)
    # The seven executed jobs total 1,325, including 104 for the 192-byte payload.
    front = 1_221 + payload_work(size)[1]
    if cleanup:
        # Early rejection retires the Inbox payload and updates its row and parent.
        # Whole-fragment rewrites can repeat, so carry a second update as sensitivity.
        retirement = inbox_parent + inbox_row
        return front + retirement, front + 2 * retirement + 60

    def destination_cost(folder):
        target = folders[folder]
        return parent_rewrite(root, target["parent_offset"]) + fragment_rewrite(target, 76)

    # Ten requests were queued after the move. Their aggregate later cost is
    # fitted from CTL2, with a separate explicit allowance for folder topology.
    shift = destination_cost(name) - destination_cost("Melody")
    link = links.get(name)
    melody_link = links["Melody"]
    # The missing post-return work is measured in aggregate. Use one to two
    # affected link fragments as sensitivity until each folder has a receipt.
    link_shift = fragment_rewrite(link, 76) - fragment_rewrite(melody_link, 76) if link else -fragment_rewrite(melody_link, 76)
    link_low, link_high = sorted((link_shift, 2 * link_shift))
    return front + 10_475 + shift + link_low, front + 11_275 + shift + link_high


RECLAIM_FIT = (25_000, 27_000)  # Completed warm controls, one native pass when it runs.

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--plan", action="store_true", help="Describe the read-only calculation")
    args = parser.parse_args()
    if args.plan:
        print(f"Read committed NOR from {args.checkpoint} and the external OT756_FIRMWARE image.")
        print("Measure live directory extents and calculate no-reclaim scenarios for 192, 305 and 108,981 bytes.")
        return

    firmware = Path(os.environ["OT756_FIRMWARE"]).read_bytes()
    validate_image(firmware)
    layout = checkpoint_estimates(firmware, args.checkpoint)
    folders, links, root = layout["folders"], layout["links"], layout["root"]
    jpeg_prediction = dict(root=2 * parent_rewrite(root, folders["Image"]["parent_offset"]),
                           table=3 * fragment_rewrite(folders["Image"], 76) + 4,
                           links=4 * fragment_rewrite(links["Image"], 76),
                           payload=payload_work(3282)[1])
    names = ("HTML", "Melody", "Camera", "Image", "Recorded Melody")
    forecast = {name: {str(size): dict(accepted=refit(layout, name, size),
                                    rejected=refit(layout, name, size, cleanup=True))
                       for size in (192, 305, 108_981)} for name in names}
    print(json.dumps(dict(committed_bank_sha256=layout["bank_sha256"], root=root,
                          folders=folders, photo_links=links["Image"], sound_links=links["Melody"],
                          previous_named_put=estimate(folders, root, links),
                          named_put=forecast,
                          direct_html={str(size): direct_html(layout, size) for size in (305, 108_981)},
                          reclaim_per_pass=RECLAIM_FIT,
                          jpeg_prediction=jpeg_prediction, jpeg_observed=JPEG), indent=2))


if __name__ == "__main__":
    main()
