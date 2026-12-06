#!/usr/bin/env python3
"""Ao: Shades of Death - write the minimal from-scratch files the server needs to boot.

Nothing here comes from Tibia/CipSoft. Two outputs:

1. data/items/appearances.dat  (NOT committed; *.dat is git-ignored on purpose)
   A tiny protobuf with two original ground types:
     100 = Ao flagstone (ground)    101 = Ao moss (ground)
2. data-ao/world/ao.otbm (+ ao-house/monster/npc/zones.xml)
   An 11x11 flagstone square at (1000,1000,7), protection zone, one town
   "Ao Start" whose temple is the center tile (1005,1005,7).

Run from the repo root:  python3 tools/ao_make_stub_world.py
Replace both with real Ao assets/map when they exist.
"""
import os
import struct

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


# ---------- protobuf (hand-encoded, matches src/protobuf/appearances.proto) ----------
def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def field_varint(num, value):
    return varint((num << 3) | 0) + varint(value)


def field_bytes(num, data):
    return varint((num << 3) | 2) + varint(len(data)) + data


def ground(item_id, name, speed=150):
    bank = field_varint(1, speed)                     # AppearanceFlagBank.waypoints
    flags = field_bytes(1, bank)                      # AppearanceFlags.bank
    obj = field_varint(1, item_id) + field_bytes(3, flags) + field_bytes(4, name.encode())
    return field_bytes(1, obj)                        # Appearances.object


appearances = ground(100, "Ao flagstone") + ground(101, "Ao moss")
os.makedirs(os.path.join(ROOT, "data", "items"), exist_ok=True)
with open(os.path.join(ROOT, "data", "items", "appearances.dat"), "wb") as f:
    f.write(appearances)


# ---------- OTBM ----------
START, END, ESC = 0xFE, 0xFF, 0xFD


def esc(data):
    out = bytearray()
    for b in data:
        if b in (START, END, ESC):
            out.append(ESC)
        out.append(b)
    return bytes(out)


def node(ntype, payload=b"", children=()):
    return bytes([START]) + esc(bytes([ntype]) + payload) + b"".join(children) + bytes([END])


def s(text):
    b = text.encode()
    return struct.pack("<H", len(b)) + b


OTBM_ROOTV1, OTBM_MAP_DATA, OTBM_TILE_AREA, OTBM_TILE = 1, 2, 4, 5
OTBM_TOWNS, OTBM_TOWN, OTBM_WAYPOINTS = 12, 13, 15
ATTR_DESC, ATTR_TILE_FLAGS, ATTR_ITEM = 1, 3, 9
ATTR_MONSTER_FILE, ATTR_HOUSE_FILE, ATTR_NPC_FILE, ATTR_ZONE_FILE = 11, 13, 23, 24
TILEFLAG_PZ = 1

BASE_X, BASE_Y, Z = 1000, 1000, 7
tiles = []
for dx in range(11):
    for dy in range(11):
        item = 101 if dx in (0, 10) or dy in (0, 10) else 100
        payload = bytes([dx, dy]) + bytes([ATTR_TILE_FLAGS]) + struct.pack("<I", TILEFLAG_PZ) \
            + bytes([ATTR_ITEM]) + struct.pack("<H", item)
        tiles.append(node(OTBM_TILE, payload))
area = node(OTBM_TILE_AREA, struct.pack("<HHB", BASE_X, BASE_Y, Z), tiles)
town = node(OTBM_TOWN, struct.pack("<I", 1) + s("Ao Start") + struct.pack("<HHB", BASE_X + 5, BASE_Y + 5, Z))
towns = node(OTBM_TOWNS, b"", [town])
waypoints = node(OTBM_WAYPOINTS)
map_attrs = (bytes([ATTR_DESC]) + s("Ao: Shades of Death - empty stub world")
             + bytes([ATTR_MONSTER_FILE]) + s("ao-monster.xml")
             + bytes([ATTR_HOUSE_FILE]) + s("ao-house.xml")
             + bytes([ATTR_NPC_FILE]) + s("ao-npc.xml")
             + bytes([ATTR_ZONE_FILE]) + s("ao-zones.xml"))
map_data = node(OTBM_MAP_DATA, map_attrs, [area, towns, waypoints])
# root header: otbm version 2, 2048x2048, items major 3 / minor 0
root = node(OTBM_ROOTV1, struct.pack("<IHHII", 2, 2048, 2048, 3, 0), [map_data])

world = os.path.join(ROOT, "data-ao", "world")
os.makedirs(world, exist_ok=True)
with open(os.path.join(world, "ao.otbm"), "wb") as f:
    f.write(b"\x00\x00\x00\x00" + root)
for name, body in (("ao-house.xml", "<houses />"), ("ao-monster.xml", "<monsters />"),
                   ("ao-npc.xml", "<npcs />"), ("ao-zones.xml", "<zones />")):
    with open(os.path.join(world, name), "w") as f:
        f.write('<?xml version="1.0"?>\n' + body + "\n")
print("wrote data/items/appearances.dat (%d bytes) and data-ao/world/ao.otbm" % len(appearances))
