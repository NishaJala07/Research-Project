from backend.retriever import search_code

repository = "NishaJala07/Stubrary"

question = "How does the application generate and verify refresh tokens?"

results = search_code(
    query=question,
    repository=repository,
    top_k=8
)

print("\nQUESTION:", question)
print("\nTOTAL RESULTS:", len(results))

for i, result in enumerate(results, start=1):

    print("\n", "=" * 60)
    print("RESULT:", i)
    print("FILE:", result.get("file_path"))
    print("FUNCTION:", result.get("function_name"))
    print("ROLE:", result.get("file_role"))
    print("DISTANCE:", result.get("distance"))
    print("FUNCTION PRIORITY:", result.get("function_priority"))
    print("\nCONTENT:\n", result.get("content")[:500])