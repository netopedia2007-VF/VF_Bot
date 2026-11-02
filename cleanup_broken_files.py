"""
Cleanup script: Delete all files from MongoDB that have a 'raw_file_id' field.

These records were indexed by the User (session string) client and have
session-specific file_ids that the Bot cannot use, causing 400 MEDIA_EMPTY errors.

Usage:
    python cleanup_broken_files.py          # Dry run (shows what would be deleted)
    python cleanup_broken_files.py --delete # Actually delete the broken records
"""

import asyncio
import sys
from motor.motor_asyncio import AsyncIOMotorClient

# Import config from the bot's info.py (never print URIs)
from info import DATABASE_URIS, DATABASE_NAME, COLLECTION_NAME


async def main():
    dry_run = "--delete" not in sys.argv

    if dry_run:
        print("=" * 60)
        print("  DRY RUN MODE -- No files will be deleted.")
        print("  Run with --delete to actually remove broken records.")
        print("=" * 60)
    else:
        print("=" * 60)
        print("  DELETE MODE -- Broken records WILL be removed!")
        print("=" * 60)

    filter_broken = {"raw_file_id": {"$exists": True, "$ne": None}}
    total_broken = 0

    for idx, uri in enumerate(DATABASE_URIS):
        print(f"\n[Media DB {idx}]:")
        client = AsyncIOMotorClient(uri)
        db = client[DATABASE_NAME]
        col = db[COLLECTION_NAME]

        count = await col.count_documents(filter_broken)
        total = await col.count_documents({})
        total_broken += count
        print(f"   Total files: {total}")
        print(f"   Broken files (have raw_file_id): {count}")

        if count > 0 and not dry_run:
            sample = await col.find(filter_broken).limit(5).to_list(length=5)
            print("\n   Sample files to be deleted:")
            for doc in sample:
                name = doc.get("file_name", "Unknown")
                print(f"     - {name[:60]}")

            result = await col.delete_many(filter_broken)
            print(f"\n   DELETED {result.deleted_count} broken records.")
        elif count > 0:
            sample = await col.find(filter_broken).limit(10).to_list(length=10)
            print("\n   Files that WOULD be deleted:")
            for doc in sample:
                name = doc.get("file_name", "Unknown")
                print(f"     - {name[:60]}")
            if count > 10:
                print(f"     ... and {count - 10} more")

    print("\n" + "=" * 60)
    if dry_run:
        print(f"  Total broken records found: {total_broken}")
        print("  To delete them, run:  python cleanup_broken_files.py --delete")
    else:
        print("  Cleanup complete! You can now re-index the source channel.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
