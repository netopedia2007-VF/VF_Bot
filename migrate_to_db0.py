#!/usr/bin/env python3
"""
Migrate non-media collections from a legacy media DB to DB0.

Usage:
    python migrate_to_db0.py                     # dry-run
    python migrate_to_db0.py --apply             # copy data + indexes
    python migrate_to_db0.py --apply --batch 500

Backup first:
    mongodump --uri="<your-DB1-URI>" --out=./backup_db1
    mongodump --uri="<your-DB0-URI>" --out=./backup_db0
"""

import argparse
import asyncio
import sys
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import BulkWriteError, OperationFailure
from info import DATABASE_URI0, DATABASE_NAME, DATABASE_URIS, COLLECTION_NAME

ADMIN_DB_NAME = "admin_database"
had_errors = False


async def copy_indexes(src_col, dst_col, col_name):
    """Copy user-created indexes from src to dst (skip _id)."""
    indexes = await src_col.index_information()
    for idx_name, idx_info in indexes.items():
        if idx_name == '_id_':
            continue
        keys = idx_info['key']
        kwargs = {}
        if idx_info.get('unique'):
            kwargs['unique'] = True
        if idx_info.get('expireAfterSeconds') is not None:
            kwargs['expireAfterSeconds'] = idx_info['expireAfterSeconds']
        if idx_info.get('sparse'):
            kwargs['sparse'] = True
        # Text indexes have 'weights' + 'default_language'
        if any(v == 'text' for _, v in keys):
            weights = idx_info.get('weights', {})
            if weights:
                kwargs['weights'] = weights
            lang = idx_info.get('default_language')
            if lang:
                kwargs['default_language'] = lang
        try:
            await dst_col.create_index(keys, name=idx_name, **kwargs)
        except OperationFailure as e:
            if 'already exists' in str(e) or e.code == 85:
                pass  # index already exists
            else:
                print(f"    WARNING: Could not create index '{idx_name}' on {col_name}: {e}")


async def migrate_collection(src_col, dst_col, col_name, dry_run, batch_size):
    src_count = await src_col.count_documents({})
    dst_count_before = await dst_col.count_documents({})

    if not dry_run:
        await copy_indexes(src_col, dst_col, col_name)

    if dry_run:
        return src_count, dst_count_before, 0

    copied = 0
    skipped = 0
    cursor = src_col.find({}).batch_size(batch_size)
    batch = []

    async for doc in cursor:
        batch.append(doc)
        if len(batch) >= batch_size:
            c, s = await _insert_batch(dst_col, batch, col_name)
            copied += c
            skipped += s
            batch = []

    if batch:
        c, s = await _insert_batch(dst_col, batch, col_name)
        copied += c
        skipped += s

    dst_count_after = await dst_col.count_documents({})
    return src_count, dst_count_after, copied


async def _insert_batch(dst_col, batch, col_name):
    global had_errors
    try:
        result = await dst_col.insert_many(batch, ordered=False)
        return len(result.inserted_ids), 0
    except BulkWriteError as e:
        inserted = e.details.get('nInserted', 0)
        dup_errors = sum(1 for err in e.details.get('writeErrors', []) if err.get('code') == 11000)
        non_dup = [err for err in e.details.get('writeErrors', []) if err.get('code') != 11000]
        if non_dup:
            had_errors = True
            for err in non_dup[:3]:
                print(f"    ERROR in {col_name}: code={err.get('code')} msg={err.get('errmsg', '')[:80]}")
        return inserted, dup_errors


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--batch", type=int, default=200)
    parser.add_argument("--source-uri-index", type=int, default=0)
    args = parser.parse_args()
    dry_run = not args.apply

    print("=" * 70)
    print(f"  {'DRY RUN' if dry_run else 'APPLY MODE'} — source: media DB {args.source_uri_index}")
    print("=" * 70)

    if args.source_uri_index >= len(DATABASE_URIS):
        print(f"ERROR: source index {args.source_uri_index} but only {len(DATABASE_URIS)} media URIs.")
        sys.exit(1)

    src_client = AsyncIOMotorClient(DATABASE_URIS[args.source_uri_index])
    dst_client = AsyncIOMotorClient(DATABASE_URI0)

    results = []  # (db_name, col_name, src_count, dst_count)

    for db_name in [DATABASE_NAME, ADMIN_DB_NAME]:
        src_db = src_client[db_name]
        dst_db = dst_client[db_name]
        all_cols = await src_db.list_collection_names()
        skip = {COLLECTION_NAME, "system.indexes"} if db_name == DATABASE_NAME else {"system.indexes"}
        cols = [c for c in all_cols if c not in skip and not c.startswith("system.")]

        if not cols:
            print(f"\n  Database '{db_name}': no collections to migrate.")
            continue

        print(f"\n--- Database: {db_name} ({len(cols)} collections) ---")
        for name in sorted(cols):
            src_col = src_db[name]
            dst_col = dst_db[name]
            src_count, dst_count, copied = await migrate_collection(
                src_col, dst_col, name, dry_run, args.batch
            )
            status = "DRY-RUN" if dry_run else f"copied={copied}"
            print(f"  {name:30s} | src={src_count:>7,} | dst={dst_count:>7,} | {status}")
            results.append((db_name, name, src_count, dst_count))

    # Summary
    print(f"\n{'=' * 70}")
    print("  VERIFICATION SUMMARY")
    print(f"{'=' * 70}")
    all_match = True
    for db_name, col_name, src_count, dst_count in results:
        match = "MATCH \u2705" if dst_count >= src_count else "MISMATCH \u274c"
        if dst_count < src_count:
            all_match = False
        print(f"  {db_name}.{col_name:30s} src={src_count:>7,}  dst={dst_count:>7,}  {match}")

    if dry_run:
        print("\n  Dry run. Use --apply to copy.")
    elif had_errors:
        print("\n  \u26a0\ufe0f  Non-duplicate errors occurred. Check output above.")
        sys.exit(2)
    elif all_match:
        print("\n  \u2705 All collections match. Source data is UNTOUCHED.")
    else:
        print("\n  \u274c Some counts do not match. Re-run --apply (it's resumable).")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())

