import asyncio
from database.ia_filterdb import Media, Media2

async def main():
    print("Checking Media (primary)...")
    docs = await Media.find().sort('$natural', -1).to_list(length=5)
    for doc in docs:
        print(f"File: {doc.file_name}")
        print(f"  file_id: {doc.file_id}")
        print(f"  raw_file_id: {getattr(doc, 'raw_file_id', 'Not found')}")
        
    print("\nChecking Media2 (secondary)...")
    docs2 = await Media2.find().sort('$natural', -1).to_list(length=5)
    for doc in docs2:
        print(f"File: {doc.file_name}")
        print(f"  file_id: {doc.file_id}")
        print(f"  raw_file_id: {getattr(doc, 'raw_file_id', 'Not found')}")

if __name__ == "__main__":
    asyncio.run(main())
