from backend.vector_store import collection

repository = "NishaJala07/Stubrary"

results = collection.get(
    where={"repository": repository},
    include=["metadatas"]
)

print("Total chunks:", len(results["metadatas"]))
print("\nFUNCTION-LEVEL CHUNKS:\n")

for metadata in results["metadatas"]:
    function_name = metadata.get("function_name", "module")

    if function_name != "module":
        print(
            "File:", metadata.get("file_path"),
            "| Function:", function_name,
            "| Role:", metadata.get("file_role")
        )