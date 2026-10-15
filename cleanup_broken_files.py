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

# Import config from the bot's info.py
from info import DATABASE_URI, DATABASE_URI2, DATABASE_NAME, COLLECTION_NAME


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

    # --- Primary DB ---
    print(f"\n[Primary DB]: {DATABASE_URI[:40]}...")
    client1 = AsyncIOMotorClient(DATABASE_URI)
    db1 = client1[DATABASE_NAME]
    col1 = db1[COLLECTION_NAME]

    filter_broken = {"raw_file_id": {"$exists": True, "$ne": None}}

    count1 = await col1.count_documents(filter_broken)
    total1 = await col1.count_documents({})
    print(f"   Total files in primary DB: {total1}")
    print(f"   Broken files (have raw_file_id): {count1}")

    if count1 > 0 and not dry_run:
        # Show a few examples before deleting
        sample = await col1.find(filter_broken).limit(5).to_list(length=5)
        print("\n   Sample files to be deleted:")
        for doc in sample:
            name = doc.get("file_name", "Unknown")
            print(f"     - {name[:60]}")

        result = await col1.delete_many(filter_broken)
        print(f"\n   DELETED {result.deleted_count} broken records from primary DB.")
    elif count1 > 0:
        sample = await col1.find(filter_broken).limit(10).to_list(length=10)
        print("\n   Files that WOULD be deleted:")
        for doc in sample:
            name = doc.get("file_name", "Unknown")
            print(f"     - {name[:60]}")
        if count1 > 10:
            print(f"     ... and {count1 - 10} more")

    # --- Secondary DB ---
    count2 = 0
    if DATABASE_URI2:
        print(f"\n[Secondary DB]: {DATABASE_URI2[:40]}...")
        client2 = AsyncIOMotorClient(DATABASE_URI2)
        db2 = client2[DATABASE_NAME]
        col2 = db2[COLLECTION_NAME]

        count2 = await col2.count_documents(filter_broken)
        total2 = await col2.count_documents({})
        print(f"   Total files in secondary DB: {total2}")
        print(f"   Broken files (have raw_file_id): {count2}")

        if count2 > 0 and not dry_run:
            sample2 = await col2.find(filter_broken).limit(5).to_list(length=5)
            print("\n   Sample files to be deleted:")
            for doc in sample2:
                name = doc.get("file_name", "Unknown")
                print(f"     - {name[:60]}")

            result2 = await col2.delete_many(filter_broken)
            print(f"\n   DELETED {result2.deleted_count} broken records from secondary DB.")
        elif count2 > 0:
            sample2 = await col2.find(filter_broken).limit(10).to_list(length=10)
            print("\n   Files that WOULD be deleted:")
            for doc in sample2:
                name = doc.get("file_name", "Unknown")
                print(f"     - {name[:60]}")
            if count2 > 10:
                print(f"     ... and {count2 - 10} more")
    else:
        print("\n[Secondary DB]: Not configured, skipping.")

    print("\n" + "=" * 60)
    if dry_run:
        total_broken = count1 + count2
        print(f"  Total broken records found: {total_broken}")
        print("  To delete them, run:  python cleanup_broken_files.py --delete")
    else:
        print("  Cleanup complete! You can now re-index the source channel.")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
