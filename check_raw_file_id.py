import asyncio
from database.ia_filterdb import media_models

async def main():
    for i, model in enumerate(media_models):
        print(f"Checking media DB {i}...")
        docs = await model.find().sort('$natural', -1).to_list(length=5)
        for doc in docs:
            print(f"  File: {doc.file_name}")
            print(f"    file_id: {doc.file_id}")
            print(f"    raw_file_id: {getattr(doc, 'raw_file_id', 'Not found')}")

if __name__ == "__main__":
    asyncio.run(main())
