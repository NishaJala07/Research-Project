
from backend.code_chunker import chunk_code_aware

sample_code = """
import bcrypt

def register_user(name, email, password):
    print("Registering user")
    return True


def login_user(email, password):
    print("Checking credentials")
    return True


def refresh_token(token):
    print("Refreshing token")
    return True
"""

chunks = chunk_code_aware(
    sample_code,
    language="Python"
)

for chunk in chunks:

    print("\nFunction:", chunk["function_name"])
    print("Content:")
    print(chunk["content"])
    print("-" * 50)
