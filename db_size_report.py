#!/usr/bin/env python3
"""
Read-only size report for all databases. Never prints URIs.

Usage:  python db_size_report.py
"""

import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
from info import DATABASE_URI0, DATABASE_URIS, DATABASE_NAME

ADMIN_DB_NAME = "admin_database"


def fmt_size(b):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if abs(b) < 1024:
            return f"{b:.2f} {unit}"
        b /= 1024
    return f"{b:.2f} TB"


async def report_db(label, client, db_names):
    for db_name in db_names:
        db = client[db_name]
        try:
            stats = await db.command('dbStats')
        except Exception as e:
            print(f"\n  [{label}] {db_name}: ERROR - {e}")
            continue

        data_size = stats.get('dataSize', 0)
        index_size = stats.get('indexSize', 0)
        total = data_size + index_size
        print(f"\n  [{label}] {db_name}:")
        print(f"    Data:  {fmt_size(data_size)}")
        print(f"    Index: {fmt_size(index_size)}")
        print(f"    Total: {fmt_size(total)}")

        cols = await db.list_collection_names()
        cols = [c for c in cols if not c.startswith("system.")]
        if cols:
            print(f"    {'Collection':30s} {'Count':>10s}  {'Data Size':>12s}  {'Index Size':>12s}")
            print(f"    {'-'*30} {'-'*10}  {'-'*12}  {'-'*12}")
            for col_name in sorted(cols):
                col = db[col_name]
                count = await col.count_documents({})
                try:
                    col_stats = await db.command('collStats', col_name)
                    c_data = col_stats.get('size', 0)
                    c_idx = col_stats.get('totalIndexSize', 0)
                except Exception:
                    c_data = c_idx = 0
                print(f"    {col_name:30s} {count:>10,}  {fmt_size(c_data):>12s}  {fmt_size(c_idx):>12s}")


async def main():
    print("=" * 70)
    print("  DATABASE SIZE REPORT")
    print("=" * 70)

    # DB0 (non-media)
    client0 = AsyncIOMotorClient(DATABASE_URI0)
    await report_db("DB0 (non-media)", client0, [DATABASE_NAME, ADMIN_DB_NAME])

    # Media DBs
    for i, uri in enumerate(DATABASE_URIS):
        client = AsyncIOMotorClient(uri)
        await report_db(f"Media DB {i}", client, [DATABASE_NAME])

    print("\n" + "=" * 70)


if __name__ == "__main__":
    asyncio.run(main())

