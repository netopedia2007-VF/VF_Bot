#!/usr/bin/env python3
"""
Drop non-media collections from a legacy media DB AFTER migration is verified.
Refuses to drop unless DB0 count >= source count for each collection.

Usage:
    python drop_migrated_collections.py                   # dry-run
    python drop_migrated_collections.py --confirm-drop    # interactive confirm
"""

import argparse
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from info import DATABASE_URI0, DATABASE_URIS, DATABASE_NAME, COLLECTION_NAME

ADMIN_DB_NAME = "admin_database"


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-drop", action="store_true")
    parser.add_argument("--source-uri-index", type=int, default=0)
    args = parser.parse_args()

    src_client = AsyncIOMotorClient(DATABASE_URIS[args.source_uri_index])
    dst_client = AsyncIOMotorClient(DATABASE_URI0)

    safe_to_drop = []
    blocked = []

    for db_name in [DATABASE_NAME, ADMIN_DB_NAME]:
        src_db = src_client[db_name]
        dst_db = dst_client[db_name]
        all_cols = await src_db.list_collection_names()
        skip = {COLLECTION_NAME, "system.indexes"} if db_name == DATABASE_NAME else {"system.indexes"}
        cols = [c for c in all_cols if c not in skip and not c.startswith("system.")]

        print(f"\n--- {db_name} ---")
        for name in sorted(cols):
            src_count = await src_db[name].count_documents({})
            dst_count = await dst_db[name].count_documents({})
            if dst_count >= src_count:
                print(f"  {name:30s} src={src_count:>7,}  dst={dst_count:>7,}  OK \u2705")
                safe_to_drop.append((db_name, name))
            else:
                print(f"  {name:30s} src={src_count:>7,}  dst={dst_count:>7,}  BLOCKED \u274c (dst < src)")
                blocked.append((db_name, name))

    if blocked:
        print(f"\n\u26a0\ufe0f  {len(blocked)} collection(s) blocked \u2014 dst count < src count.")
        print("   Re-run migrate_to_db0.py --apply first.")

    if not args.confirm_drop:
        print(f"\nDry run. {len(safe_to_drop)} collection(s) safe to drop.")
        print("Use --confirm-drop to proceed (will ask for typed confirmation).")
        return

    if not safe_to_drop:
        print("Nothing safe to drop.")
        return

    # Require typing the database name(s) to confirm
    db_names_to_confirm = sorted(set(db for db, _ in safe_to_drop))
    for db_name in db_names_to_confirm:
        cols_in_db = [c for d, c in safe_to_drop if d == db_name]
        confirm = input(f"\nType '{db_name}' to drop {len(cols_in_db)} collection(s) from it: ").strip()
        if confirm != db_name:
            print(f"  Skipped {db_name} (you typed '{confirm}').")
            continue
        for col_name in cols_in_db:
            await src_client[db_name].drop_collection(col_name)
            print(f"  Dropped {db_name}.{col_name}")

    print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())

